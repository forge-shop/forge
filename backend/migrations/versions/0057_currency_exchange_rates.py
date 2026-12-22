"""multi-currency exchange rates（TM-04 多币种汇率落单）

Revision ID: 0057_currency_exchange_rates
Revises: 0056_payment_webhook_events
Create Date: 2026-12-22

新增：
1. 汇率台账 ``currency_exchange_rates``（``(base_currency, quote_currency)`` 唯一，
   ``rate`` 语义为 ``1 base = rate quote``）；
2. 订单汇率快照列：``orders.base_currency`` / ``exchange_rate`` /
   ``exchange_rate_source`` / ``exchange_rate_at``；
3. 订单行基准币种原价 ``order_items.base_price``（订单行 ``price`` 变为结算币种金额，
   ``base_price`` 保留站点定价基准币种金额，便于对账与退款换算）；
4. 权限码 ``exchange_rate:view`` / ``exchange_rate:manage``（授予 admin 角色，
   super_admin 走通配 '*'）。

全部语句幂等（IF NOT EXISTS / ON CONFLICT），可重复执行。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0057_currency_exchange_rates"
down_revision: str | Sequence[str] | None = "0056_payment_webhook_events"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EXCHANGE_RATE_PERMISSIONS: list[tuple[str, str, str]] = [
    ("exchange_rate", "exchange_rate:view", "汇率配置-查看"),
    ("exchange_rate", "exchange_rate:manage", "汇率配置-管理"),
]


def upgrade() -> None:
    # 1) 汇率台账
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS currency_exchange_rates (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            base_currency varchar(3) NOT NULL,
            quote_currency varchar(3) NOT NULL,
            rate numeric(20, 10) NOT NULL,
            source varchar(50) NOT NULL DEFAULT 'manual',
            effective_from timestamp NOT NULL DEFAULT now(),
            created_at timestamp NOT NULL DEFAULT now(),
            updated_at timestamp NOT NULL DEFAULT now(),
            CONSTRAINT uq_currency_exchange_rates_pair UNIQUE (base_currency, quote_currency),
            CONSTRAINT ck_currency_exchange_rates_rate_positive CHECK (rate > 0)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_currency_exchange_rates_base_currency ON currency_exchange_rates (base_currency)"
    )

    # 2) 订单汇率快照列（历史订单保持 NULL，表示按基准币种单币种结算）
    op.execute("ALTER TABLE orders ADD COLUMN IF NOT EXISTS base_currency varchar(3)")
    op.execute("ALTER TABLE orders ADD COLUMN IF NOT EXISTS exchange_rate numeric(20, 10)")
    op.execute("ALTER TABLE orders ADD COLUMN IF NOT EXISTS exchange_rate_source varchar(50)")
    op.execute("ALTER TABLE orders ADD COLUMN IF NOT EXISTS exchange_rate_at timestamp")

    # 3) 订单行基准币种原价，历史数据以当时 price 回填（历史订单全部按基准币种计价）
    op.execute("ALTER TABLE order_items ADD COLUMN IF NOT EXISTS base_price numeric(12, 2)")
    op.execute("UPDATE order_items SET base_price = price WHERE base_price IS NULL")

    # 4) 权限码
    for module, code, display in EXCHANGE_RATE_PERMISSIONS:
        op.execute(
            sa.text(
                "INSERT INTO permissions (id, code, display_name, module, created_at) "
                "VALUES (gen_random_uuid(), :code, :display, :module, now()) "
                "ON CONFLICT (code) DO UPDATE SET display_name = EXCLUDED.display_name, module = EXCLUDED.module"
            ).bindparams(code=code, display=display, module=module)
        )
        op.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission_id) "
                "SELECT r.id, p.id FROM roles r, permissions p "
                "WHERE r.name = 'admin' AND p.code = :code "
                "ON CONFLICT DO NOTHING"
            ).bindparams(code=code)
        )


def downgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN "
            "(SELECT id FROM permissions WHERE code IN ('exchange_rate:view', 'exchange_rate:manage'))"
        )
    )
    op.execute(sa.text("DELETE FROM permissions WHERE code IN ('exchange_rate:view', 'exchange_rate:manage')"))
    op.execute("ALTER TABLE order_items DROP COLUMN IF EXISTS base_price")
    op.execute("ALTER TABLE orders DROP COLUMN IF EXISTS exchange_rate_at")
    op.execute("ALTER TABLE orders DROP COLUMN IF EXISTS exchange_rate_source")
    op.execute("ALTER TABLE orders DROP COLUMN IF EXISTS exchange_rate")
    op.execute("ALTER TABLE orders DROP COLUMN IF EXISTS base_currency")
    op.execute("DROP INDEX IF EXISTS ix_currency_exchange_rates_base_currency")
    op.execute("DROP TABLE IF EXISTS currency_exchange_rates")
