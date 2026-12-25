"""C 端会话令牌服务（TM-05 / TM-06）。

职责与边界
----------
1. **令牌签发**：access token（短效，默认 30 分钟）与 refresh token（长效，默认 7 天）
   均复用 ``SECRET_KEY`` + HS256，通过 ``typ`` 声明区分用途，access token 不允许当
   refresh 使用，反之亦然（防止「拿长效令牌当访问令牌用」绕过过期控制）。
2. **轮换与重放检测**：refresh token 带唯一 ``jti``，落库 ``auth_refresh_tokens``。
   每次刷新都把旧 jti 标记为已撤销并记录 ``replaced_by``；若同一个已撤销的 jti 再次
   被使用，判定为令牌泄露重放，**撤销该用户全部未撤销的 refresh token**（会话族失效）。
3. **Cookie 载体**：登录 / 刷新 / 登出由 API 层负责 ``Set-Cookie``，本模块只产出
   令牌串与过期秒数，不直接操作 HTTP 响应，便于单测。

设计取舍
--------
- 不使用 Redis 存黑名单：项目已依赖 PostgreSQL 且 refresh 轮换是低频写，
  落地表内可直接审计「谁在什么时候刷新过」，并支持并发撤销。
- access token 仍为无状态 JWT（不做即时吊销）：失效窗口上限等于 access 有效期
  （默认 30 分钟），与既有实现一致；登出的即时失效针对 refresh 链路生效。
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from jose import JWTError, jwt
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from forge.api.errors import APIError, ErrorCode
from forge.infrastructure.persistence.models import ORMAuthRefreshToken
from forge.main.config import Settings, get_settings

#: access token 用途标记
TOKEN_TYPE_ACCESS = "access"
#: refresh token 用途标记
TOKEN_TYPE_REFRESH = "refresh"


@dataclass(frozen=True)
class IssuedTokens:
    """一次签发的令牌对与对应的 Cookie 存活秒数。"""

    access_token: str
    refresh_token: str
    access_max_age: int
    refresh_max_age: int


def _settings() -> Settings:
    return get_settings()


def create_access_token(email: str, role: str) -> tuple[str, dict[str, Any]]:
    """签发 access token，返回 (token, payload)。"""
    now = datetime.now(UTC)
    expire = now + timedelta(minutes=_settings().access_token_expire_minutes)
    payload: dict[str, Any] = {
        "sub": email,
        "role": role,
        "typ": TOKEN_TYPE_ACCESS,
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(payload, _settings().secret_key, algorithm="HS256"), payload


def create_refresh_token(email: str, jti: str | None = None) -> tuple[str, dict[str, Any]]:
    """签发 refresh token，返回 (token, payload)；``jti`` 供调用方落库关联。"""
    now = datetime.now(UTC)
    expire = now + timedelta(days=_settings().refresh_token_expire_days)
    payload: dict[str, Any] = {
        "sub": email,
        "typ": TOKEN_TYPE_REFRESH,
        "jti": jti or uuid.uuid4().hex,
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(payload, _settings().secret_key, algorithm="HS256"), payload


def decode_token(token: str, expected_type: str) -> dict[str, Any]:
    """解码并校验令牌用途；无效 / 过期 / 用途不符统一抛 TOKEN_EXPIRED。

    用途不符按无效令牌处理（不泄露「这是另一种令牌」这一信息）。
    """
    try:
        payload = jwt.decode(token, _settings().secret_key, algorithms=["HS256"])
    except JWTError:
        raise APIError(code=ErrorCode.TOKEN_EXPIRED) from None

    # 兼容 TM-05 之前签发的旧令牌：它们没有 typ 声明，全部按 access 处理，
    # 使已登录用户在滚动发布期间不被强制登出。
    declared = payload.get("typ") or TOKEN_TYPE_ACCESS
    if declared != expected_type:
        raise APIError(code=ErrorCode.TOKEN_EXPIRED)
    return payload


async def issue_session(
    db: AsyncSession,
    *,
    user_id: str,
    email: str,
    role: str,
    user_agent: str | None = None,
    ip: str | None = None,
) -> IssuedTokens:
    """登录 / 注册成功后签发令牌对，并把 refresh 的 jti 落库。"""
    access_token, _ = create_access_token(email, role)
    refresh_token, payload = create_refresh_token(email)
    expires_at = datetime.fromtimestamp(float(payload["exp"]), UTC).replace(tzinfo=None)

    db.add(
        ORMAuthRefreshToken(
            jti=str(payload["jti"]),
            user_id=uuid.UUID(str(user_id)),
            email=email,
            expires_at=expires_at,
            user_agent=(user_agent or "")[:300] or None,
            ip=(ip or "")[:64] or None,
        )
    )
    await db.flush()
    return IssuedTokens(
        access_token=access_token,
        refresh_token=refresh_token,
        access_max_age=_settings().access_token_expire_minutes * 60,
        refresh_max_age=_settings().refresh_token_expire_days * 24 * 3600,
    )


async def revoke_all_for_user(db: AsyncSession, user_id: str) -> int:
    """撤销某用户全部未撤销的 refresh token，返回受影响行数。"""
    result = await db.execute(
        update(ORMAuthRefreshToken)
        .where(
            ORMAuthRefreshToken.user_id == uuid.UUID(str(user_id)),
            ORMAuthRefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC).replace(tzinfo=None))
    )
    return int(cast("Any", result).rowcount or 0)


async def rotate_session(
    db: AsyncSession,
    *,
    refresh_token: str,
    user_agent: str | None = None,
    ip: str | None = None,
) -> tuple[IssuedTokens, str]:
    """用 refresh token 换取新的令牌对（轮换），返回 (新令牌, email)。

    异常：
    - 令牌无法解码 / 类型不符 → ``TOKEN_EXPIRED``
    - jti 不在台账（伪造或已清理）→ ``UNAUTHORIZED``
    - jti 已被撤销 → 判定重放，撤销该用户全部会话并抛 ``UNAUTHORIZED``
    - 台账记录已过期 → 撤销该条并抛 ``TOKEN_EXPIRED``
    """
    payload = decode_token(refresh_token, TOKEN_TYPE_REFRESH)
    email = str(payload.get("sub") or "")
    jti = str(payload.get("jti") or "")
    if not email or not jti:
        raise APIError(code=ErrorCode.UNAUTHORIZED)

    record = (await db.execute(select(ORMAuthRefreshToken).where(ORMAuthRefreshToken.jti == jti))).scalar_one_or_none()
    if record is None:
        raise APIError(code=ErrorCode.UNAUTHORIZED)

    if record.revoked_at is not None:
        # 重放：已撤销的令牌再次出现，说明令牌可能已泄露到第三方
        await revoke_all_for_user(db, str(record.user_id))
        raise APIError(code=ErrorCode.UNAUTHORIZED)

    now = datetime.now(UTC).replace(tzinfo=None)
    if record.expires_at is not None and record.expires_at <= now:
        record.revoked_at = now
        await db.flush()
        raise APIError(code=ErrorCode.TOKEN_EXPIRED)

    access_token, _ = create_access_token(email, str(record.role or "customer"))
    new_refresh_token, new_payload = create_refresh_token(email)
    new_jti = str(new_payload["jti"])

    record.revoked_at = now
    record.replaced_by = new_jti
    db.add(
        ORMAuthRefreshToken(
            jti=new_jti,
            user_id=record.user_id,
            email=email,
            role=record.role or "customer",
            expires_at=datetime.fromtimestamp(float(new_payload["exp"]), UTC).replace(tzinfo=None),
            user_agent=(user_agent or "")[:300] or None,
            ip=(ip or "")[:64] or None,
        )
    )
    await db.flush()

    return (
        IssuedTokens(
            access_token=access_token,
            refresh_token=new_refresh_token,
            access_max_age=_settings().access_token_expire_minutes * 60,
            refresh_max_age=_settings().refresh_token_expire_days * 24 * 3600,
        ),
        email,
    )


async def revoke_session(db: AsyncSession, refresh_token: str) -> None:
    """登出：撤销该 refresh token 对应的 jti（令牌无效时静默忽略）。"""
    if not refresh_token:
        return
    try:
        payload = jwt.decode(refresh_token, _settings().secret_key, algorithms=["HS256"])
    except JWTError:
        return

    jti = str(payload.get("jti") or "")
    if not jti:
        return

    await db.execute(
        update(ORMAuthRefreshToken)
        .where(
            ORMAuthRefreshToken.jti == jti,
            ORMAuthRefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC).replace(tzinfo=None))
    )
