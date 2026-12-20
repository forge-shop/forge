"""payment_webhook_events: 支付 Webhook 事件幂等台账（TM-03）

背景：渠道 Webhook 为 at-least-once 投递，重复事件需要事件级去重；原实现只依赖
"订单已 paid 即跳过" 的业务幂等，退款与未匹配订单的重复事件仍会被反复处理。

本迁移新增事件台账表 payment_webhook_events：
- 唯一约束 uq_payment_webhook_events_channel_event (channel, event_id) 用于原子认领去重；
- status 状态机 processing -> processed | failed，failed 允许渠道重投重试；
- payload_hash 保存请求体指纹，供渠道无事件 ID 时兜底去重与事后取证。

幂等：CREATE TABLE IF NOT EXISTS / CREATE INDEX IF NOT EXISTS，可重复执行。

Revision ID: 0056_payment_webhook_events
Revises: 0055_ai_chat_service
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0056_payment_webhook_events"
down_revision: str | Sequence[str] | None = "0055_ai_chat_service"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS payment_webhook_events (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            channel varchar(32) NOT NULL,
            event_id varchar(191) NOT NULL,
            event_type varchar(64) NOT NULL,
            status varchar(16) NOT NULL DEFAULT 'processing',
            payload_hash varchar(64) NOT NULL,
            order_id uuid NULL,
            attempts integer NOT NULL DEFAULT 1,
            received_at timestamp without time zone NOT NULL DEFAULT now(),
            processed_at timestamp without time zone NULL,
            last_error varchar(500) NULL,
            CONSTRAINT uq_payment_webhook_events_channel_event UNIQUE (channel, event_id)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_payment_webhook_events_status_received
            ON payment_webhook_events (status, received_at)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_payment_webhook_events_order_id
            ON payment_webhook_events (order_id)
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS payment_webhook_events")
