"""权限载荷与前端判定数据源（TM-08 / EXECUTION-PLAN-RBAC 阶段 4.2.2）。

前端 `v-permission` 指令与路由守卫都读 `/auth/me` 的 `permissions` 字段，
因此该字段必须与后端 `require_permission` 使用同一份角色矩阵——否则会出现
「按钮可见但点击 403」或「有权限却看不到按钮」的双向不一致。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from rbac_support import bearer, make_token, session_for
from route_matrix import permission_codes, scan_routes

from forge.main.rbac import ROLE_PERMISSIONS, seed_role_permissions

ClientFactory = Callable[[Any], TestClient]
ME_URL = "/api/admin/v1/auth/me"
ROUTE_CODES = set(permission_codes(scan_routes()))
SEED = {role: set(seed_role_permissions(role)) for role in ROLE_PERMISSIONS}


def fetch_me(client: TestClient) -> dict[str, Any]:
    response = client.get(ME_URL)
    assert response.status_code == 200, f"/auth/me 返回 {response.status_code}: {response.text[:200]}"
    return response.json()


@pytest.mark.parametrize("role", sorted(role for role in ROLE_PERMISSIONS if role != "super_admin"))
def test_me_permissions_match_role_matrix(api_client: ClientFactory, role: str) -> None:
    """普通角色的 permissions 必须等于种子矩阵中该角色的权限集合（超管见通配符用例）。"""
    client = api_client(session_for(roles=(role,)))
    client.headers.update(bearer(make_token(f"{role}@forge.test", role=role)))
    payload = fetch_me(client)
    assert payload["roles"] == [role]
    assert set(payload["permissions"]) == SEED[role]


def test_me_permissions_for_super_admin_is_wildcard(api_client: ClientFactory) -> None:
    """超管以通配符 `*` 表达全权，前端判定需识别该值。"""
    client = api_client(session_for(roles=("super_admin",)))
    client.headers.update(bearer(make_token("root@forge.test", role="super_admin")))
    assert fetch_me(client)["permissions"] == ["*"]


def test_me_permissions_never_exceed_routable_codes(api_client: ClientFactory) -> None:
    """任何角色下发的权限码都必须是后端真实存在的权限码（防幽灵权限）。"""
    known = set().union(*SEED.values())
    for role in sorted(ROLE_PERMISSIONS):
        client = api_client(session_for(roles=(role,)))
        client.headers.update(bearer(make_token(f"{role}@forge.test", role=role)))
        granted = set(fetch_me(client)["permissions"]) - {"*"}
        assert granted <= known, f"{role} 下发未知权限码：{granted - known}"


def test_admin_only_permission_codes_are_not_granted_to_others() -> None:
    """高敏权限码只能落在 admin/super_admin，防止误配到运营或客服。"""
    sensitive = {
        "admin_users:manage",
        "admin_roles:manage",
        "settings:manage",
        "site_config:manage",
        "payment_config:manage",
        "mcp_keys:manage",
    }
    for role in ("operator", "support"):
        assert not (SEED[role] & sensitive), f"{role} 不应持有 {sorted(SEED[role] & sensitive)}"


def test_support_permission_set_is_minimal() -> None:
    """客服角色权限收敛在订单查询/退款 + 沟通 + 首页，不得扩张。"""
    assert SEED["support"] == {
        "dashboard:view",
        "orders:view",
        "orders:detail",
        "orders:refund",
        "chat_requests:view",
    }


def test_routable_codes_without_seed_are_tracked() -> None:
    """路由在用但种子未定义的权限码必须显式登记（当前仅超管可达）。"""
    orphans = ROUTE_CODES - set().union(*SEED.values())
    assert orphans == {
        "content:manage",
        "exchange_rate:view",
        "exchange_rate:manage",
        "orders:manage",
        "resources:manage",
    }, f"孤儿权限码发生变化：{sorted(orphans)}"
