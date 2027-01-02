"""0061_tm12_shipping_providers

Revises: 0060_widen_admin_users_role
Create Date: 2027-01-02

TM-12 物流渠道可插拔（D4 暂定 17TRACK）：

- 新建 ``shipping_providers``：渠道建档表，``code`` 决定使用哪个适配器实现，
  ``credentials`` 存加密后的凭证（读取侧一律脱敏），``config`` 存轨迹链接模板、
  状态映射覆盖、配额阈值等非敏感配置，``priority`` 决定降级顺序。
- 新建 ``shipment_events``：轨迹事件落库副本，``(provider_code, dedupe_key)`` 唯一，
  用于 17TRACK 回调重复投递（失败重试累计可达 235 次）与轮询重复拉取的幂等。
- ``shipments`` 扩 4 列：``provider_code`` / ``carrier_code`` / ``canonical_status`` /
  ``last_tracked_at``。保留 ``status`` 与 ``events`` 兼容既有 Admin 与 C 端读取。
- 种子：``manual`` 默认启用（零依赖兜底），``track17`` 默认停用（待填 API Key）。

幂等：``ON CONFLICT DO NOTHING``，可重复执行。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0061_tm12_shipping_providers"
down_revision: str | Sequence[str] | None = "0060_widen_admin_users_role"
depends_on: str | Sequence[str] | None = None

SEED_PROVIDERS: list[tuple[str, str, str, bool, int]] = [
    ("manual", "手动发货", "manual", True, 10),
    ("track17", "17TRACK", "aggregator", False, 20),
]


def upgrade() -> None:
    op.create_table(
        "shipping_providers",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False, server_default="aggregator"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("credentials", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("config", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("last_probe_at", sa.DateTime(), nullable=True),
        sa.Column("last_probe_ok", sa.Boolean(), nullable=True),
        sa.Column("last_probe_message", sa.Text(), nullable=True),
        sa.Column("quota_total", sa.Integer(), nullable=True),
        sa.Column("quota_used", sa.Integer(), nullable=True),
        sa.Column("quota_remain", sa.Integer(), nullable=True),
        sa.Column("quota_synced_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
    )

    op.create_table(
        "shipment_events",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "shipment_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("shipments.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("provider_code", sa.String(64), nullable=False),
        sa.Column("canonical_status", sa.String(32), nullable=False),
        sa.Column("raw_status", sa.String(128), nullable=True),
        sa.Column("sub_status", sa.String(64), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("location", sa.String(255), nullable=True),
        sa.Column("occurred_at", sa.DateTime(), nullable=True),
        sa.Column("dedupe_key", sa.String(255), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("provider_code", "dedupe_key", name="uq_shipment_events_dedupe"),
    )
    op.create_index(
        "ix_shipment_events_shipment_time",
        "shipment_events",
        ["shipment_id", "occurred_at"],
    )

    op.add_column("shipments", sa.Column("provider_code", sa.String(64), nullable=True))
    op.add_column("shipments", sa.Column("carrier_code", sa.String(64), nullable=True))
    op.add_column("shipments", sa.Column("canonical_status", sa.String(32), nullable=True))
    op.add_column("shipments", sa.Column("last_tracked_at", sa.DateTime(), nullable=True))
    op.create_index("ix_shipments_provider_code", "shipments", ["provider_code"])

    for code, name, kind, enabled, priority in SEED_PROVIDERS:
        op.execute(
            sa.text(
                "INSERT INTO shipping_providers (id, code, name, kind, enabled, priority, credentials, config) "
                "VALUES (gen_random_uuid(), :code, :name, :kind, :enabled, :priority, '{}'::jsonb, '{}'::jsonb) "
                "ON CONFLICT (code) DO NOTHING"
            ).bindparams(code=code, name=name, kind=kind, enabled=enabled, priority=priority)
        )


def downgrade() -> None:
    op.drop_index("ix_shipments_provider_code", table_name="shipments")
    op.drop_column("shipments", "last_tracked_at")
    op.drop_column("shipments", "canonical_status")
    op.drop_column("shipments", "carrier_code")
    op.drop_column("shipments", "provider_code")
    op.drop_index("ix_shipment_events_shipment_time", table_name="shipment_events")
    op.drop_table("shipment_events")
    op.drop_table("shipping_providers")
