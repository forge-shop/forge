"""TM-05 / TM-06 — C 端 Cookie 会话与 refresh 轮换测试。

覆盖点：
1. 登录/注册不再把 access_token 返回给 JS，改由 httpOnly Cookie 下发；
2. ``/auth/me`` 支持 Cookie 鉴权（Bearer 兼容通道保留）；
3. refresh 轮换：旧 jti 撤销、新 jti 生效；
4. 重放检测：已撤销 jti 再次使用 → 撤销该用户全部会话；
5. Cookie 鉴权的写请求做 Origin 同源校验；
6. 登出清除 Cookie。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from forge.api.errors import APIError, ErrorCode

USER_ID = str(uuid4())


class FakeSession:
    """最小 AsyncSession 替身：只实现 auth 链路用到的方法。"""

    def __init__(self) -> None:
        self.added: list[Any] = []
        self.execute_result: Any | None = None
        self.rowcount = 0

    def add(self, obj: object) -> None:
        self.added.append(obj)

    async def flush(self) -> None:
        return None

    async def refresh(self, obj: object) -> None:
        return None

    async def commit(self) -> None:
        return None

    async def rollback(self) -> None:
        return None

    async def close(self) -> None:
        return None

    async def execute(self, *_args, **_kwargs):
        result = MagicMock()
        result.scalar_one_or_none.return_value = self.execute_result
        result.rowcount = self.rowcount
        return result


def _make_user() -> MagicMock:
    user = MagicMock()
    user.id = USER_ID
    user.email = "shopper@test.com"
    user.name = "Shopper"
    user.role = "customer"
    user.password_hash = "$2b$12$fakehash"
    user.is_active = True
    return user


@pytest.fixture
def fake_db():
    return FakeSession()


@pytest.fixture
def client(test_client, fake_db):
    from forge.main.dependencies import get_db

    async def _override():
        yield fake_db

    test_client.app.dependency_overrides[get_db] = _override
    yield test_client
    test_client.app.dependency_overrides.pop(get_db, None)


def _set_cookie_headers(response) -> dict[str, str]:
    """把多个 Set-Cookie 头合并成 {name: 原始头} 便于断言。"""
    headers: dict[str, str] = {}
    for raw in response.headers.get_list("set-cookie"):
        name = raw.split("=", 1)[0].strip()
        headers[name] = raw
    return headers


class TestLoginCookieIssuance:
    def test_login_sets_httponly_cookies_and_hides_token(self, client) -> None:
        from forge.api.v1 import auth as c_auth
        from forge.infrastructure.persistence.repositories.user_repo import SQLAlchemyUserRepository

        with (
            patch.object(SQLAlchemyUserRepository, "get_by_email", new_callable=AsyncMock, return_value=_make_user()),
            patch.object(c_auth.pwd_context, "verify", return_value=True),
        ):
            resp = client.post(
                "/api/v1/auth/login",
                json={"email": "shopper@test.com", "password": "secret123"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert "access_token" not in body
        assert body["expires_in"] > 0
        assert body["user"]["email"] == "shopper@test.com"

        cookies = _set_cookie_headers(resp)
        assert "forge_access" in cookies
        assert "forge_refresh" in cookies
        assert "forge_session" in cookies
        assert "HttpOnly" in cookies["forge_access"]
        assert "HttpOnly" in cookies["forge_refresh"]
        # 会话标记必须对 JS 可读，否则前端无法判断登录态
        assert "HttpOnly" not in cookies["forge_session"]
        assert "Path=/api/v1/auth" in cookies["forge_refresh"]
        assert "SameSite=lax" in cookies["forge_access"].lower() or "samesite=lax" in cookies["forge_access"].lower()

    def test_logout_clears_cookies(self, client) -> None:
        resp = client.post("/api/v1/auth/logout")
        assert resp.status_code == 200
        cookies = _set_cookie_headers(resp)
        assert "forge_access" in cookies
        assert "Max-Age=0" in cookies["forge_access"] or "max-age=0" in cookies["forge_access"].lower()


class TestMeCookieAuth:
    def test_me_accepts_cookie(self, client) -> None:
        from forge.api.v1 import auth as c_auth
        from forge.infrastructure.persistence.repositories.user_repo import SQLAlchemyUserRepository

        token, _ = c_auth._create_token("shopper@test.com", "customer")
        client.cookies.set(c_auth.ACCESS_COOKIE, token)
        with patch.object(SQLAlchemyUserRepository, "get_by_email", new_callable=AsyncMock, return_value=_make_user()):
            resp = client.get("/api/v1/auth/me")

        assert resp.status_code == 200
        assert resp.json()["role"] == "customer"

    def test_me_without_any_token_401(self, client) -> None:
        resp = client.get("/api/v1/auth/me")
        assert resp.status_code == 401

    def test_cookie_write_request_rejects_cross_origin(self, client) -> None:
        from forge.api.v1 import auth as c_auth

        token, _ = c_auth._create_token("shopper@test.com", "customer")
        client.cookies.set(c_auth.ACCESS_COOKIE, token)

        # /auth/logout 直接读 Cookie 并做同源校验
        resp = client.post("/api/v1/auth/logout", headers={"origin": "https://evil.example.com"})
        assert resp.status_code == 403

    def test_refresh_token_cannot_be_used_as_access(self, client) -> None:
        from forge.api.v1 import auth as c_auth
        from forge.application.services.auth_session_service import create_refresh_token

        refresh_token, _ = create_refresh_token("shopper@test.com")
        client.cookies.set(c_auth.ACCESS_COOKIE, refresh_token)
        resp = client.get("/api/v1/auth/me")
        assert resp.status_code == 401


class TestRefreshRotation:
    def _record(self, user_id=USER_ID, revoked: bool = False):
        record = MagicMock()
        record.jti = "jti-old"
        record.user_id = user_id
        record.email = "shopper@test.com"
        record.role = "customer"
        record.expires_at = datetime.now(UTC).replace(tzinfo=None) + timedelta(days=1)
        record.revoked_at = datetime.now(UTC).replace(tzinfo=None) if revoked else None
        record.replaced_by = None
        return record

    async def test_rotate_revokes_old_and_issues_new(self) -> None:
        from forge.application.services import auth_session_service as svc

        db = FakeSession()
        db.execute_result = self._record()
        old_token, _payload = svc.create_refresh_token("shopper@test.com", jti="jti-old")

        tokens, email = await svc.rotate_session(db, refresh_token=old_token)

        assert email == "shopper@test.com"
        assert tokens.access_token
        assert tokens.refresh_token != old_token
        assert db.execute_result.revoked_at is not None
        assert db.execute_result.replaced_by
        # 新增一条新 jti 记录
        assert len(db.added) == 1
        assert db.added[0].jti == db.execute_result.replaced_by

    async def test_rotate_detects_replay_and_revokes_family(self) -> None:
        from forge.application.services import auth_session_service as svc

        db = FakeSession()
        db.execute_result = self._record(revoked=True)
        db.rowcount = 3
        old_token, _payload = svc.create_refresh_token("shopper@test.com", jti="jti-old")

        with pytest.raises(APIError) as exc:
            await svc.rotate_session(db, refresh_token=old_token)
        assert exc.value.code is ErrorCode.UNAUTHORIZED
        # 重放触发家族撤销，不应签发新令牌
        assert db.added == []

    async def test_rotate_rejects_expired_record(self) -> None:
        from forge.application.services import auth_session_service as svc

        db = FakeSession()
        record = self._record()
        record.expires_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=1)
        db.execute_result = record
        token, _payload = svc.create_refresh_token("shopper@test.com", jti="jti-old")

        with pytest.raises(APIError) as exc:
            await svc.rotate_session(db, refresh_token=token)
        assert exc.value.code is ErrorCode.TOKEN_EXPIRED
        assert record.revoked_at is not None

    async def test_rotate_rejects_unknown_jti(self) -> None:
        from forge.application.services import auth_session_service as svc

        db = FakeSession()
        db.execute_result = None
        token, _payload = svc.create_refresh_token("shopper@test.com", jti="jti-unknown")

        with pytest.raises(APIError) as exc:
            await svc.rotate_session(db, refresh_token=token)
        assert exc.value.code is ErrorCode.UNAUTHORIZED


class TestTokenTypeIsolation:
    def test_access_token_rejected_as_refresh(self) -> None:
        from forge.application.services import auth_session_service as svc

        token, _payload = svc.create_access_token("shopper@test.com", "customer")
        with pytest.raises(APIError):
            svc.decode_token(token, svc.TOKEN_TYPE_REFRESH)

    def test_refresh_token_rejected_as_access(self) -> None:
        from forge.application.services import auth_session_service as svc

        token, _payload = svc.create_refresh_token("shopper@test.com")
        with pytest.raises(APIError):
            svc.decode_token(token, svc.TOKEN_TYPE_ACCESS)
