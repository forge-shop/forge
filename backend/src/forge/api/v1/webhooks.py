"""统一支付 Webhook 入口（多渠道适配器 P0）。

- POST /webhooks/{channel}：按渠道名路由到对应 PaymentChannel.handle_webhook
  （渠道自行完成签名验签并归一化为 WebhookEvent）。
- 已验签事件按 event_type 驱动订单状态：
    payment.captured  -> 按 session_id 定位订单并 mark_paid（幂等：已支付直接跳过）
    payment.refunded  -> 本期仅记录，不改变订单状态（退款流水接入后续迭代）
    order.approved    -> 客户端流程提示，不落库
- 事件级幂等（TM-03）：验签后先按 (channel, event_id) 在 payment_webhook_events
  原子认领；重复投递直接短路返回 200 duplicate=true，只有认领成功者驱动订单状态。
  渠道无事件 ID 时退化用请求体 SHA-256 指纹作为去重键。
"""

from __future__ import annotations

import json
from typing import Any, cast

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from forge.application.services import payment_config_service
from forge.application.services.payment_gateway import WebhookEvent, get_payment_registry
from forge.application.services.payment_webhook_idempotency import (
    claim_event,
    event_key,
    mark_failed,
    mark_processed,
    payload_fingerprint,
)
from forge.infrastructure.persistence.models import ORMOrder
from forge.infrastructure.persistence.repositories.order_repo import SQLAlchemyCustomerOrderRepository
from forge.main.dependencies import get_db

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])


async def _find_order_by_session(db: AsyncSession, session_id: str | None) -> ORMOrder | None:
    if not session_id:
        return None
    row = (
        await db.execute(select(ORMOrder).where(ORMOrder.payment_intent_id == session_id).limit(1))
    ).scalar_one_or_none()
    if row is None:
        row = (
            await db.execute(select(ORMOrder).where(ORMOrder.payment_transaction_id == session_id).limit(1))
        ).scalar_one_or_none()
    return row


@router.post("/{channel}")
async def receive_webhook(
    channel: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """渠道 webhook 统一入口：验签 -> 归一化 -> 驱动订单状态。

    原始请求体（raw bytes）必须原样传给渠道：Stripe 的 Stripe-Signature 是
    对 "<timestamp>.<raw body>" 计算的 HMAC，重新序列化 JSON 会导致验签必然失败。
    """
    # 刷新渠道运行期配置，保证 webhook 验签用的是后台最新配置的签名密钥
    await payment_config_service.refresh(db)
    payment_channel = get_payment_registry().get(channel)
    headers = dict(request.headers)
    raw_body = await request.body()
    body: dict[str, Any] = json.loads(raw_body) if raw_body else {}
    event = await payment_channel.handle_webhook(headers, body, raw_body)

    # 事件级幂等（TM-03）：先原子认领，认领成功者才允许驱动订单状态
    fingerprint = payload_fingerprint(raw_body)
    claim = await claim_event(
        db,
        channel=channel,
        event_id=event_key(event.event_id, fingerprint),
        event_type=event.event_type,
        payload_hash=fingerprint,
    )
    # 认领记录先独立提交：即便业务处理回滚，台账仍存在，才能被标记 failed 并接受渠道重投
    await db.commit()
    if not claim.claimed:
        return {"received": "true", "duplicate": "true"}

    try:
        order = await _apply_event(db, channel, event)
        await mark_processed(db, claim.record_id, order_id=order.id if order is not None else None)
        await db.commit()
    except Exception as exc:
        # 先回滚业务变更，再把台账置 failed（允许重投重试），最后原样抛出交由渠道重试
        await db.rollback()
        await mark_failed(db, claim.record_id, error=f"{type(exc).__name__}: {exc}")
        await db.commit()
        raise

    return {"received": "true", "duplicate": "false"}


async def _apply_event(db: AsyncSession, channel: str, event: WebhookEvent) -> ORMOrder | None:
    """把已验签事件映射为订单状态变更；返回被影响的订单，无匹配订单返回 None。"""
    if event.event_type == "payment.captured":
        order = await _find_order_by_session(db, event.session_id)
        if order is not None and order.payment_status != "paid":
            business_method = str(order.payment_method or "card").lower()
            if business_method not in {"card", "paypal"}:
                business_method = "card"
            await SQLAlchemyCustomerOrderRepository.mark_paid(
                db,
                order,
                business_method,
                payment_intent_id=event.session_id,
                payment_transaction_id=event.transaction_id,
                payment_channel_meta={"channel": channel, "webhook": "payment.captured", "raw": event.raw},
            )
        return order
    if event.event_type == "payment.refunded":
        # 本期仅记录（退款流水接入后续迭代）；不改变订单状态避免误判。
        order = await _find_order_by_session(db, event.transaction_id)
        if order is not None:
            order.payment_channel_meta = cast(
                Any,
                {**(order.payment_channel_meta or {}), "last_refund_webhook": event.raw},
            )
            return order
    return None
