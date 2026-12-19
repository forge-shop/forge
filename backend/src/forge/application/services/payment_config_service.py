"""支付渠道运行期配置（Admin 配置页 + 启停开关）。

Why this module
---------------
渠道适配器原先直接 ``os.getenv`` 读凭证、启用集合读 ``app_settings``，两者都没有
后台写入口，改一次凭证或开关就得重新发布。这里把「凭证 + 启停」收敛成一份可配置
数据 + 进程内运行期快照，Admin 保存后下一次请求即生效，无需重启容器。

存储
----
- 开关：``app_settings`` key ``payment`` → ``{"enabled_channels": ["stripe", ...]}``
- 凭证：``system_configs`` key ``payment.channels``
  - ``value``：非敏感字段（如 ``STRIPE_API_BASE``、``PAYPAL_MODE``）
  - ``secret_value``：敏感字段（``STRIPE_SECRET_KEY`` 等）的 Fernet 密文 JSON 映射
  - 明文永不落库、永不回显，接口只回 ``*_masked`` / ``*_set``

运行期快照
----------
``refresh(db)`` 从 DB 重建快照（TTL 5s，写操作后 `invalidate()` 立即失效）；
渠道适配器用 ``resolve(channel, key)`` / ``is_channel_enabled(channel)`` 同步读取，
因此「保存即生效」。

优先级：DB 配置 > 环境变量 > 内置默认。环境变量保留为首次部署的无后台场景兜底。
"""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from forge.api.errors import APIError, ErrorCode
from forge.application.services.payment_spec import ChannelSpec, get_spec_registry
from forge.infrastructure.persistence.models import ORMAppSetting, ORMSystemConfig
from forge.infrastructure.services.crypto_service import decrypt_str, encrypt_str, mask_secret

logger = logging.getLogger(__name__)

ENABLED_SETTING_KEY = "payment"
CHANNEL_CONFIG_KEY = "payment.channels"
ENABLED_FIELD = "enabled_channels"
MODE_FIELD = "mode"

# 清空某个已保存的敏感值（前端传该哨兵值）
CLEAR_SENTINEL = "__CLEAR__"

# 运行期快照 TTL（秒）：同一配置下的多次请求不重复查库
SNAPSHOT_TTL_SECONDS = 5.0

DEFAULT_ENABLED_CHANNELS: tuple[str, ...] = ("mock",)


# 渠道字段规格（CredentialField / ChannelSpec）已下沉到各通道适配器，
# 统一由 payment_spec.ChannelSpecRegistry 聚合；本模块只消费 registry。


# --------------------------------------------------------------------------- #
# 运行期快照
# --------------------------------------------------------------------------- #


@dataclass
class _RuntimeSnapshot:
    credentials: dict[str, dict[str, str]] = field(default_factory=dict)
    enabled: list[str] = field(default_factory=list)
    loaded_at: float = 0.0


_SNAPSHOT: _RuntimeSnapshot = _RuntimeSnapshot(loaded_at=0.0)


def invalidate() -> None:
    """使运行期快照立即失效（配置写入后调用）。"""
    _SNAPSHOT.loaded_at = 0.0


def _snapshot_is_fresh() -> bool:
    return _SNAPSHOT.loaded_at > 0 and (time.monotonic() - _SNAPSHOT.loaded_at) < SNAPSHOT_TTL_SECONDS


async def refresh(db: AsyncSession, *, force: bool = False) -> None:
    """从 DB 重建运行期快照（TTL 内跳过）。"""
    if not force and _snapshot_is_fresh():
        return
    try:
        credentials = await _decrypted_credentials(db)
        enabled = await load_enabled_channels(db)
    except Exception:  # noqa: BLE001 - 配置读取失败不应打断支付链路
        logger.exception("payment config refresh failed; keeping previous snapshot")
        return
    _SNAPSHOT.credentials = credentials
    _SNAPSHOT.enabled = enabled
    _SNAPSHOT.loaded_at = time.monotonic()


def resolve(channel: str, key: str) -> str | None:
    """同步读取渠道配置值：运行期快照（DB）> 环境变量 > None。"""
    value = (_SNAPSHOT.credentials.get(channel) or {}).get(key)
    if value:
        return value
    env_value = os.getenv(key)
    return env_value or None


def is_channel_enabled(channel: str) -> bool:
    """同步判定渠道是否启用（快照未加载时按默认集合兜底）。"""
    enabled = _SNAPSHOT.enabled or list(DEFAULT_ENABLED_CHANNELS)
    return channel.lower() in {c.lower() for c in enabled}


# --------------------------------------------------------------------------- #
# 读写（DB）
# --------------------------------------------------------------------------- #


async def _load_channel_row(db: AsyncSession) -> ORMSystemConfig | None:
    return (
        await db.execute(select(ORMSystemConfig).where(ORMSystemConfig.key == CHANNEL_CONFIG_KEY))
    ).scalar_one_or_none()


def _decode_secret_map(row: ORMSystemConfig | None) -> dict[str, dict[str, str]]:
    """解密 ``secret_value`` → {channel: {field: 明文}}；损坏记录按空处理并告警。"""
    if row is None or not row.secret_value:
        return {}
    try:
        raw = decrypt_str(str(row.secret_value))
        payload = json.loads(raw) if raw else {}
    except Exception:  # noqa: BLE001 - 历史脏数据/密钥轮换后无法解密，不应导致支付全挂
        logger.warning("payment channel secret blob is not decryptable; treating as empty")
        return {}
    if not isinstance(payload, dict):
        return {}
    result: dict[str, dict[str, str]] = {}
    for channel, values in payload.items():
        if isinstance(values, dict):
            result[str(channel)] = {str(k): str(v) for k, v in values.items() if v not in (None, "")}
    return result


async def _decrypted_credentials(db: AsyncSession) -> dict[str, dict[str, str]]:
    row = await _load_channel_row(db)
    return _decode_secret_map(row)


async def load_enabled_channels(db: AsyncSession) -> list[str]:
    """启用渠道集合：app_settings ``payment.enabled_channels`` > env > 默认 mock。"""
    row = (await db.execute(select(ORMAppSetting).where(ORMAppSetting.key == ENABLED_SETTING_KEY))).scalar_one_or_none()
    value = row.value if row is not None else None
    if isinstance(value, dict):
        enabled = value.get(ENABLED_FIELD)
        if isinstance(enabled, list):
            return [str(c).strip().lower() for c in enabled if str(c).strip()]
    raw_env = os.getenv("FORGE_PAYMENT_ENABLED_CHANNELS")
    if raw_env:
        channels = [c.strip().lower() for c in raw_env.split(",") if c.strip()]
        if channels:
            return channels
    return list(DEFAULT_ENABLED_CHANNELS)


async def _payment_setting(db: AsyncSession) -> dict[str, Any]:
    row = (await db.execute(select(ORMAppSetting).where(ORMAppSetting.key == ENABLED_SETTING_KEY))).scalar_one_or_none()
    value = row.value if row is not None else None
    return dict(value) if isinstance(value, dict) else {}


async def save_enabled_channels(
    db: AsyncSession,
    channels: list[str],
    updated_by: str | None = None,
) -> list[str]:
    """整体保存启用渠道集合（顺序即 C 端展示顺序）。"""
    ordered: list[str] = []
    seen: set[str] = set()
    for channel in channels:
        name = str(channel).strip().lower()
        if not name or name in seen:
            continue
        get_spec_registry().require(name)
        seen.add(name)
        ordered.append(name)
    if not ordered:
        raise APIError(
            ErrorCode.PAYMENT_CHANNEL_LAST_REQUIRED,
            message="At least one payment channel must stay enabled.",
        )
    setting = await _payment_setting(db)
    setting[ENABLED_FIELD] = ordered
    row = (await db.execute(select(ORMAppSetting).where(ORMAppSetting.key == ENABLED_SETTING_KEY))).scalar_one_or_none()
    if row is None:
        row = ORMAppSetting(key=ENABLED_SETTING_KEY, value=setting, updated_by=updated_by)
        db.add(row)
    else:
        row.value = cast(Any, setting)
        row.updated_by = cast(Any, updated_by)
    invalidate()
    return ordered


async def set_channel_enabled(
    db: AsyncSession,
    channel: str,
    enabled: bool,
    updated_by: str | None = None,
) -> list[str]:
    """单独启停某个渠道，返回保存后的启用集合。"""
    name = channel.strip().lower()
    get_spec_registry().require(name)
    current = await load_enabled_channels(db)
    if enabled and name not in current:
        current.append(name)
    elif not enabled:
        current = [c for c in current if c != name]
    if not current:
        raise APIError(
            ErrorCode.PAYMENT_CHANNEL_LAST_REQUIRED,
            message="At least one payment channel must stay enabled.",
        )
    return await save_enabled_channels(db, current, updated_by=updated_by)


async def save_credentials(
    db: AsyncSession,
    channel: str,
    values: dict[str, Any],
    updated_by: str | None = None,
) -> None:
    """保存渠道凭证：敏感字段加密入库，空值保留原值，``__CLEAR__`` 表示清除。"""
    name = channel.strip().lower()
    spec = get_spec_registry().require(name)
    if not spec.fields:
        raise APIError(
            ErrorCode.VALIDATION_ERROR,
            message=f"Payment channel '{name}' has no configurable credentials.",
        )
    allowed = {f.key: f for f in spec.fields}
    unknown = [k for k in values if k not in allowed]
    if unknown:
        raise APIError(
            ErrorCode.VALIDATION_ERROR,
            message=f"Unsupported credential field(s): {', '.join(sorted(unknown))}",
        )

    row = await _load_channel_row(db)
    plain_map: dict[str, Any] = {}
    secret_map: dict[str, dict[str, str]] = {}
    if row is not None:
        plain_map = dict(row.value) if isinstance(row.value, dict) else {}
        secret_map = _decode_secret_map(row)

    channel_plain: dict[str, Any] = dict(plain_map.get(name) or {})
    channel_secret: dict[str, str] = dict(secret_map.get(name) or {})

    for key, raw in values.items():
        if raw is None:
            continue
        text = str(raw).strip()
        target = channel_secret if allowed[key].type == "secret" else channel_plain
        if text == CLEAR_SENTINEL:
            target.pop(key, None)
            continue
        if text == "":
            # 留空 = 保留原值（避免前端无法回显明文时误清空）
            continue
        if allowed[key].type == "select":
            options = {o["value"] for o in allowed[key].options}
            if options and text not in options:
                raise APIError(
                    ErrorCode.VALIDATION_ERROR,
                    message=f"Invalid value for {key}: {text}",
                )
        target[key] = cast(Any, text)

    secret_map[name] = channel_secret
    plain_map[name] = channel_plain

    encrypted = encrypt_str(json.dumps(secret_map, ensure_ascii=False)) if secret_map else None
    if row is None:
        row = ORMSystemConfig(
            key=CHANNEL_CONFIG_KEY,
            value=plain_map,
            secret_value=encrypted,
            is_secret=bool(secret_map),
            updated_by=updated_by,
        )
        db.add(row)
    else:
        row.value = cast(Any, plain_map)
        row.secret_value = cast(Any, encrypted)
        row.is_secret = cast(Any, bool(secret_map))
        row.updated_by = cast(Any, updated_by)
    invalidate()


async def load_channel_states(db: AsyncSession) -> list[dict[str, Any]]:
    """Admin 配置页数据源：渠道 + 启停 + 凭证（脱敏）。"""
    row = await _load_channel_row(db)
    plain_map: dict[str, Any] = dict(row.value) if row is not None and isinstance(row.value, dict) else {}
    secret_map = _decode_secret_map(row)
    enabled = await load_enabled_channels(db)
    enabled_set = {c.lower() for c in enabled}

    states: list[dict[str, Any]] = []
    for name in _all_channels():
        spec = get_spec_registry().get(name) or ChannelSpec(channel=name, name=name, description="")
        channel_plain = plain_map.get(name) or {}
        channel_secret = secret_map.get(name) or {}
        fields: list[dict[str, Any]] = []
        for f in spec.fields:
            is_secret = f.type == "secret"
            value = "" if is_secret else str(channel_plain.get(f.key) or "")
            saved_value = str(channel_secret.get(f.key) or "") if is_secret else value
            fields.append(
                {
                    **f.to_dict(),
                    "value": value,
                    "saved": bool(saved_value),
                    "masked": mask_secret(saved_value) if (is_secret and saved_value) else "",
                }
            )
        states.append(
            {
                "channel": name,
                "name": spec.name,
                "description": spec.description,
                "enabled": name in enabled_set,
                "configured": _is_configured(spec, channel_plain, channel_secret),
                "fields": fields,
                "docs_url": spec.docs_url,
            }
        )
    return states


def _all_channels() -> list[str]:
    """已注册通道，按各适配器 spec 声明的 order 排序。"""
    return get_spec_registry().channels()


def _is_configured(spec: ChannelSpec, plain: dict[str, Any], secret: dict[str, str]) -> bool:
    """凭证是否齐备：DB 与 env 合并判定。"""
    required = spec.configured_when
    if not required:
        return True
    for key in required:
        if secret.get(key):
            continue
        if plain.get(key):
            continue
        if os.getenv(key):
            continue
        return False
    return True


# --------------------------------------------------------------------------- #
# 连通性测试
# --------------------------------------------------------------------------- #


async def test_channel(db: AsyncSession, channel: str) -> dict[str, Any]:
    """用当前生效配置做一次只读连通性探测（不产生任何扣款）。

    探测逻辑由各通道适配器实现（``PaymentChannel.probe``）：新增渠道只写适配器，
    本模块不再维护 ``if stripe / if paypal`` 分支。
    """
    name = channel.strip().lower()
    await refresh(db, force=True)

    from forge.application.services.payment_gateway import get_payment_registry

    return await get_payment_registry().get(name).probe()
