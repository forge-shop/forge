"""RBAC 测试替身与工厂（TM-08）。

与 `conftest.py` 分开命名，避免 `import conftest` 与仓库根级 conftest 撞名。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

from jose import jwt

from forge.infrastructure.persistence.models import ORMAdminUser, ORMRole
from forge.main.config import settings
from forge.main.rbac import seed_role_permissions

ADMIN_ID = "0b8f2f6c-1d3e-4a5b-9c7d-2e4f6a8b0c1d"


class FakeScalars:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return self._rows

    def first(self) -> Any | None:
        return self._rows[0] if self._rows else None

    def unique(self) -> FakeScalars:
        return self


class FakeResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def scalar_one_or_none(self) -> Any | None:
        return self._rows[0] if self._rows else None

    def scalar(self) -> Any | None:
        return self._rows[0] if self._rows else None

    def scalars(self) -> FakeScalars:
        return FakeScalars(self._rows)

    def unique(self) -> FakeResult:
        return self


class FakeSession:
    """最小 AsyncSession 替身：按 SQL 语句实体分派管理员行/角色行。"""

    def __init__(self, *, admin: Any | None = None, roles: list[Any] | None = None) -> None:
        self.admin = admin
        self.roles = roles or []
        self.statements: list[str] = []

    @staticmethod
    def _entity(statement: Any) -> Any:
        descriptions = getattr(statement, "column_descriptions", None) or []
        if not descriptions:
            return None
        return descriptions[0].get("entity")

    @staticmethod
    def _bound_email(statement: Any) -> str:
        """取出 where 中被查询的 email，用于模拟真实 DB 的等值过滤语义。

        `get_current_admin` 用 `payload["sub"]` 作为 email 查询：token 缺 sub 时必须查不到行
        并落到 401。替身不校验具体邮箱取值（用例用不同邮箱只为可读性），但空 sub 必须落空，
        否则"缺 sub"会被伪造成已认证。
        """
        try:
            params = statement.compile(compile_kwargs={"render_postcompile": True}).params
        except Exception:  # pragma: no cover - 编译失败时退化为不过滤
            return ""
        for key, value in params.items():
            if "email" in str(key):
                return value if isinstance(value, str) else ""
        return ""

    async def execute(self, statement: Any, *args: Any, **kwargs: Any) -> FakeResult:
        entity = self._entity(statement)
        self.statements.append(getattr(entity, "__name__", str(entity)))
        if entity is ORMAdminUser:
            if self.admin is None:
                return FakeResult([])
            bound_email = self._bound_email(statement)
            if not bound_email.strip():
                return FakeResult([])
            return FakeResult([self.admin])
        if entity is ORMRole:
            return FakeResult(list(self.roles))
        return FakeResult([])

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...

    async def close(self) -> None: ...

    async def flush(self) -> None: ...


def make_permission_row(code: str) -> SimpleNamespace:
    return SimpleNamespace(code=code)


def make_role_row(name: str, codes: list[str] | None = None) -> SimpleNamespace:
    """构造 roles 行；默认权限码取自静态种子矩阵（与生产种子同源）。"""
    if codes is None:
        codes = seed_role_permissions(name)
    return SimpleNamespace(name=name, permissions=[make_permission_row(code) for code in codes])


def make_admin(
    *,
    email: str = "operator@forge.test",
    roles: tuple[str, ...] = ("operator",),
    is_active: bool = True,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=ADMIN_ID,
        email=email,
        display_name="RBAC Matrix Admin",
        password_hash="$2b$12$fakehashfakehashfakehashfa",
        role=roles[0] if roles else "support",
        roles=[make_role_row(name) for name in roles],
        is_active=is_active,
        last_login_at=None,
    )


def session_for(
    *,
    roles: tuple[str, ...] = ("operator",),
    is_active: bool = True,
    admin_exists: bool = True,
    role_rows: list[Any] | None = None,
) -> FakeSession:
    admin = make_admin(roles=roles, is_active=is_active) if admin_exists else None
    rows = role_rows if role_rows is not None else [make_role_row(name) for name in roles]
    return FakeSession(admin=admin, roles=rows)


def make_token(
    email: str = "operator@forge.test",
    *,
    role: str = "operator",
    expires_in_minutes: int = 30,
) -> str:
    payload = {
        "sub": email,
        "role": role,
        "exp": datetime.now(UTC) + timedelta(minutes=expires_in_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def make_expired_token(email: str = "operator@forge.test", *, role: str = "super_admin") -> str:
    payload = {
        "sub": email,
        "role": role,
        "exp": datetime.now(UTC) - timedelta(minutes=5),
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
