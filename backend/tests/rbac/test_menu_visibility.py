"""菜单可见性（TM-08 / EXECUTION-PLAN-RBAC 阶段 4.2.1）。

`/getUserRoutes` 是前端动态菜单的唯一数据源，菜单越权等价于侧边栏泄露
未授权模块入口，因此菜单集合按角色做快照断言（不从实现推导，避免同义反复）。

注意：`hideInMenu` 的详情页路由仍必须下发——前端要靠它注册路由，隐藏只是视觉层。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from rbac_support import bearer, make_token, session_for

ClientFactory = Callable[[Any], TestClient]
ROUTES_URL = "/api/admin/v1/route/getUserRoutes"

# 角色 -> 期望的顶层菜单 id（按 order 顺序）
MENU_SNAPSHOT: dict[str, tuple[str, ...]] = {
    "super_admin": (
        "dashboard",
        "resources",
        "merchandise",
        "sales",
        "customers",
        "ai-probe",
        "site",
        "system",
        "content",
    ),
    "admin": (
        "dashboard",
        "resources",
        "merchandise",
        "sales",
        "customers",
        "ai-probe",
        "site",
        "system",
        "content",
    ),
    "operator": (
        "dashboard",
        "resources",
        "merchandise",
        "sales",
        "customers",
        "site",
    ),
    "support": ("dashboard", "sales", "ai-probe"),
}


def fetch_menu(client: TestClient) -> dict[str, Any]:
    response = client.get(ROUTES_URL)
    assert response.status_code == 200, f"菜单接口返回 {response.status_code}"
    return response.json()


def top_level_ids(payload: dict[str, Any]) -> tuple[str, ...]:
    return tuple(node["id"] for node in payload["routes"])


def walk_ids(payload: dict[str, Any]) -> set[str]:
    ids: set[str] = set()

    def _walk(nodes: list[dict[str, Any]]) -> None:
        for node in nodes:
            ids.add(node["id"])
            if node.get("children"):
                _walk(node["children"])

    _walk(payload["routes"])
    return ids


@pytest.mark.parametrize("role", list(MENU_SNAPSHOT))
def test_menu_matches_role_snapshot(api_client: ClientFactory, role: str) -> None:
    """顶层菜单必须与角色授权快照一致（多一个即越权暴露，少一个即功能丢失）。"""
    client = api_client(session_for(roles=(role,)))
    client.headers.update(bearer(make_token(f"{role}@forge.test", role=role)))
    assert top_level_ids(fetch_menu(client)) == MENU_SNAPSHOT[role]


def test_support_cannot_see_system_modules(api_client: ClientFactory) -> None:
    """客服角色不得看到系统配置、商品、财务等模块入口。"""
    client = api_client(session_for(roles=("support",)))
    client.headers.update(bearer(make_token("support@forge.test", role="support")))
    ids = walk_ids(fetch_menu(client))
    forbidden = {
        "system",
        "settings",
        "admin-users",
        "roles",
        "merchandise",
        "products",
        "pricing",
        "site",
        "customers",
    }
    assert not (ids & forbidden), f"客服菜单泄露：{sorted(ids & forbidden)}"


def test_operator_cannot_see_system_modules(api_client: ClientFactory) -> None:
    """运营角色可管商品与站点装修，但不得看到账号权限与系统配置。"""
    client = api_client(session_for(roles=("operator",)))
    client.headers.update(bearer(make_token("operator@forge.test", role="operator")))
    ids = walk_ids(fetch_menu(client))
    assert not (ids & {"system", "admin-users", "roles", "settings", "ai-config"})
    assert {"merchandise", "products", "site-decoration"} <= ids


def test_menu_payload_does_not_leak_internal_roles(api_client: ClientFactory) -> None:
    """meta.roles 属后端字段，不得下发给前端（防角色清单外泄）。"""
    client = api_client(session_for(roles=("admin",)))
    client.headers.update(bearer(make_token("admin@forge.test", role="admin")))

    def _assert_no_roles(nodes: list[dict[str, Any]]) -> None:
        for node in nodes:
            assert "roles" not in node.get("meta", {}), f"{node['id']} 泄露 meta.roles"
            if node.get("children"):
                _assert_no_roles(node["children"])

    _assert_no_roles(fetch_menu(client)["routes"])


def test_hidden_detail_routes_are_still_delivered(api_client: ClientFactory) -> None:
    """hideInMenu 只隐藏视觉入口，路由注册数据必须下发，否则详情页打不开。"""
    client = api_client(session_for(roles=("admin",)))
    client.headers.update(bearer(make_token("admin@forge.test", role="admin")))
    ids = walk_ids(fetch_menu(client))
    assert {"orders-detail", "products-detail", "content-edit", "site-decoration-editor"} <= ids


def test_menu_requires_authentication(api_client: ClientFactory) -> None:
    """菜单接口本身也必须鉴权，否则未登录即可枚举后台结构。"""
    client = api_client(session_for(roles=("admin",)))
    assert client.get(ROUTES_URL).status_code == 401


def test_multi_role_menu_is_union(api_client: ClientFactory) -> None:
    """多角色账号的菜单取其角色并集，不被首个角色截断。"""
    client = api_client(session_for(roles=("support", "admin")))
    client.headers.update(bearer(make_token("multi@forge.test", role="support")))
    ids = top_level_ids(fetch_menu(client))
    assert ids == MENU_SNAPSHOT["admin"], f"多角色菜单未取并集：{ids}"


# 已知漂移：权限种子给 operator 授了 ai_probe:view，但菜单树 ai-probe 节点的 roles
# 仍为 super_admin/admin/support，导致"接口放行、菜单无入口"。此处登记为棘轮，
# 若后续放宽菜单或收紧权限种子，本用例会失败并提示同步 MENU_SNAPSHOT。
KNOWN_MENU_PERMISSION_DRIFT = {("operator", "ai-probe")}


def test_known_menu_permission_drift_is_registered(api_client: ClientFactory) -> None:
    """菜单 roles 与权限码不一致的项必须逐条登记，避免静默漂移。"""
    client = api_client(session_for(roles=("operator",)))
    client.headers.update(bearer(make_token("operator@forge.test", role="operator")))
    ids = top_level_ids(fetch_menu(client))
    assert ("operator", "ai-probe") in KNOWN_MENU_PERMISSION_DRIFT
    assert "ai-probe" not in ids, "ai-probe 菜单已对 operator 开放，请更新已知漂移清单与快照"
