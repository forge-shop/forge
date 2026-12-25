"""auth_refresh_tokens: C 端 refresh token 轮换台账（TM-05）

背景：P1-3 记录 access_token 30 分钟而前端 Cookie 7 天，过期后 401 直接清 token 跳登录，
用户每半小时被踢出一次。修复方式为「短效 access + 长效 refresh + 使用后轮换」，
轮换需要服务端状态来识别重放，故新增本表。

表结构要点：
- jti 唯一，与 JWT 内 jti 声明一一对应（不落令牌原文）；
- revoked_at 非空表示已轮换 / 已登出，再次使用判定为泄露重放；
- replaced_by 串联轮换链，便于审计同一会话族。

幂等：CREATE TABLE IF NOT EXISTS / CREATE INDEX IF NOT EXISTS，可重复执行。

Revision ID: 0058_auth_refresh_tokens
Revises: 0056_payment_webhook_events
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0058_auth_refresh_tokens"
down_revision: str | Sequence[str] | None = "0057_currency_exchange_rates"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS auth_refresh_tokens (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            jti varchar(64) NOT NULL,
            user_id uuid NOT NULL,
            email varchar(320) NOT NULL,
            role varchar(20) NOT NULL DEFAULT 'customer',
            expires_at timestamp without time zone NOT NULL,
            revoked_at timestamp without time zone NULL,
            replaced_by varchar(64) NULL,
            user_agent varchar(300) NULL,
            ip varchar(64) NULL,
            created_at timestamp without time zone NOT NULL DEFAULT now(),
            CONSTRAINT uq_auth_refresh_tokens_jti UNIQUE (jti)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_auth_refresh_tokens_user_id
            ON auth_refresh_tokens (user_id)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_auth_refresh_tokens_expires_at
            ON auth_refresh_tokens (expires_at)
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS auth_refresh_tokens")
