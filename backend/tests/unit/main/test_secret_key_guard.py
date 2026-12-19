"""SECRET_KEY 启动守卫单测（TODO-MASTER TM-01）。

覆盖三档：生产环境弱密钥必须启动失败、生产环境强密钥放行、
非生产环境只告警不阻断。
"""

from __future__ import annotations

import pytest

from forge.main.config import (
    DEFAULT_INSECURE_SECRET_KEY,
    MIN_SECRET_KEY_LENGTH,
    Settings,
)

# 32 字符随机样例，仅用于单测
STRONG_KEY = "f3c1a9b7d5e2486f8a0c9e1d4b7a2f56"


def _make_settings(**overrides: object) -> Settings:
    """构造 Settings，显式入参优先于 .env / 环境变量。"""
    base: dict[str, object] = {"app_env": "production", "secret_key": STRONG_KEY}
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def test_strong_key_passes_in_production() -> None:
    settings = _make_settings()

    assert settings.is_production is True
    assert settings.verify_secret_key() == []


def test_default_key_fails_in_production() -> None:
    settings = _make_settings(secret_key=DEFAULT_INSECURE_SECRET_KEY)

    with pytest.raises(RuntimeError) as exc_info:
        settings.verify_secret_key()

    message = str(exc_info.value)
    assert "SECRET_KEY 仍为仓库内置默认值" in message
    assert "openssl rand -hex 32" in message


def test_empty_key_fails_in_production() -> None:
    settings = _make_settings(secret_key="")

    with pytest.raises(RuntimeError) as exc_info:
        settings.verify_secret_key()

    assert "SECRET_KEY 为空" in str(exc_info.value)


def test_short_key_fails_in_production() -> None:
    short_key = "a" * (MIN_SECRET_KEY_LENGTH - 1)
    settings = _make_settings(secret_key=short_key)

    with pytest.raises(RuntimeError) as exc_info:
        settings.verify_secret_key()

    assert f"SECRET_KEY 长度 {MIN_SECRET_KEY_LENGTH - 1}" in str(exc_info.value)


def test_weak_key_only_warns_outside_production() -> None:
    settings = _make_settings(app_env="development", secret_key=DEFAULT_INSECURE_SECRET_KEY)

    problems = settings.verify_secret_key()

    assert settings.is_production is False
    assert problems == ["SECRET_KEY 仍为仓库内置默认值"]


def test_empty_key_reports_both_problems_outside_production() -> None:
    settings = _make_settings(app_env="staging", secret_key="")

    problems = settings.verify_secret_key()

    assert problems == ["SECRET_KEY 为空", f"SECRET_KEY 长度 0 < {MIN_SECRET_KEY_LENGTH}"]


@pytest.mark.parametrize("app_env", ["production", "PRODUCTION", "prod", "live", " Live "])
def test_production_aliases(app_env: str) -> None:
    assert _make_settings(app_env=app_env).is_production is True


@pytest.mark.parametrize("app_env", ["development", "staging", "test", ""])
def test_non_production_environments(app_env: str) -> None:
    assert _make_settings(app_env=app_env).is_production is False


def test_default_app_env_is_development() -> None:
    """未注入 APP_ENV 时默认 development，本地/CI 不被守卫阻断。"""
    settings = Settings(secret_key=DEFAULT_INSECURE_SECRET_KEY)  # type: ignore[call-arg]

    assert settings.app_env == "development"
    assert settings.is_production is False
    assert settings.verify_secret_key() == ["SECRET_KEY 仍为仓库内置默认值"]
