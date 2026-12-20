"""支付 Webhook 事件级幂等（TM-03）。

为什么需要它
------------
渠道（Stripe / PayPal）的 Webhook 是 **at-least-once** 投递：同一条事件在网络抖动、
上游重试、`stripe events resend`、多副本同时接单等情况下会到达多次。单纯的
"订单已 paid 就跳过" 只是业务结果幂等，无法覆盖：

- 退款事件（当前不改变订单状态，重复到达会反复覆盖 order.payment_channel_meta）；
- 未匹配到订单的事件（每次都要走完整解析 + 查询）；
- 多实例并发处理同一事件（两个进程可能同时读到 payment_status != paid 而双写）。

本模块提供 **事件级** 幂等：先原子地"认领"事件，认领成功者才允许执行业务逻辑。

设计要点
--------
1. 唯一键 ``(channel, event_id)``：同渠道同事件只可能有一条台账记录。
   事件 ID 取渠道事件体顶层 ``id``；渠道无事件 ID 时退化为请求体 SHA-256 指纹
   （见 ``payload_fingerprint``），保证仍能去重。
2. 认领 = PG 原子 upsert：``INSERT ... ON CONFLICT (channel, event_id) DO UPDATE ...
   WHERE 可重试`` + ``RETURNING id``。冲突且不满足重试条件时 `RETURNING` 无行，
   即视为"别人已处理"的重复事件，不需要额外加锁或 SELECT 先行判断。
3. 状态机 ``processing -> processed | failed``：
   - ``processed`` 是终态，永不被重新认领；
   - ``failed`` 允许渠道重投重试（消费方修复后可自愈）；
   - ``processing`` 只在超过 ``PROCESSING_STALE_AFTER`` 仍未落终态时允许重新认领，
     以覆盖"进程崩溃导致事件卡在处理中"的场景。
4. 事务边界：业务变更与 ``mark_processed`` 在 **同一事务** 提交，避免出现
   "台账标记已处理但订单没改成 paid"的静默丢单；失败则回滚业务再单独记 failed。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from forge.infrastructure.persistence.models import ORMPaymentWebhookEvent

STATUS_PROCESSING = "processing"
STATUS_PROCESSED = "processed"
STATUS_FAILED = "failed"

# 处理中超过该时长仍未落终态，视为上一次处理已中断，允许重新认领（重试）。
PROCESSING_STALE_AFTER = timedelta(minutes=5)

# 事件 ID 为渠道原始值，超长时截断到列宽内（varchar(191)，留足索引余量）。
EVENT_ID_MAX_LEN = 191
LAST_ERROR_MAX_LEN = 500


def payload_fingerprint(raw_body: bytes) -> str:
    """请求体指纹：渠道缺事件 ID 时的去重兜底键。"""

    return hashlib.sha256(raw_body or b"").hexdigest()


def event_key(event_id: str | None, fingerprint: str) -> str:
    """事件去重键：优先渠道事件 ID，其次请求体指纹。"""

    key = (event_id or "").strip() or f"sha256:{fingerprint}"
    return key[:EVENT_ID_MAX_LEN]


def _now() -> datetime:
    # 台账列是 TIMESTAMP WITHOUT TIME ZONE；naive UTC 避免 asyncpg aware/naive 混用。
    return datetime.now(UTC).replace(tzinfo=None)


@dataclass(frozen=True)
class EventClaim:
    """认领结果：``claimed=False`` 表示这是重复事件，必须短路返回。"""

    claimed: bool
    record_id: Any | None = None
    event_key: str = ""


async def claim_event(
    db: AsyncSession,
    *,
    channel: str,
    event_id: str,
    event_type: str,
    payload_hash: str,
) -> EventClaim:
    """原子认领事件；返回 ``claimed=False`` 说明已处理过（或正被其他副本处理）。"""

    now = _now()
    stmt = (
        pg_insert(ORMPaymentWebhookEvent)
        .values(
            channel=channel,
            event_id=event_id,
            event_type=event_type,
            status=STATUS_PROCESSING,
            payload_hash=payload_hash,
            attempts=1,
            received_at=now,
        )
        .on_conflict_do_update(
            index_elements=["channel", "event_id"],
            set_={
                "event_type": event_type,
                "payload_hash": payload_hash,
                "status": STATUS_PROCESSING,
                "attempts": ORMPaymentWebhookEvent.attempts + 1,
                "received_at": now,
            },
            where=(
                (ORMPaymentWebhookEvent.status == STATUS_FAILED)
                | (
                    (ORMPaymentWebhookEvent.status == STATUS_PROCESSING)
                    & (ORMPaymentWebhookEvent.received_at < now - PROCESSING_STALE_AFTER)
                )
            ),
        )
        .returning(ORMPaymentWebhookEvent.id)
    )
    record_id = (await db.execute(stmt)).scalar_one_or_none()
    if record_id is None:
        return EventClaim(claimed=False, event_key=event_id)
    return EventClaim(claimed=True, record_id=record_id, event_key=event_id)


async def mark_processed(
    db: AsyncSession,
    record_id: Any,
    *,
    order_id: Any | None = None,
) -> None:
    """标记事件处理完成（与业务变更同事务提交）。"""

    record = await db.get(ORMPaymentWebhookEvent, record_id)
    if record is None:
        return
    record.status = STATUS_PROCESSED  # type: ignore[assignment]
    record.processed_at = _now()  # type: ignore[assignment]
    record.last_error = None  # type: ignore[assignment]
    if order_id is not None:
        record.order_id = order_id
    await db.flush()


async def mark_failed(db: AsyncSession, record_id: Any, *, error: str) -> None:
    """标记事件处理失败，允许渠道重投后重试。"""

    record = await db.get(ORMPaymentWebhookEvent, record_id)
    if record is None:
        return
    record.status = STATUS_FAILED  # type: ignore[assignment]
    record.last_error = (error or "")[:LAST_ERROR_MAX_LEN] or "unknown error"  # type: ignore[assignment]
    await db.flush()
