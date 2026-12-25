"""权限判定矩阵与越权拦截（TM-08 / EXECUTION-PLAN-RBAC 阶段 4.1.4）。

两层覆盖：
- 函数级：对全部在用权限码 × 全部角色执行真实 require_permission 依赖，
  期望值由静态种子矩阵推导，保证「角色 × 接口」矩阵无一格遗漏。
- HTTP 级：以真实路由 + 真实依赖链验证越权返回 403、授权放行，
  同时验证 token 内的 role 声明不参与判定、角色变更立即生效（4.2.3）。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from rbac_support import FakeSession, bearer, make_admin, make_role_row, make_token, session_for
from route_matrix import RouteSpec, full_path, module_prefixes, permission_codes, scan_routes

from forge.main.rbac import ROLE_PERMISSIONS, require_permission, seed_role_permissions

PREFIXES = module_prefixes()
ROUTE_CODES = sorted(permission_codes(scan_routes()))
ROLES_UNDER_TEST = ["admin", "operator", "support", "super_admin"]
SEED = {role: set(seed_role_permissions(role)) for role in ROLE_PERMISSIONS}
SUPER_ADMIN_ONLY = {
    "content:manage",
    "exchange_rate:view",
    "exchange_rate:manage",
    "orders:manage",
    "resources:manage",
}

ClientFactory = Callable[[FakeSession], TestClient]
AuthFactory = Callable[..., tuple[TestClient, str]]


def admin_claims(role: str) -> dict[str, Any]:
    return {
        "sub": f"{role}@forge.test",
        "user_id": "0b8f2f6c-1d3e-4a5b-9c7d-2e4f6a8b0c1d",
        "role": role,
        "roles": [role],
    }


def endpoint(module: str, path: str) -> str:
    return full_path(RouteSpec(module=module, method="GET", path=path, permission=None, line=0), PREFIXES)


# ---------------------------------------------------------------------------
# 函数级：完整权限矩阵
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ROLES_UNDER_TEST)
@pytest.mark.parametrize("code", ROUTE_CODES)
async def test_permission_matrix_cell(role: str, code: str) -> None:
    """每个（角色, 权限码）组合都必须与静态种子矩阵一致。"""
    resource, action = code.split(":", 1)
    checker = require_permission(resource, action)
    session = FakeSession(admin=make_admin(roles=(role,)), roles=[make_role_row(role)])
    claims = admin_claims(role)

    if role == "super_admin" or code in SEED[role]:
        granted = await checker(admin=claims, db=session)
        assert granted is claims
        return

    with pytest.raises(HTTPException) as excinfo:
        await checker(admin=claims, db=session)
    assert excinfo.value.status_code == 403
    assert excinfo.value.detail == "FORBIDDEN"


def test_matrix_covers_every_route_permission() -> None:
    """矩阵必须覆盖全部在用权限码，防止新增权限码漏入矩阵。"""
    assert len(ROUTE_CODES) >= 38, f"在用权限码数量异常下降（{len(ROUTE_CODES)}）"
    known = set().union(*SEED.values()) | SUPER_ADMIN_ONLY
    assert set(ROUTE_CODES) <= known


async def test_multi_role_permissions_are_unioned() -> None:
    """多角色并集生效：support 单角色不可配置系统，叠加 admin 后放行。"""
    checker = require_permission("settings", "manage")
    claims = {"sub": "multi@forge.test", "role": "support", "roles": ["support", "admin"]}
    session = FakeSession(
        admin=make_admin(roles=("support", "admin")),
        roles=[make_role_row("support"), make_role_row("admin")],
    )
    assert await checker(admin=claims, db=session) is claims


async def test_empty_roles_denied() -> None:
    """角色为空（历史账号未分配角色）时一律拒绝。"""
    checker = require_permission("dashboard", "view")
    session = FakeSession(admin=make_admin(roles=()), roles=[])
    with pytest.raises(HTTPException) as excinfo:
        await checker(admin={"sub": "no-role@forge.test", "role": None, "roles": []}, db=session)
    assert excinfo.value.status_code == 403


async def test_unknown_role_denied() -> None:
    """数据库中不存在的角色名不产生任何权限。"""
    checker = require_permission("dashboard", "view")
    session = FakeSession(admin=make_admin(roles=("ghost",)), roles=[make_role_row("ghost", codes=[])])
    with pytest.raises(HTTPException) as excinfo:
        await checker(admin=admin_claims("ghost"), db=session)
    assert excinfo.value.status_code == 403


# ---------------------------------------------------------------------------
# HTTP 级：越权拦截（4.1.4）与授权放行
# ---------------------------------------------------------------------------

DENIED_CASES = [
    ("operator -> settings:manage", "operator", "settings", "/"),
    ("operator -> admin_roles:manage", "operator", "admin_roles", "/"),
    ("support -> admin_users:manage", "support", "admin_users", "/"),
    ("support -> products:view", "support", "products", ""),
    ("support -> pricing:view", "support", "pricing", "/rules"),
    ("support -> mcp_keys:manage", "support", "mcp_keys", "/keys"),
]

ALLOWED_CASES = [
    ("support -> dashboard:view", "support", "dashboard", "/"),
    ("support -> orders:view", "support", "orders", "/"),
    ("support -> chat_requests:view", "support", "chat_requests", "/"),
    ("operator -> products:view", "operator", "products", ""),
    ("admin -> settings:manage", "admin", "settings", "/"),
    ("super_admin -> admin_roles:manage", "super_admin", "admin_roles", "/"),
]


@pytest.mark.parametrize(("scenario", "role", "module", "path"), DENIED_CASES, ids=[case[0] for case in DENIED_CASES])
def test_unauthorized_role_gets_403(
    authenticated_client: AuthFactory, scenario: str, role: str, module: str, path: str
) -> None:
    """非授权角色访问受保护接口必须返回 403（而非 401/500）。"""
    client, _ = authenticated_client(roles=(role,))
    response = client.get(endpoint(module, path))
    assert response.status_code == 403, f"{scenario} 未被拦截，返回 {response.status_code}"
    assert response.json()["code"] == "FORBIDDEN"


@pytest.mark.parametrize(("scenario", "role", "module", "path"), ALLOWED_CASES, ids=[case[0] for case in ALLOWED_CASES])
def test_authorized_role_passes_gate(
    authenticated_client: AuthFactory, scenario: str, role: str, module: str, path: str
) -> None:
    """授权角色必须穿过权限门（放行后进入业务层，不得返回 401/403）。"""
    client, _ = authenticated_client(roles=(role,))
    response = client.get(endpoint(module, path))
    assert response.status_code not in (401, 403), f"{scenario} 被误拦，返回 {response.status_code}"


def test_token_role_claim_is_not_trusted(authenticated_client: AuthFactory) -> None:
    """token 内 role=super_admin 但数据库角色是 support 时，按数据库判定并拒绝。"""
    client, _ = authenticated_client(roles=("support",), token_role="super_admin")
    assert client.get(endpoint("products", "")).status_code == 403


def test_role_change_takes_effect_immediately(api_client: ClientFactory) -> None:
    """同一 token 在角色升级后立即获得新权限（4.2.3 权限刷新）。"""
    token = make_token("switch@forge.test", role="operator")

    denied_client = api_client(session_for(roles=("operator",)))
    denied_client.headers.update(bearer(token))
    assert denied_client.get(endpoint("settings", "/")).status_code == 403

    granted_client = api_client(session_for(roles=("admin",)))
    granted_client.headers.update(bearer(token))
    assert granted_client.get(endpoint("settings", "/")).status_code not in (401, 403)


def test_role_downgrade_takes_effect_immediately(api_client: ClientFactory) -> None:
    """角色被降级后，原 token 立即失去权限（无需等 token 过期）。"""
    token = make_token("downgrade@forge.test", role="admin")

    granted_client = api_client(session_for(roles=("admin",)))
    granted_client.headers.update(bearer(token))
    assert granted_client.get(endpoint("admin_users", "/")).status_code not in (401, 403)

    downgraded_client = api_client(session_for(roles=("support",)))
    downgraded_client.headers.update(bearer(token))
    assert downgraded_client.get(endpoint("admin_users", "/")).status_code == 403
