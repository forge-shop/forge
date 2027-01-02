"""17TRACK 物流渠道适配器（Tracking API v2.4）。

服务商事实（2027-01-02 实测确认，详见 docs/PLAN-TM12-SHIPPING-PROVIDERS.md）
--------------------------------------------------------------------------
- Base URL：``https://api.17track.net/track/v2.4``，全部端点 ``HTTP POST`` + UTF-8 JSON
- 鉴权：请求头 ``17token: <API Key>``，强制 TLSv1.2+，仅限服务端调用
- 限流：单接口 3 req/s（超出 429）；批量接口单次最多 40 个单号
- 计费：``/register`` 每单号 1 额度（Royal Mail 2 / USPS 5 / ZTO 2）；
  ``/gettrackinfo`` 读缓存不扣费；``/getRealTimeTrackInfo`` cacheLevel=0 扣 1、
  cacheLevel=1 扣 **10**（本适配器永不使用 cacheLevel=1）
- Webhook：请求头 ``sign`` = ``sha256(raw_body + "/" + api_key)`` 小写十六进制，
  必须用**未经解析的原始字节**验签；事件 ``TRACKING_UPDATED`` / ``TRACKING_STOPPED``
- 自动跟踪：注册后 6~12 小时跟踪一次，Delivered/Exception 每 24 小时一次，
  30 天无更新或签收后 15 天自动停止，数据仅保留 90 天（须自行持久化）

设计约束
--------
本模块是**唯一**允许出现 "17track" 字样与 17TRACK 私有字段名的业务代码位置。
上层只处理 ``CanonicalStatus`` 与 ``TrackingSnapshot``，替换服务商时只换本文件。
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import time
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

import httpx

from forge.application.services.payment_spec import CredentialField
from forge.application.services.shipping.contracts import (
    NotSupportedError,
    ProbeResult,
    ProviderContext,
    ProviderSpec,
    RegisterResult,
    ShippingCapabilities,
    ShippingProvider,
    StatusMapping,
    TrackingEvent,
    TrackingRef,
    TrackingSnapshot,
    WebhookRequest,
)
from forge.application.services.shipping.status import CanonicalStatus, parse_status

logger = logging.getLogger(__name__)

API_BASE = "https://api.17track.net/track/v2.4"
MAX_BATCH = 40
MAX_REQUESTS_PER_SECOND = 3
REQUEST_TIMEOUT = 30.0
MAX_RETRIES = 3

# 17TRACK 9 主状态 + 关键子状态 -> 归一状态。
# 键一律小写；子状态优先命中（见 StatusMapping.resolve）。
DEFAULT_STATUS_MAP: dict[str, str] = {
    "notfound": CanonicalStatus.NOT_FOUND.value,
    "inforeceived": CanonicalStatus.INFO_RECEIVED.value,
    "intransit": CanonicalStatus.IN_TRANSIT.value,
    "expired": CanonicalStatus.EXPIRED.value,
    "availableforpickup": CanonicalStatus.AVAILABLE_FOR_PICKUP.value,
    "outfordelivery": CanonicalStatus.OUT_FOR_DELIVERY.value,
    "deliveryfailure": CanonicalStatus.DELIVERY_FAILURE.value,
    "delivered": CanonicalStatus.DELIVERED.value,
    "exception": CanonicalStatus.EXCEPTION.value,
    # 退件语义单独提出来：Exception_Returned 代表包裹已回到发件人
    "exception_returned": CanonicalStatus.RETURNED.value,
    "exception_returning": CanonicalStatus.EXCEPTION.value,
}


class _RateLimiter:
    """进程内令牌桶：17TRACK 单接口 3 req/s，保守取 2.8 req/s 留余量。"""

    def __init__(self, rate: float = MAX_REQUESTS_PER_SECOND - 0.2) -> None:
        self._interval = 1.0 / rate
        self._lock = asyncio.Lock()
        self._next_at = 0.0

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            wait = self._next_at - now
            if wait > 0:
                await asyncio.sleep(wait)
                now = time.monotonic()
            self._next_at = now + self._interval


_rate_limiter = _RateLimiter()


def _parse_dt(value: Any) -> datetime | None:
    """解析 17TRACK 时间字段（``time_iso`` 优先，回落 ``time_utc``）。"""

    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _chunk(items: list[Any], size: int) -> list[list[Any]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


class Track17Provider(ShippingProvider):
    """17TRACK 聚合查询实现：注册单号 + 读缓存轨迹 + SHA-256 验签回调。"""

    code = "track17"
    kind = "aggregator"
    capabilities = ShippingCapabilities(
        track=True,
        register=True,
        webhook=True,
        quota=True,
        estimate_delivery=True,
    )
    spec = ProviderSpec(
        code="track17",
        name="17TRACK",
        kind="aggregator",
        description="全球 3,600+ 承运商聚合查询；注册单号后由 17TRACK 自动跟踪并回调推送轨迹。",
        fields=(
            CredentialField(
                key="api_key",
                label="API Key（17token）",
                type="secret",
                required=True,
                help_text="17TRACK 控制台 Settings 页获取；留空则回落到环境变量 API_17TRACK_KEY。",
            ),
            CredentialField(
                key="webhook_secret",
                label="Webhook 验签密钥",
                type="secret",
                help_text="默认与 API Key 相同（17TRACK 用 API Key 参与 SHA-256 验签），一般无需单独填写。",
            ),
            CredentialField(
                key="lang",
                label="轨迹描述语言",
                type="text",
                placeholder="zh-hans",
                help_text="传给 register 的 lang；留空不指定，使用承运商默认语言（不额外扣费）。",
            ),
        ),
        configured_when=("api_key",),
        docs_url="https://plus.17track.net/zh-cn/docs/guides/authentication",
        order=20,
    )
    default_status_map = DEFAULT_STATUS_MAP

    # ---------------------------------------------------------------- internals

    @staticmethod
    def _api_key(ctx: ProviderContext) -> str:
        """凭证来源优先级：DB 配置 > 环境变量；环境变量由部署注入，不入库。"""

        import os

        return ctx.credential("api_key") or os.environ.get("API_17TRACK_KEY", "").strip()

    def _sign_secret(self, ctx: ProviderContext) -> str:
        return ctx.credential("webhook_secret") or self._api_key(ctx)

    async def _post(
        self,
        ctx: ProviderContext,
        path: str,
        payload: Any,
        *,
        timeout: float = REQUEST_TIMEOUT,
    ) -> dict[str, Any]:
        """带限流与重试的 POST；429 / 5xx 指数退避，4xx 直接抛出。"""

        key = self._api_key(ctx)
        if not key:
            raise RuntimeError("17TRACK API key is not configured.")
        headers = {"17token": key, "Content-Type": "application/json"}
        last_error: Exception | None = None
        for attempt in range(1, MAX_RETRIES + 1):
            await _rate_limiter.acquire()
            try:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    resp = await client.post(f"{API_BASE}{path}", json=payload, headers=headers)
                if resp.status_code == 429 or resp.status_code >= 500:
                    last_error = RuntimeError(f"17TRACK {path} HTTP {resp.status_code}")
                else:
                    resp.raise_for_status()
                    data = resp.json()
                    if isinstance(data, dict):
                        return data
                    return {"code": 0, "data": data}
            except httpx.HTTPError as exc:  # 网络类失败可重试
                last_error = exc
            if attempt < MAX_RETRIES:
                await asyncio.sleep(min(2**attempt, 8))
        raise RuntimeError(f"17TRACK {path} failed after {MAX_RETRIES} attempts: {last_error}")

    # ---------------------------------------------------------------- contract

    async def probe(self, ctx: ProviderContext) -> ProbeResult:
        """只读探测：查配额（``/getquota`` 不扣额度）。"""

        try:
            data = await self._post(ctx, "/getquota", {})
        except Exception as exc:  # noqa: BLE001 - 探测失败只回状态，不向上抛
            return ProbeResult(ok=False, message=str(exc)[:300])
        quota = _as_dict(data.get("data"))
        code = data.get("code")
        ok = code in (0, "0") or bool(quota)
        return ProbeResult(
            ok=bool(ok),
            message="17TRACK quota fetched" if ok else f"17TRACK returned code={code}",
            quota_total=_as_int(quota.get("quota_total")),
            quota_used=_as_int(quota.get("quota_used")),
            quota_remain=_as_int(quota.get("quota_remain")),
        )

    async def register(self, ctx: ProviderContext, refs: list[TrackingRef]) -> list[RegisterResult]:
        """批量注册单号进入自动跟踪（每单号 1 额度，分批 40）。"""

        results: list[RegisterResult] = []
        lang = ctx.credential("lang")
        for batch in _chunk(refs, MAX_BATCH):
            payload: list[dict[str, Any]] = []
            for ref in batch:
                item = ref.to_dict()
                if lang:
                    item["lang"] = lang
                    # 只用承运商默认语言，避免 UseThirdPartyServices 额外扣 1 额度/语言
                    item["translation_mode"] = "UseDefaultLang"
                payload.append(item)
            data = await self._post(ctx, "/register", payload)
            results.extend(_parse_register_response(data))
        return results

    async def track(
        self,
        ctx: ProviderContext,
        refs: list[TrackingRef],
        *,
        refresh: bool = False,
    ) -> list[TrackingSnapshot]:
        """读取轨迹快照。

        默认走 ``/gettrackinfo``（读缓存，不扣额度）；``refresh=True`` 时才调用
        ``/getRealTimeTrackInfo``（cacheLevel=0，每单号扣 1 额度，单次仅 1 个单号）。
        """

        mapping = self.status_mapping(ctx)
        snapshots: list[TrackingSnapshot] = []
        if refresh:
            for ref in refs:
                data = await self._post(
                    ctx,
                    "/getRealTimeTrackInfo",
                    [{"number": ref.tracking_number, "carrier": ref.carrier_code or 0, "cacheLevel": 0}],
                )
                snapshots.extend(_parse_track_response(data, mapping, self.code))
            return snapshots
        for batch in _chunk(refs, MAX_BATCH):
            payload = [{"number": ref.tracking_number} for ref in batch]
            if any(ref.carrier_code for ref in batch):
                payload = []
                for ref in batch:
                    item: dict[str, Any] = {"number": ref.tracking_number}
                    if ref.carrier_code:
                        item["carrier"] = _as_int(ref.carrier_code) or ref.carrier_code
                    payload.append(item)
            data = await self._post(ctx, "/gettrackinfo", payload)
            snapshots.extend(_parse_track_response(data, mapping, self.code))
        return snapshots

    async def parse_webhook(
        self,
        ctx: ProviderContext,
        request: WebhookRequest,
    ) -> list[TrackingSnapshot]:
        """验签并解析推送。

        签名算法：``sha256(raw_body + b"/" + api_key)`` 小写十六进制，
        与请求头 ``sign`` 常量时间比对。**必须**用原始字节，重新序列化会破坏签名。
        """

        secret = self._sign_secret(ctx)
        if not secret:
            raise NotSupportedError("webhook", self.code)
        expected = hashlib.sha256(request.raw_body + b"/" + secret.encode("utf-8")).hexdigest()
        provided = _header(request.headers, "sign")
        if not provided or not hmac.compare_digest(expected, provided.strip().lower()):
            raise PermissionError("17TRACK webhook signature mismatch.")

        payload = dict(request.payload)
        event = str(payload.get("event") or "").strip().upper()
        data = payload.get("data")
        mapping = self.status_mapping(ctx)
        snapshots: list[TrackingSnapshot] = []
        for item in _iter_webhook_items(data):
            snapshot = _parse_track_item(item, mapping, self.code)
            if snapshot is None:
                continue
            if event == "TRACKING_STOPPED":
                snapshot = TrackingSnapshot(
                    tracking_number=snapshot.tracking_number,
                    canonical_status=snapshot.canonical_status,
                    events=snapshot.events,
                    carrier_code=snapshot.carrier_code,
                    estimated_delivery=snapshot.estimated_delivery,
                    actual_delivery=snapshot.actual_delivery,
                    stopped=True,
                    source=snapshot.source,
                )
            snapshots.append(snapshot)
        return snapshots


# ------------------------------------------------------------------ parsing


def _header(headers: Mapping[str, str], name: str) -> str:
    for key, value in headers.items():
        if key.lower() == name.lower():
            return str(value)
    return ""


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_dict(value: Any) -> dict[str, Any]:
    """把接口返回值收窄成 dict：17TRACK 的多个字段可能是 null、list 或标量。"""

    if isinstance(value, dict):
        return value
    return {}


def _iter_webhook_items(data: Any) -> list[dict[str, Any]]:
    """推送 data 与 /gettrackinfo 的 ``accepted[]`` 同构，兼容单对象与列表。"""

    if isinstance(data, dict):
        accepted = data.get("accepted")
        if isinstance(accepted, list):
            return [x for x in accepted if isinstance(x, dict)]
        return [data] if data.get("number") else []
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    return []


def _parse_register_response(data: Mapping[str, Any]) -> list[RegisterResult]:
    payload = _as_dict(data.get("data"))
    results: list[RegisterResult] = []
    accepted = payload.get("accepted") or []
    if isinstance(accepted, list):
        for item in accepted:
            if not isinstance(item, dict):
                continue
            results.append(
                RegisterResult(
                    tracking_number=str(item.get("number") or ""),
                    accepted=True,
                    carrier_code=str(item.get("carrier") or "") or None,
                )
            )
    rejected = payload.get("rejected") or []
    if isinstance(rejected, list):
        for item in rejected:
            if not isinstance(item, dict):
                continue
            error = _as_dict(item.get("error"))
            results.append(
                RegisterResult(
                    tracking_number=str(item.get("number") or ""),
                    accepted=False,
                    carrier_code=str(item.get("carrier") or "") or None,
                    error_code=str(error.get("code") or ""),
                    error_message=str(error.get("message") or "")[:300],
                )
            )
    return results


def _parse_track_response(
    data: Mapping[str, Any],
    mapping: StatusMapping,
    source: str,
) -> list[TrackingSnapshot]:
    payload = _as_dict(data.get("data"))
    accepted = payload.get("accepted") or []
    snapshots: list[TrackingSnapshot] = []
    if isinstance(accepted, list):
        for item in accepted:
            if not isinstance(item, dict):
                continue
            snapshot = _parse_track_item(item, mapping, source)
            if snapshot is not None:
                snapshots.append(snapshot)
    return snapshots


def _parse_track_item(item: Mapping[str, Any], mapping: StatusMapping, source: str) -> TrackingSnapshot | None:
    """解析单个 ``accepted[]`` 项（``/gettrackinfo`` 与 webhook 同构）。"""

    number = str(item.get("number") or "").strip()
    if not number:
        return None
    track_info = _as_dict(item.get("track_info"))
    latest = _as_dict(track_info.get("latest_status"))
    raw_status = str(latest.get("status") or "")
    sub_status = str(latest.get("sub_status") or "")
    canonical = mapping.resolve(raw_status, sub_status)

    events: list[TrackingEvent] = []
    tracking = _as_dict(track_info.get("tracking"))
    providers = tracking.get("providers") or []
    if isinstance(providers, list):
        for provider in providers:
            if not isinstance(provider, dict):
                continue
            for event in provider.get("events") or []:
                if not isinstance(event, dict):
                    continue
                event_sub = str(event.get("sub_status") or "")
                event_stage = str(event.get("stage") or "")
                events.append(
                    TrackingEvent(
                        canonical_status=mapping.resolve(event_stage, event_sub),
                        raw_status=event_stage or raw_status,
                        sub_status=event_sub,
                        description=str(event.get("description") or "")[:500],
                        location=str(event.get("location") or "")[:255],
                        occurred_at=_parse_dt(event.get("time_iso")) or _parse_dt(event.get("time_utc")),
                        stage=event_stage,
                    )
                )
    events.sort(key=lambda e: e.occurred_at.timestamp() if e.occurred_at else 0.0)

    # 若有明确的签收事件，用它校正可能缺失的主状态
    delivered_event = next(
        (e for e in events if e.canonical_status == CanonicalStatus.DELIVERED),
        None,
    )
    if delivered_event is not None and canonical in (CanonicalStatus.IN_TRANSIT, CanonicalStatus.UNKNOWN):
        canonical = CanonicalStatus.DELIVERED

    estimated: datetime | None = None
    metrics = _as_dict(track_info.get("time_metrics"))
    estimated_raw = metrics.get("estimated_delivery_date")
    if isinstance(estimated_raw, dict):
        estimated = _parse_dt(estimated_raw.get("from")) or _parse_dt(estimated_raw.get("to"))
    elif isinstance(estimated_raw, str):
        estimated = _parse_dt(estimated_raw)

    actual = delivered_event.occurred_at if delivered_event is not None else None

    return TrackingSnapshot(
        tracking_number=number,
        canonical_status=parse_status(canonical),
        events=tuple(events),
        carrier_code=str(item.get("carrier") or "") or None,
        estimated_delivery=estimated,
        actual_delivery=actual,
        source=source,
    )


PROVIDER = Track17Provider()
