"""认证缓存单测（TODO-MASTER TM-11）。

覆盖范围：
- TTL 开关（``AUTH_CACHE_TTL_SECONDS=0`` 关闭）与过期淘汰
- 管理员身份缓存：读写、邮箱大小写归一、返回副本、按键失效
- 角色权限缓存：键归一化、命中、整类清空
- 接线正确性：``get_current_admin`` / ``role_permission_codes`` 命中缓存后不再查库，
  停用账号仍返回 401 并清掉残留身份缓存
"""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from jose import jwt

from forge.main import auth_cache
from forge.main.auth_cache import (
    cache_stats,
    clear_all,
    forget_admin_identity,
    forget_all_role_permissions,
    get_admin_identity,
    get_role_permissions,
    remember_admin_identity,
    remember_role_permissions,
    role_permission_key,
)
from forge.main.config import settings
from forge.main.dependencies import get_current_admin
from forge.main.rbac import role_permission_codes

ADMIN_EMAIL = "ops@forge.test"


@pytest.fixture(autouse=True)
def _clean_state(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """每个用例前后清空缓存，并把 TTL 复位为 300 秒。"""
    clear_all()
    monkeypatch.setattr(settings, "auth_cache_ttl_seconds", 300, raising=False)
    yield
    clear_all()


class _Clock:
    """可手动推进的单调时钟，用来替换 ``auth_cache._now``。"""

    def __init__(self) -> None:
        self.value = 1000.0

    def __call__(self) -> float:
        return self.value


class _FakeResult:
    def __init__(self, value: Any) -> None:
        self._value = value

    def scalar_one_or_none(self) -> Any:
        return self._value

    def scalars(self) -> _FakeResult:
        return self

    def all(self) -> Any:
        return self._value


class _CountingSession:
    """记录 ``execute`` 次数的假会话：缓存命中时次数不应增加。"""

    def __init__(self, value: Any) -> None:
        self._value = value
        self.execute_calls = 0

    async def execute(self, *args: Any, **kwargs: Any) -> _FakeResult:
        self.execute_calls += 1
        return _FakeResult(self._value)


def _make_admin(**overrides: Any) -> Any:
    base: dict[str, Any] = {
        "id": "11111111-1111-1111-1111-111111111111",
        "email": ADMIN_EMAIL,
        "is_active": True,
        "role": "operator",
        "roles": [SimpleNamespace(name="operator")],
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def _credentials(email: str = ADMIN_EMAIL) -> HTTPAuthorizationCredentials:
    token = jwt.encode({"sub": email}, settings.secret_key, algorithm="HS256")
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def _fake_request() -> Any:
    return SimpleNamespace(cookies={})


def test_ttl_zero_disables_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    """TTL 配 0 时读写都成空操作，便于排障时对照关闭缓存的表现。"""
    monkeypatch.setattr(settings, "auth_cache_ttl_seconds", 0, raising=False)
    remember_admin_identity(ADMIN_EMAIL, {"sub": ADMIN_EMAIL})
    remember_role_permissions(["operator"], {"products:view"})

    assert get_admin_identity(ADMIN_EMAIL) is None
    assert get_role_permissions(["operator"]) is None
    assert cache_stats() == {"admin": 0, "roles": 0}


def test_admin_identity_expires_after_ttl(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = _Clock()
    monkeypatch.setattr(auth_cache, "_now", clock)
    remember_admin_identity(ADMIN_EMAIL, {"sub": ADMIN_EMAIL, "roles": ["operator"]})

    assert get_admin_identity(ADMIN_EMAIL) is not None
    clock.value += 299
    assert get_admin_identity(ADMIN_EMAIL) is not None
    clock.value += 2
    assert get_admin_identity(ADMIN_EMAIL) is None
    assert cache_stats()["admin"] == 0


def test_admin_identity_is_case_insensitive_and_copied() -> None:
    """邮箱大小写归一；返回值是副本，调用方改动不会污染缓存。"""
    remember_admin_identity("Ops@Forge.Test", {"sub": ADMIN_EMAIL, "roles": ["operator"]})

    cached = get_admin_identity(ADMIN_EMAIL)
    assert cached == {"sub": ADMIN_EMAIL, "roles": ["operator"]}

    assert cached is not None
    cached["roles"].append("super_admin")
    assert get_admin_identity(ADMIN_EMAIL) == {"sub": ADMIN_EMAIL, "roles": ["operator"]}


def test_forget_admin_identity_drops_entry() -> None:
    remember_admin_identity(ADMIN_EMAIL, {"sub": ADMIN_EMAIL})
    forget_admin_identity(ADMIN_EMAIL.upper())
    assert get_admin_identity(ADMIN_EMAIL) is None

    forget_admin_identity(None)  # 未传邮箱不应抛错
    assert cache_stats()["admin"] == 0


def test_role_permission_key_normalizes() -> None:
    assert role_permission_key(["operator", "support"]) == role_permission_key(
        ["support", "operator", "support"]
    )
    assert role_permission_key(["operator", " "]) == role_permission_key(["operator"])


def test_role_permissions_cache_and_clear() -> None:
    remember_role_permissions(["operator"], {"products:view", "orders:view"})

    assert get_role_permissions(["operator"]) == {"products:view", "orders:view"}
    returned = get_role_permissions(["operator"])
    assert returned is not None
    returned.add("products:delete")  # 副本，不影响缓存
    assert get_role_permissions(["operator"]) == {"products:view", "orders:view"}

    forget_all_role_permissions()
    assert get_role_permissions(["operator"]) is None
    assert cache_stats()["roles"] == 0


async def test_get_current_admin_hits_cache() -> None:
    db = _CountingSession(_make_admin())

    first = await get_current_admin(_fake_request(), _credentials(), db)  # type: ignore[arg-type]
    assert first == {
        "sub": ADMIN_EMAIL,
        "user_id": "11111111-1111-1111-1111-111111111111",
        "role": "operator",
        "roles": ["operator"],
    }
    assert db.execute_calls == 1

    second = await get_current_admin(_fake_request(), _credentials(), db)  # type: ignore[arg-type]
    assert second == first
    assert db.execute_calls == 1  # 第二次命中缓存，没有再查库
    assert cache_stats()["admin"] == 1


async def test_get_current_admin_rejects_inactive_admin() -> None:
    """账号停用后查库返回 401，且不会留下可用缓存。"""
    db = _CountingSession(_make_admin(is_active=False))

    with pytest.raises(HTTPException) as exc:
        await get_current_admin(_fake_request(), _credentials(), db)  # type: ignore[arg-type]
    assert exc.value.status_code == 401
    assert cache_stats()["admin"] == 0

    await_again = _CountingSession(_make_admin(is_active=False))
    with pytest.raises(HTTPException):
        await get_current_admin(_fake_request(), _credentials(), await_again)  # type: ignore[arg-type]
    assert await_again.execute_calls == 1  # 否定结果不入缓存，仍需查库


async def test_role_permission_codes_hits_cache() -> None:
    db = _CountingSession([SimpleNamespace(permissions=[SimpleNamespace(code="products:view")])])

    first = await role_permission_codes(db, ["operator"])  # type: ignore[arg-type]
    assert first == {"products:view"}
    assert db.execute_calls == 1

    second = await role_permission_codes(db, ["operator"])  # type: ignore[arg-type]
    assert second == {"products:view"}
    assert db.execute_calls == 1  # 命中缓存


async def test_role_permission_codes_short_circuits() -> None:
    """super_admin 通配与空角色集合都不查库。"""
    db = _CountingSession([])

    assert await role_permission_codes(db, ["super_admin"]) == {"*"}  # type: ignore[arg-type]
    assert await role_permission_codes(db, []) == set()  # type: ignore[arg-type]
    assert db.execute_calls == 0
