"""0060_widen_admin_users_role

Revises: 0059_admin_manage_permission_codes
Create Date: 2026-12-30

修复 TM-18：``admin_users.role`` 为 ``VARCHAR(20)``，而 ``roles.name`` 为 ``VARCHAR(50)``。
``api/admin/v1/admin_users.py::assign_roles`` 会把首个角色名回写到 ``admin_users.role``
（该列保留为首个角色名的兼容字段）。角色名长度在 21~50 之间时创建成功，但分配给管理员
时触发 ``asyncpg.StringDataRightTruncationError: value too long for type character varying(20)``，
接口返回 500 而非 400，且角色分配整体失败。

本迁移将 ``admin_users.role`` 放宽到 ``VARCHAR(64)``：覆盖 ``roles.name`` 上限 50 并留余量，
``RoleCreate.name`` 同步补 ``max_length=50`` 与 ``roles.name`` 对齐，超长在请求校验阶段
返回 422，不再落到数据库层 500。

downgrade 使用 ``left(role, 20)`` 截断，避免库内已存在 21~64 字符角色名时降级失败。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0060_widen_admin_users_role"
down_revision: str | None = "0059_admin_manage_permission_codes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "admin_users",
        "role",
        existing_type=sa.String(length=20),
        type_=sa.String(length=64),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "admin_users",
        "role",
        existing_type=sa.String(length=64),
        type_=sa.String(length=20),
        existing_nullable=False,
        postgresql_using="left(role, 20)",
    )
