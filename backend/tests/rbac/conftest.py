"""RBAC 端到端权限矩阵测试 — 夹具（TM-08）。

设计原则：
- 只替换 `get_db`，保留生产链路上的真实实现：`get_current_admin`（JWT 解析、
  账号存在性/启用态校验、以数据库角色为准）与 `require_permission`（数据库驱动的
  权限判定），避免把被测逻辑一起 mock 掉。
- 测试替身与工厂集中在 `rbac_support.py`，避免与仓库根级 conftest 模块撞名。
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from rbac_support import FakeSession, bearer, make_token, session_for

from forge.main.auth_cache import clear_all

# 提前导入 admin 聚合路由：application.py 用 try/except ImportError 静默跳过 admin
# 路由注册，若此处导入失败必须立即暴露，否则整批用例会退化成 404 而非预期状态码。
import forge.api.admin.v1.router as admin_router_module  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _diagnose_admin_routes() -> None:
    from forge.main.application import app

    admin_paths = [path for path in app.openapi()["paths"] if path.startswith("/api/admin")]
    print(
        f"[rbac] admin runtime paths={len(admin_paths)} "
        f"aggregated={len(admin_router_module.admin_router.routes)}"
    )


@pytest.fixture
def api_client() -> Iterator[Callable[[FakeSession], TestClient]]:
    """按用例返回绑定指定 FakeSession 的 TestClient（真实 app，仅覆盖 get_db）。"""
    from forge.main.application import app
    from forge.main.dependencies import get_db

    def _factory(session: FakeSession) -> TestClient:
        # TM-11：认证缓存（管理员身份 + 角色权限码）是进程内全局状态。这里每个 client
        # 代表一份新的数据库状态快照，等价于「刚刚发生过一次写操作」，所以创建时清空
        # 缓存：既避免上一个用例/快照的身份与权限码泄漏进本次请求，也让「角色变更立即
        # 生效」等用例仍然成立。生产链路由写端点的显式失效承担同一职责（见 auth_cache）。
        clear_all()

        async def _override_get_db() -> Any:
            yield session

        app.dependency_overrides[get_db] = _override_get_db
        return TestClient(app, raise_server_exceptions=False)

    yield _factory
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def authenticated_client(api_client: Callable[[FakeSession], TestClient]) -> Callable[..., tuple[TestClient, str]]:
    """返回带 Bearer 头的 client；token 内 role 与数据库角色可分别指定。"""

    def _factory(
        *,
        roles: tuple[str, ...] = ("operator",),
        token_role: str | None = None,
        is_active: bool = True,
    ) -> tuple[TestClient, str]:
        session = session_for(roles=roles, is_active=is_active)
        token = make_token(role=token_role or (roles[0] if roles else "support"))
        client = api_client(session)
        client.headers.update(bearer(token))
        return client, token

    return _factory
