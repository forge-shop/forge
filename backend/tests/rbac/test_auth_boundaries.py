"""认证边界与令牌生命周期（TM-08 / EXECUTION-PLAN-RBAC 阶段 4.1.3、4.1.5）。

覆盖：
- 未登录访问受保护接口一律 401（不是 403、不是 200）；
- token 无效 / 签名错误 / 过期 → 401，且过期 token 不得因缓存放行；
- 账号不存在、账号被禁用 → 401（禁用即时生效，不等 token 过期）；
- Cookie（portal-web BFF 场景）与 Bearer 两种承载方式等价，Bearer 优先。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from jose import jwt
from rbac_support import bearer, make_expired_token, make_token, session_for
from route_matrix import RouteSpec, full_path, module_prefixes

from forge.main.config import settings

PREFIXES = module_prefixes()
ClientFactory = Callable[[Any], TestClient]

# (label, route_matrix 模块键, 模块内路径)；模块键必须是 router.py 中的模块名，
# 传前缀字符串会拼出 /api/admin/v1//dashboard/ 这类假路径并拿到 404。
PROTECTED_ENDPOINTS = [
    ("dashboard", "dashboard", "/"),
    ("orders", "orders", "/"),
    ("settings", "settings", "/"),
    ("products", "products", ""),
    ("admin_roles", "admin_roles", "/"),
    ("me", "auth", "/me"),
]


def path_of(module: str, path: str) -> str:
    return full_path(RouteSpec(module=module, method="GET", path=path, permission=None, line=0), PREFIXES)


@pytest.mark.parametrize(
    ("label", "module", "path"),
    PROTECTED_ENDPOINTS,
    ids=[case[0] for case in PROTECTED_ENDPOINTS],
)
def test_unauthenticated_request_is_401(api_client: ClientFactory, label: str, module: str, path: str) -> None:
    """4.1.3 未登录访问：无 Authorization、无 Cookie 时必须 401。"""
    client = api_client(session_for(roles=("admin",)))
    response = client.get(path_of(module, path))
    assert response.status_code == 401, f"{label} 未登录返回 {response.status_code}，应为 401"


def test_malformed_token_is_401(api_client: ClientFactory) -> None:
    client = api_client(session_for(roles=("admin",)))
    response = client.get(path_of("dashboard", "/"), headers=bearer("not-a-jwt"))
    assert response.status_code == 401


def test_wrong_signature_token_is_401(api_client: ClientFactory) -> None:
    from datetime import UTC, datetime, timedelta

    forged = jwt.encode(
        {"sub": "admin@forge.test", "role": "super_admin", "exp": datetime.now(UTC) + timedelta(minutes=30)},
        "attacker-secret",
        algorithm="HS256",
    )
    client = api_client(session_for(roles=("admin",)))
    assert client.get(path_of("dashboard", "/"), headers=bearer(forged)).status_code == 401


def test_expired_token_is_401(api_client: ClientFactory) -> None:
    """4.1.5 Token 过期处理：过期即拒绝，且不因库里账号有效而放行。"""
    client = api_client(session_for(roles=("super_admin",)))
    response = client.get(path_of("dashboard", "/"), headers=bearer(make_expired_token("admin@forge.test")))
    assert response.status_code == 401
    assert response.json()["code"] != "FORBIDDEN"


def test_token_without_sub_is_401(api_client: ClientFactory) -> None:
    from datetime import UTC, datetime, timedelta

    token = jwt.encode(
        {"role": "super_admin", "exp": datetime.now(UTC) + timedelta(minutes=30)},
        settings.secret_key,
        algorithm="HS256",
    )
    client = api_client(session_for(roles=("super_admin",)))
    assert client.get(path_of("dashboard", "/"), headers=bearer(token)).status_code == 401


def test_unknown_account_is_401(api_client: ClientFactory) -> None:
    """token 合法但账号已被删除：按 401 处理，视为未认证。"""
    client = api_client(session_for(roles=("admin",), admin_exists=False))
    response = client.get(path_of("dashboard", "/"), headers=bearer(make_token("ghost@forge.test", role="admin")))
    assert response.status_code == 401


def test_disabled_account_is_401(api_client: ClientFactory) -> None:
    """账号被禁用后立即失效，不需要等待 token 过期。"""
    client = api_client(session_for(roles=("admin",), is_active=False))
    response = client.get(path_of("dashboard", "/"), headers=bearer(make_token("admin@forge.test", role="admin")))
    assert response.status_code == 401


def test_cookie_bearer_is_accepted(api_client: ClientFactory) -> None:
    """portal-web BFF 场景：Cookie forge_access 承载 token 时认证生效。"""
    client = api_client(session_for(roles=("support",)))
    client.cookies.set("forge_access", make_token("support@forge.test", role="support"))
    assert client.get(path_of("dashboard", "/")).status_code not in (401, 403)


def test_authorization_header_wins_over_cookie(api_client: ClientFactory) -> None:
    """Bearer 有效、Cookie 无效时仍应认证成功（Bearer 优先，避免互踩）。"""
    client = api_client(session_for(roles=("support",)))
    client.cookies.set("forge_access", "broken-cookie-token")
    response = client.get(path_of("dashboard", "/"), headers=bearer(make_token("support@forge.test", role="support")))
    assert response.status_code not in (401, 403)


def test_401_and_403_are_distinguished(api_client: ClientFactory) -> None:
    """401 表示未认证、403 表示已认证但越权，两者不得混用。"""
    anonymous = api_client(session_for(roles=("support",)))
    assert anonymous.get(path_of("settings", "/")).status_code == 401

    authenticated = api_client(session_for(roles=("support",)))
    authenticated.headers.update(bearer(make_token("support@forge.test", role="support")))
    assert authenticated.get(path_of("settings", "/")).status_code == 403
