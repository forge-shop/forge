"""登录限流与失败锁定单元测试（进程内实现）。"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from forge.api.errors import APIError, ErrorCode
from forge.api.rate_limit import FailureLockout, SlidingWindowLimiter

USER_ID = "7f3a1c2e-9b4d-4a6f-8c1d-2e5b7a9c0d31"


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


# ---------------------------------------------------------------------------
# SlidingWindowLimiter
# ---------------------------------------------------------------------------


class TestSlidingWindowLimiter:
    def test_allows_up_to_limit_then_rate_limits(self) -> None:
        limiter = SlidingWindowLimiter(limit=3, window_seconds=60, clock=FakeClock())
        for _ in range(3):
            limiter.check("k")
        with pytest.raises(APIError) as exc:
            limiter.check("k")
        assert exc.value.code is ErrorCode.RATE_LIMITED

    def test_window_slides_and_resets(self) -> None:
        clock = FakeClock()
        limiter = SlidingWindowLimiter(limit=2, window_seconds=60, clock=clock)
        limiter.check("k")
        limiter.check("k")
        clock.advance(61)
        limiter.check("k")  # 窗口过期后恢复

    def test_keys_are_isolated(self) -> None:
        limiter = SlidingWindowLimiter(limit=1, window_seconds=60, clock=FakeClock())
        limiter.check("a")
        limiter.check("b")

    def test_clear_releases_all_keys(self) -> None:
        limiter = SlidingWindowLimiter(limit=1, window_seconds=60, clock=FakeClock())
        limiter.check("a")
        limiter.clear()
        limiter.check("a")

    def test_rejects_invalid_config(self) -> None:
        with pytest.raises(ValueError):
            SlidingWindowLimiter(limit=0, window_seconds=60)


# ---------------------------------------------------------------------------
# FailureLockout
# ---------------------------------------------------------------------------


class TestFailureLockout:
    def test_locks_after_threshold(self) -> None:
        clock = FakeClock()
        lockout = FailureLockout(threshold=3, lockout_seconds=1800, clock=clock)
        lockout.ensure_allowed("acct")
        for _ in range(3):
            lockout.fail("acct")
        with pytest.raises(APIError) as exc:
            lockout.ensure_allowed("acct")
        assert exc.value.code is ErrorCode.RATE_LIMITED
        assert lockout.is_locked("acct")

    def test_unlocks_after_lockout_window(self) -> None:
        clock = FakeClock()
        lockout = FailureLockout(threshold=1, lockout_seconds=60, clock=clock)
        lockout.fail("acct")
        assert lockout.is_locked("acct")
        clock.advance(61)
        assert not lockout.is_locked("acct")
        lockout.ensure_allowed("acct")

    def test_success_clears_failures(self) -> None:
        clock = FakeClock()
        lockout = FailureLockout(threshold=2, lockout_seconds=60, clock=clock)
        lockout.fail("acct")
        lockout.fail("acct")
        assert lockout.is_locked("acct")
        lockout.succeed("acct")
        assert not lockout.is_locked("acct")
        lockout.ensure_allowed("acct")


# ---------------------------------------------------------------------------
# HTTP 层行为
# ---------------------------------------------------------------------------


def _make_user() -> MagicMock:
    user = MagicMock()
    user.id = USER_ID
    user.email = "shopper@test.com"
    user.name = "Shopper"
    user.role = "customer"
    user.password_hash = "$2b$12$fakehash"
    user.is_active = True
    return user


class TestLoginRateLimitHttp:
    def test_c_end_login_rate_limited_per_ip(self, test_client) -> None:
        from forge.api.v1 import auth as c_auth
        from forge.infrastructure.persistence.repositories.user_repo import (
            SQLAlchemyUserRepository,
        )

        with (
            patch.object(
                SQLAlchemyUserRepository,
                "get_by_email",
                new_callable=AsyncMock,
                return_value=_make_user(),
            ),
            patch.object(c_auth.pwd_context, "verify", return_value=False),
        ):
            statuses = [
                test_client.post(
                    "/api/v1/auth/login",
                    json={"email": "shopper@test.com", "password": "wrong"},
                ).status_code
                for _ in range(6)
            ]

        assert statuses[:5] == [401] * 5
        assert statuses[5] == 429

    def test_admin_login_rate_limited_per_ip(self, test_client) -> None:
        from forge.api.admin.v1 import auth as admin_auth
        from forge.infrastructure.persistence.repositories.user_repo import (
            SQLAlchemyAdminUserRepository,
        )

        admin = _make_user()
        admin.display_name = "Admin"
        with (
            patch.object(
                SQLAlchemyAdminUserRepository,
                "get_by_email",
                new_callable=AsyncMock,
                return_value=admin,
            ),
            patch.object(admin_auth.pwd_context, "verify", return_value=False),
        ):
            statuses = [
                test_client.post(
                    "/api/admin/v1/auth/login",
                    json={"email": "admin@test.com", "password": "wrong"},
                ).status_code
                for _ in range(6)
            ]

        assert statuses[5] == 429

    def test_me_returns_role(self, test_client) -> None:
        from forge.api.v1 import auth as c_auth
        from forge.infrastructure.persistence.repositories.user_repo import (
            SQLAlchemyUserRepository,
        )

        token, _ = c_auth._create_token("shopper@test.com", "customer")
        with patch.object(
            SQLAlchemyUserRepository,
            "get_by_email",
            new_callable=AsyncMock,
            return_value=_make_user(),
        ):
            resp = test_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

        assert resp.status_code == 200
        assert resp.json()["role"] == "customer"
