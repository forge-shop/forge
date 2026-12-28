"""0059_admin_manage_permission_codes
Revises: 0058_auth_refresh_tokens
Create Date: 2026-12-28

补齐 TM-16 缺口：接口已用 ``require_permission`` 引用、但静态种子矩阵未定义的动作码
``content:manage`` / ``orders:manage`` / ``resources:manage``。

- ``content:manage``：``api/admin/v1/content.py`` 内容增删改（banner / 文章 / 页面）
- ``orders:manage``：``api/admin/v1/orders.py`` + ``returns.py`` 发货 / 取消 / 确认收货 / 退货裁决
- ``resources:manage``：``api/admin/v1/resources.py`` 资源重命名 / 删除 / 移动

授予 admin 与 operator（运营承担内容与订单推进职责）；support 仅保留查询与退款，不授予。
定义与 ``forge.main.rbac.ROLE_PERMISSIONS`` 同步，super_admin 走通配 '*'。
幂等：ON CONFLICT DO UPDATE / DO NOTHING，可重复执行。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0059_admin_manage_permission_codes"
down_revision: str | Sequence[str] | None = "0058_auth_refresh_tokens"
depends_on: str | Sequence[str] | None = None

MANAGE_PERMISSIONS: list[tuple[str, str, str, tuple[str, ...]]] = [
    ("content", "content:manage", "内容管理-管理", ("admin", "operator")),
    ("orders", "orders:manage", "订单管理-管理", ("admin", "operator")),
    ("resources", "resources:manage", "资源管理-管理", ("admin", "operator")),
]


def upgrade() -> None:
    for module, code, display, roles in MANAGE_PERMISSIONS:
        op.execute(
            sa.text(
                "INSERT INTO permissions (id, code, display_name, module, created_at) "
                "VALUES (gen_random_uuid(), :code, :display, :module, now()) "
                "ON CONFLICT (code) DO UPDATE SET display_name = EXCLUDED.display_name, module = EXCLUDED.module"
            ).bindparams(code=code, display=display, module=module)
        )
        for role in roles:
            op.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id) "
                    "SELECT r.id, p.id FROM roles r, permissions p "
                    "WHERE r.name = :role AND p.code = :code "
                    "ON CONFLICT DO NOTHING"
                ).bindparams(role=role, code=code)
            )


def downgrade() -> None:
    codes = ", ".join(f"'{code}'" for _, code, _, _ in MANAGE_PERMISSIONS)
    op.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN "
            f"(SELECT id FROM permissions WHERE code IN ({codes}))"
        )
    )
    op.execute(sa.text(f"DELETE FROM permissions WHERE code IN ({codes})"))
