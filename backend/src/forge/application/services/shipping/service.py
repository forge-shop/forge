"""物流编排服务：渠道选择、降级、幂等落库、配额熔断。

职责边界
-------
- 上层（``api/admin/v1/*``、``api/v1/shipping_webhooks.py``）只调用本模块，
  不感知任何具体服务商；
- 本模块不 ``commit``：按 §29 由端点显式提交，避免响应已返回但数据未落库。

降级与成本
----------
- 读取轨迹走"已启用 + 已配置 + 具备 track 能力"，按 ``priority`` 升序取首个可用；
- 注册单号额外要求额度充足（``quota_remain > QUOTA_STOP_THRESHOLD``），
  额度耗尽时回落 ``manual``，不抛错、不阻塞发货；
- 所有 provider 调用失败只降级并记录，不把异常抛给 C 端。
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from forge.application.services.shipping.contracts import (
    NotSupportedError,
    ProbeResult,
    ProviderContext,
    ShippingProvider,
    TrackingEvent,
    TrackingRef,
    TrackingSnapshot,
    WebhookRequest,
)
from forge.application.services.shipping.registry import get_shipping_registry
from forge.application.services.shipping.status import (
    IN_FLIGHT_STATUSES,
    CanonicalStatus,
    is_terminal,
    parse_status,
    should_apply,
)
from forge.infrastructure.persistence.models import (
    ORMShipment,
    ORMShipmentEvent,
    ORMShippingProvider,
)
from forge.infrastructure.services.crypto_service import decrypt_str, encrypt_str, mask_secret

logger = logging.getLogger(__name__)

#: 额度低于该值时停止新注册（仍可读取已有轨迹）
QUOTA_STOP_THRESHOLD = 5
#: 额度低于该值时 Admin 面板告警
QUOTA_WARN_THRESHOLD = 20
#: 快照事件保留条数（shipments.events 仅作展示投影，完整事件在 shipment_events）
SNAPSHOT_EVENT_LIMIT = 20
#: 兜底轮询间隔：只读缓存不扣费，用于弥补 webhook 漏推
POLL_INTERVAL_HOURS = 2


def _now() -> datetime:
    """ORMShipment 时间列为 DateTime(timezone=False)，统一写 naive UTC。"""

    return datetime.now(UTC).replace(tzinfo=None)


# ------------------------------------------------------------------ 渠道行读写


def provider_row_to_dict(row: ORMShippingProvider, *, provider: ShippingProvider | None = None) -> dict[str, Any]:
    """Admin 出参：凭证只回显 ``set`` 与脱敏值，绝不回明文。"""

    raw_credentials: Any = row.credentials
    credentials: dict[str, Any] = raw_credentials if isinstance(raw_credentials, dict) else {}
    spec = provider.spec if provider is not None else None
    fields: list[dict[str, Any]] = []
    secret_state: dict[str, dict[str, Any]] = {}
    for key, value in credentials.items():
        plain = decrypt_str(str(value))
        secret_state[key] = {"set": bool(plain), "masked": mask_secret(plain)}

    if spec is not None:
        for field in spec.fields:
            item = field.to_dict()
            state = secret_state.get(field.key)
            if field.type == "secret":
                item["value"] = ""
                item["is_set"] = bool(state and state["set"])
                item["masked"] = state["masked"] if state else ""
            else:
                raw_config: Any = row.config
                config: dict[str, Any] = raw_config if isinstance(raw_config, dict) else {}
                plain_value = config.get(field.key)
                if plain_value is None:
                    plain_value = secret_state.get(field.key, {}).get("masked", "")
                item["value"] = plain_value if plain_value is not None else ""
                item["is_set"] = bool(plain_value)
            fields.append(item)

    return {
        "id": str(row.id),
        "code": row.code,
        "name": row.name,
        "kind": row.kind,
        "enabled": bool(row.enabled),
        "priority": int(row.priority or 100),
        "credentials": {k: v["masked"] for k, v in secret_state.items() if v["set"]},
        "config": row.config if isinstance(row.config, dict) else {},
        "last_probe_at": row.last_probe_at.isoformat() if row.last_probe_at else None,
        "last_probe_ok": row.last_probe_ok,
        "last_probe_message": row.last_probe_message,
        "quota_total": row.quota_total,
        "quota_used": row.quota_used,
        "quota_remain": row.quota_remain,
        "quota_synced_at": row.quota_synced_at.isoformat() if row.quota_synced_at else None,
        "spec": spec.to_dict() if spec is not None else None,
        "fields": fields,
        "capabilities": provider.capabilities.to_dict() if provider is not None else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


async def list_provider_rows(db: AsyncSession) -> list[ORMShippingProvider]:
    result = await db.execute(
        select(ORMShippingProvider).order_by(ORMShippingProvider.priority, ORMShippingProvider.code)
    )
    return list(result.scalars().all())


async def load_provider_row(db: AsyncSession, code: str) -> ORMShippingProvider | None:
    result = await db.execute(select(ORMShippingProvider).where(ORMShippingProvider.code == code.strip().lower()))
    return result.scalars().first()


def build_context(row: ORMShippingProvider) -> ProviderContext:
    """把 DB 行转成调用上下文：凭证解密，非敏感配置原样透传。"""

    raw_credentials: Any = row.credentials
    raw: dict[str, Any] = raw_credentials if isinstance(raw_credentials, dict) else {}
    credentials: dict[str, Any] = {key: decrypt_str(str(value)) for key, value in raw.items()}
    raw_config: Any = row.config
    config: dict[str, Any] = raw_config if isinstance(raw_config, dict) else {}
    return ProviderContext(code=str(row.code), credentials=credentials, config=config)


def _is_configured(provider: ShippingProvider, ctx: ProviderContext) -> bool:
    try:
        return provider.configured(ctx)
    except Exception:  # noqa: BLE001 - 配置判定失败按未配置处理，避免阻断链路
        return False


def _quota_ok(row: ORMShippingProvider) -> bool:
    if row.quota_remain is None:
        return True
    return int(row.quota_remain) > QUOTA_STOP_THRESHOLD


async def resolve_chain(
    db: AsyncSession, capability: str
) -> list[tuple[ORMShippingProvider, ShippingProvider, ProviderContext]]:
    """按 priority 返回声明了该能力且已启用的渠道链（降级顺序）。"""

    registry = get_shipping_registry()
    chain: list[tuple[ORMShippingProvider, ShippingProvider, ProviderContext]] = []
    for row in await list_provider_rows(db):
        if not row.enabled:
            continue
        provider = registry.try_get(str(row.code))
        if provider is None or not provider.capabilities.has(capability):
            continue
        ctx = build_context(row)
        if not _is_configured(provider, ctx):
            continue
        if capability == "register" and not _quota_ok(row):
            logger.warning("Shipping provider %s skipped: quota_remain=%s", row.code, row.quota_remain)
            continue
        chain.append((row, provider, ctx))
    return chain


async def pick_provider(
    db: AsyncSession,
    capability: str,
    *,
    preferred_code: str | None = None,
) -> tuple[ORMShippingProvider, ShippingProvider, ProviderContext] | None:
    """优先使用指定渠道；不可用时按优先级链回落。"""

    chain = await resolve_chain(db, capability)
    if preferred_code:
        code = preferred_code.strip().lower()
        for item in chain:
            if item[0].code == code:
                return item
    return chain[0] if chain else None


# ------------------------------------------------------------------ 轨迹应用


def render_tracking_url(template: str | None, tracking_number: str, carrier: str | None = None) -> str | None:
    """按模板渲染轨迹链接；模板为空时返回 ``None``（不再伪造 mock 链接）。"""

    if not template or not template.strip():
        return None
    text = template.strip()
    text = text.replace("{tracking_number}", tracking_number or "")
    text = text.replace("{carrier}", carrier or "")
    return text or None


def _naive(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


async def _existing_dedupe_keys(
    db: AsyncSession,
    shipment_id: Any,
    keys: Sequence[str],
) -> set[str]:
    if not keys:
        return set()
    result = await db.execute(
        select(ORMShipmentEvent.dedupe_key).where(
            ORMShipmentEvent.shipment_id == shipment_id,
            ORMShipmentEvent.dedupe_key.in_(list(keys)),
        )
    )
    return {str(row) for row in result.scalars().all()}


def _merge_snapshot_events(
    existing: Any, incoming: Iterable[TrackingEvent], tracking_number: str
) -> list[dict[str, Any]]:
    """把新事件并入 ``shipments.events`` 快照：按幂等键去重，保留最近 N 条。"""

    merged: dict[str, dict[str, Any]] = {}
    if isinstance(existing, list):
        for item in existing:
            if isinstance(item, dict):
                key = str(item.get("dedupe_key") or item.get("time") or len(merged))
                merged[key] = item
    for event in incoming:
        payload = event.to_dict()
        payload["dedupe_key"] = event.dedupe_key(tracking_number)
        merged[payload["dedupe_key"]] = payload
    ordered = sorted(
        merged.values(),
        key=lambda e: str(e.get("occurred_at") or ""),
    )
    return ordered[-SNAPSHOT_EVENT_LIMIT:]


async def apply_snapshot(
    db: AsyncSession,
    shipment: ORMShipment,
    snapshot: TrackingSnapshot,
    *,
    provider_code: str,
    manual: bool = False,
) -> dict[str, Any]:
    """把一次快照写入运单：状态单调更新 + 事件幂等落库。

    返回改动摘要，便于端点在响应中回显（``changed`` 为 False 表示全部命中幂等）。
    """

    current = parse_status(str(shipment.canonical_status)) if shipment.canonical_status else None
    incoming = parse_status(snapshot.canonical_status)
    changed = False

    if should_apply(current, incoming, manual=manual) or shipment.canonical_status is None:
        shipment.canonical_status = str(incoming)  # type: ignore[assignment]
        changed = True

    if snapshot.carrier_code and not shipment.carrier_code:
        shipment.carrier_code = snapshot.carrier_code  # type: ignore[assignment]
    if snapshot.estimated_delivery:
        shipment.estimated_delivery = _naive(snapshot.estimated_delivery)  # type: ignore[assignment]
    if snapshot.actual_delivery:
        shipment.actual_delivery = _naive(snapshot.actual_delivery)  # type: ignore[assignment]
    if not shipment.provider_code:
        shipment.provider_code = provider_code  # type: ignore[assignment]
    shipment.last_tracked_at = _now()  # type: ignore[assignment]
    if changed:
        shipment.updated_at = _now()  # type: ignore[assignment]

    events = list(snapshot.events)
    shipment.events = _merge_snapshot_events(shipment.events, events, snapshot.tracking_number)  # type: ignore[assignment]

    keys = [event.dedupe_key(snapshot.tracking_number) for event in events]
    existing = await _existing_dedupe_keys(db, shipment.id, keys)
    inserted = 0
    for event in events:
        key = event.dedupe_key(snapshot.tracking_number)
        if key in existing:
            continue
        stmt = (
            pg_insert(ORMShipmentEvent)
            .values(
                shipment_id=shipment.id,
                provider_code=provider_code,
                canonical_status=str(event.canonical_status),
                raw_status=event.raw_status or None,
                sub_status=event.sub_status or None,
                description=event.description or None,
                location=event.location or None,
                occurred_at=_naive(event.occurred_at),
                dedupe_key=key,
                payload=event.to_dict(),
                created_at=_now(),
            )
            .on_conflict_do_nothing(index_elements=["provider_code", "dedupe_key"])
        )
        await db.execute(stmt)
        inserted += 1
    await db.flush()
    return {
        "tracking_number": snapshot.tracking_number,
        "provider_code": provider_code,
        "canonical_status": str(incoming),
        "changed": changed,
        "events_inserted": inserted,
    }


async def _shipments_by_tracking_number(db: AsyncSession, tracking_number: str) -> list[ORMShipment]:
    result = await db.execute(select(ORMShipment).where(ORMShipment.tracking_number == tracking_number))
    return list(result.scalars().all())


def _ref_for_shipment(shipment: ORMShipment) -> TrackingRef:
    return TrackingRef(
        tracking_number=str(shipment.tracking_number),
        carrier_code=str(shipment.carrier_code) if shipment.carrier_code else None,
        shipment_id=str(shipment.id),
    )


async def sync_shipment(
    db: AsyncSession,
    shipment: ORMShipment,
    *,
    refresh: bool = False,
) -> dict[str, Any]:
    """同步单条运单轨迹；渠道不可用或调用失败时返回 ``degraded`` 而不抛错。"""

    preferred = shipment.provider_code
    picked = await pick_provider(db, "track", preferred_code=str(preferred) if preferred else None)
    if picked is None:
        return {"shipment_id": str(shipment.id), "degraded": True, "reason": "no_provider_available"}
    row, provider, ctx = picked
    try:
        snapshots = await provider.track(ctx, [_ref_for_shipment(shipment)], refresh=refresh)
    except NotSupportedError:
        return {"shipment_id": str(shipment.id), "degraded": True, "reason": "track_not_supported"}
    except Exception as exc:  # noqa: BLE001 - 单渠道失败降级
        logger.warning("Track failed via %s for %s: %s", row.code, shipment.tracking_number, exc)
        return {"shipment_id": str(shipment.id), "degraded": True, "reason": str(exc)[:200]}
    if not snapshots:
        return {"shipment_id": str(shipment.id), "degraded": False, "changed": False, "events_inserted": 0}
    result = await apply_snapshot(db, shipment, snapshots[0], provider_code=str(row.code))
    result["degraded"] = False
    return result


async def track_pending(db: AsyncSession, *, limit: int = 50) -> dict[str, Any]:
    """兜底轮询：拉取在途运单的缓存快照（免费接口），弥补 webhook 漏推。"""

    cutoff = _now() - timedelta(hours=POLL_INTERVAL_HOURS)
    stmt = (
        select(ORMShipment)
        .where(
            (ORMShipment.last_tracked_at.is_(None)) | (ORMShipment.last_tracked_at < cutoff),
        )
        .order_by(ORMShipment.created_at.desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    shipments = [
        item
        for item in result.scalars().all()
        if item.canonical_status is None or parse_status(str(item.canonical_status)) in IN_FLIGHT_STATUSES
    ]
    checked = 0
    inserted = 0
    degraded = 0
    for shipment in shipments:
        outcome = await sync_shipment(db, shipment)
        checked += 1
        inserted += int(outcome.get("events_inserted") or 0)
        if outcome.get("degraded"):
            degraded += 1
    return {"checked": checked, "events_inserted": inserted, "degraded": degraded}


async def handle_webhook(
    db: AsyncSession,
    provider_code: str,
    *,
    raw_body: bytes,
    headers: Mapping[str, str],
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    """回调入口：验签 → 解析 → 按单号定位运单 → 幂等落库。"""

    registry = get_shipping_registry()
    provider = registry.try_get(provider_code)
    if provider is None:
        raise KeyError(f"Unknown shipping provider: {provider_code}")
    row = await load_provider_row(db, provider_code)
    if row is None:
        raise KeyError(f"Shipping provider not configured: {provider_code}")
    ctx = build_context(row)
    try:
        snapshots = await provider.parse_webhook(
            ctx,
            WebhookRequest(raw_body=raw_body, headers=headers, payload=payload),
        )
    except PermissionError:
        raise
    except NotSupportedError:
        return {"accepted": 0, "reason": "webhook_not_supported"}

    accepted = 0
    inserted = 0
    for snapshot in snapshots:
        targets = await _shipments_by_tracking_number(db, snapshot.tracking_number)
        for shipment in targets:
            outcome = await apply_snapshot(db, shipment, snapshot, provider_code=provider_code)
            accepted += 1
            inserted += int(outcome.get("events_inserted") or 0)
    return {"accepted": accepted, "events_inserted": inserted}


async def probe_provider(db: AsyncSession, row: ORMShippingProvider) -> dict[str, Any]:
    """只读探活并把结果与配额快照写回渠道行（不扣额度）。"""

    registry = get_shipping_registry()
    provider = registry.try_get(str(row.code))
    if provider is None:
        return {"ok": False, "message": f"Provider implementation missing: {row.code}"}
    ctx = build_context(row)
    try:
        result: ProbeResult = await provider.probe(ctx)
    except Exception as exc:  # noqa: BLE001
        result = ProbeResult(ok=False, message=str(exc)[:300])
    row.last_probe_at = _now()  # type: ignore[assignment]
    row.last_probe_ok = result.ok  # type: ignore[assignment]
    row.last_probe_message = (result.message or "")[:500]  # type: ignore[assignment]
    if result.quota_total is not None:
        row.quota_total = result.quota_total  # type: ignore[assignment]
        row.quota_used = result.quota_used  # type: ignore[assignment]
        row.quota_remain = result.quota_remain  # type: ignore[assignment]
        row.quota_synced_at = _now()  # type: ignore[assignment]
    row.updated_at = _now()  # type: ignore[assignment]
    await db.flush()
    return {
        "ok": result.ok,
        "message": result.message,
        "quota_total": row.quota_total,
        "quota_used": row.quota_used,
        "quota_remain": row.quota_remain,
        "quota_warning": bool(row.quota_remain is not None and int(row.quota_remain) <= QUOTA_WARN_THRESHOLD),
    }


# ------------------------------------------------------------------ 渠道配置写入


def encrypt_credentials(values: Mapping[str, str]) -> dict[str, str]:
    """凭证入库前统一 Fernet 加密；空值不落库。"""

    return {key: encrypt_str(str(value)) for key, value in values.items() if str(value).strip()}


async def save_provider(
    db: AsyncSession,
    *,
    code: str,
    name: str | None = None,
    kind: str | None = None,
    enabled: bool | None = None,
    priority: int | None = None,
    credentials: Mapping[str, str] | None = None,
    config: Mapping[str, Any] | None = None,
) -> ORMShippingProvider:
    """新建或更新渠道；``credentials`` 只覆盖传入的 key，未传的保持原值。"""

    normalized = code.strip().lower()
    row = await load_provider_row(db, normalized)
    now = _now()
    if row is None:
        row = ORMShippingProvider(
            code=normalized,
            name=name or normalized,
            kind=kind or "aggregator",
            enabled=bool(enabled),
            priority=int(priority if priority is not None else 100),
            credentials={},
            config={},
            created_at=now,
            updated_at=now,
        )
        db.add(row)
        await db.flush()
    else:
        if name is not None:
            row.name = name  # type: ignore[assignment]
        if kind is not None:
            row.kind = kind  # type: ignore[assignment]
        if enabled is not None:
            row.enabled = enabled  # type: ignore[assignment]
        if priority is not None:
            row.priority = int(priority)  # type: ignore[assignment]
        row.updated_at = now  # type: ignore[assignment]
    if credentials is not None:
        merged = dict(row.credentials or {})
        for key, value in credentials.items():
            text = str(value).strip()
            if not text:
                continue
            merged[key] = encrypt_str(text)
        row.credentials = merged  # type: ignore[assignment]
    if config is not None:
        merged_config = dict(row.config or {})
        for key, value in config.items():
            if value in (None, ""):
                merged_config.pop(key, None)
            else:
                merged_config[key] = value
        row.config = merged_config  # type: ignore[assignment]
    await db.flush()
    return row


async def default_tracking_url_template(db: AsyncSession) -> str | None:
    """取当前启用的 track 能力渠道的轨迹链接模板（用于"查看物流"跳转）。"""

    chain = await resolve_chain(db, "track")
    if not chain:
        return None
    raw_config: Any = chain[0][0].config
    config: dict[str, Any] = raw_config if isinstance(raw_config, dict) else {}
    template = config.get("tracking_url_template")
    return str(template) if template else None


def status_summary(status: CanonicalStatus | None) -> dict[str, Any]:
    """给 Admin/C 端的状态摘要（含是否终态，便于前端停止轮询）。"""

    resolved = status or CanonicalStatus.UNKNOWN
    return {"status": str(resolved), "terminal": is_terminal(resolved)}
