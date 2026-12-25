"""C-end Auth API — login / register / refresh / logout / me.

认证载体（TM-05 / TM-06）
-------------------------
- 令牌不再返回给前端 JS：登录 / 注册 / 刷新统一通过 ``Set-Cookie`` 下发
  ``forge_access``（httpOnly，短效）与 ``forge_refresh``（httpOnly，长效，仅 /auth 路径）。
- ``forge_session`` 是**非 httpOnly** 的登录状态标记，只存 "1"，不含任何凭据，
  供 SSR / 客户端快速判断"可能已登录"，真实鉴权仍以 ``/auth/me`` 为准。
- 兼容期保留 ``Authorization: Bearer <access>`` 通道：老客户端与内部脚本仍可用，
  但门户前端已不再读写该头。
- CSRF 主防线为 ``SameSite=Lax``；此外对使用 Cookie 鉴权的写请求做 Origin 同源校验
  （Origin 存在且与 Host 不一致时拒绝），避免第三方站点代为发起写操作。
"""

from typing import Literal, cast

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from passlib.context import CryptContext
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from forge.api.errors import APIError, ErrorCode
from forge.api.rate_limit import FailureLockout, SlidingWindowLimiter, client_ip
from forge.application.services import auth_session_service
from forge.application.services.auth_session_service import (
    TOKEN_TYPE_ACCESS,
    IssuedTokens,
    create_access_token,
    decode_token,
)
from forge.infrastructure.persistence.models import ORMUser
from forge.infrastructure.persistence.repositories.user_repo import SQLAlchemyUserRepository
from forge.main.config import settings
from forge.main.dependencies import get_db

router = APIRouter(tags=["C-end Auth"])

security_scheme = HTTPBearer(auto_error=False)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# access token Cookie：所有路径可见（API 调用需要）
ACCESS_COOKIE = "forge_access"
# refresh token Cookie：仅 /api/v1/auth 路径可见，缩小暴露面
REFRESH_COOKIE = "forge_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"
# 登录状态标记：非 httpOnly，仅承载 "1"
SESSION_COOKIE = "forge_session"

# 登录/注册限流：进程内滑动窗口 + 账号连续失败锁定。
# 单实例精确；多副本部署需在 Ingress/网关层叠加同等策略（见 docs/AUTH-SECURITY-TODO.md）。
_login_ip_limiter = SlidingWindowLimiter(limit=5, window_seconds=60)
_register_ip_limiter = SlidingWindowLimiter(limit=3, window_seconds=60)
_refresh_ip_limiter = SlidingWindowLimiter(limit=60, window_seconds=60)
_login_failures = FailureLockout(threshold=10, lockout_seconds=1800)

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    email: str
    password: str
    name: str


class AuthResponse(BaseModel):
    """登录 / 注册 / 刷新的响应。

    不包含 access_token 明文（改由 httpOnly Cookie 承载），``expires_in`` 为
    access token 剩余秒数，供前端在无感知刷新失败时兜底提示。
    """

    user_id: str
    user: dict[str, object]
    expires_in: int


class MeResponse(BaseModel):
    user_id: str
    email: str
    name: str
    role: str


class RefreshRequest(BaseModel):
    """非浏览器客户端可通过 body 传 refresh token；浏览器留空走 Cookie。"""

    refresh_token: str | None = None


# ---------------------------------------------------------------------------
# Cookie helpers
# ---------------------------------------------------------------------------


def _cookie_secure() -> bool:
    if settings.auth_cookie_secure is not None:
        return bool(settings.auth_cookie_secure)
    return settings.is_production


def _cookie_samesite() -> Literal["lax", "strict", "none"]:
    value = (settings.auth_cookie_samesite or "lax").lower()
    if value in ("lax", "strict", "none"):
        return cast("Literal['lax', 'strict', 'none']", value)
    return "lax"


def _cookie_domain() -> str | None:
    return settings.auth_cookie_domain or None


def _set_auth_cookies(response: Response, tokens: IssuedTokens) -> None:
    secure = _cookie_secure()
    samesite = _cookie_samesite()
    domain = _cookie_domain()

    response.set_cookie(
        ACCESS_COOKIE,
        tokens.access_token,
        max_age=tokens.access_max_age,
        path="/",
        httponly=True,
        secure=secure,
        samesite=samesite,
        domain=domain,
    )
    response.set_cookie(
        REFRESH_COOKIE,
        tokens.refresh_token,
        max_age=tokens.refresh_max_age,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=secure,
        samesite=samesite,
        domain=domain,
    )
    response.set_cookie(
        SESSION_COOKIE,
        "1",
        max_age=tokens.refresh_max_age,
        path="/",
        httponly=False,
        secure=secure,
        samesite=samesite,
        domain=domain,
    )


def _clear_auth_cookies(response: Response) -> None:
    secure = _cookie_secure()
    samesite = _cookie_samesite()
    domain = _cookie_domain()

    for name, path in (
        (ACCESS_COOKIE, "/"),
        (REFRESH_COOKIE, REFRESH_COOKIE_PATH),
    ):
        response.delete_cookie(
            name,
            path=path,
            httponly=True,
            secure=secure,
            samesite=samesite,
            domain=domain,
        )
    response.delete_cookie(
        SESSION_COOKIE,
        path="/",
        httponly=False,
        secure=secure,
        samesite=samesite,
        domain=domain,
    )


def _assert_same_origin(request: Request) -> None:
    """Cookie 鉴权的写请求做 Origin 同源校验（Origin 缺失时不阻断，由 SameSite 兜底）。"""
    if request.method.upper() in _SAFE_METHODS:
        return
    origin = request.headers.get("origin") or ""
    if not origin:
        return
    host = request.headers.get("host") or ""
    try:
        origin_host = origin.split("://", 1)[-1].split("/", 1)[0]
    except (IndexError, AttributeError):  # pragma: no cover - 畸形 Origin
        raise APIError(code=ErrorCode.FORBIDDEN) from None
    if origin_host and host and origin_host != host:
        raise APIError(code=ErrorCode.FORBIDDEN)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _create_token(email: str, role: str) -> tuple[str, dict[str, object]]:
    """签发 access token（保留原签名：返回 (token, payload)，供既有调用与测试使用）。"""
    return create_access_token(email, role)


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme),
) -> dict[str, object]:
    """从 Bearer 头或 httpOnly Cookie 解析当前用户。

    Cookie 通道下对写请求追加 Origin 校验（CSRF 纵深防御）。
    """
    token = ""
    from_cookie = False
    if credentials is not None and credentials.credentials:
        token = credentials.credentials
    else:
        token = request.cookies.get(ACCESS_COOKIE, "")
        from_cookie = bool(token)

    if not token:
        raise APIError(code=ErrorCode.UNAUTHORIZED)

    if from_cookie:
        _assert_same_origin(request)

    payload = decode_token(token, TOKEN_TYPE_ACCESS)
    return {"sub": payload.get("sub", ""), "role": payload.get("role", "customer")}


def _auth_payload(user: ORMUser, tokens: IssuedTokens) -> dict[str, object]:
    return {
        "user_id": str(user.id),
        "user": {
            "id": str(user.id),
            "email": user.email,
            "name": user.name,
            "role": user.role,
        },
        "expires_in": tokens.access_max_age,
    }


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/auth/login", response_model=AuthResponse)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    ip = client_ip(request)
    _login_ip_limiter.check(f"c:login:ip:{ip}")
    fail_key = f"c:login:acct:{body.email.strip().lower()}"
    _login_failures.ensure_allowed(fail_key)

    repo = SQLAlchemyUserRepository()
    user: ORMUser | None = await repo.get_by_email(db, body.email)
    if user is None or not pwd_context.verify(body.password, user.password_hash):
        _login_failures.fail(fail_key)
        raise APIError(code=ErrorCode.INVALID_CREDENTIALS)
    if not user.is_active:
        raise APIError(code=ErrorCode.ACCOUNT_DISABLED)
    _login_failures.succeed(fail_key)

    tokens = await auth_session_service.issue_session(
        db,
        user_id=str(user.id),
        email=str(user.email),
        role=str(user.role),
        user_agent=request.headers.get("user-agent"),
        ip=ip,
    )
    # 显式提交：get_db 的 commit 位于响应之后，若依赖其兜底，紧随的 /auth/me 会读不到刚建立的会话
    await db.commit()
    _set_auth_cookies(response, tokens)
    return _auth_payload(user, tokens)


@router.post("/auth/register", response_model=AuthResponse)
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    _register_ip_limiter.check(f"c:register:ip:{client_ip(request)}")
    repo = SQLAlchemyUserRepository()
    existing = await repo.get_by_email(db, body.email)
    if existing is not None:
        raise APIError(code=ErrorCode.EMAIL_ALREADY_REGISTERED)

    password_hash = pwd_context.hash(body.password)
    user: ORMUser = await repo.create(db, body.email, password_hash, body.name)
    # 先 flush + refresh 拿到完整行，最终提交在本函数末尾显式执行
    await db.flush()
    await db.refresh(user)

    tokens = await auth_session_service.issue_session(
        db,
        user_id=str(user.id),
        email=str(user.email),
        role=str(user.role),
        user_agent=request.headers.get("user-agent"),
        ip=client_ip(request),
    )
    # 显式提交：注册返回后前端会立刻请求 /auth/me，不能依赖响应后的兜底提交
    await db.commit()
    _set_auth_cookies(response, tokens)
    return _auth_payload(user, tokens)


@router.post("/auth/refresh", response_model=AuthResponse)
async def refresh(
    request: Request,
    response: Response,
    body: RefreshRequest | None = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """用 refresh token 换取新的令牌对（轮换）。

    令牌来源优先 body（非浏览器客户端），其次 httpOnly Cookie（浏览器）。
    """
    _refresh_ip_limiter.check(f"c:refresh:ip:{client_ip(request)}")
    token = (body.refresh_token if body else None) or request.cookies.get(REFRESH_COOKIE, "")
    if not token:
        _clear_auth_cookies(response)
        raise APIError(code=ErrorCode.UNAUTHORIZED)

    try:
        tokens, email = await auth_session_service.rotate_session(
            db,
            refresh_token=token,
            user_agent=request.headers.get("user-agent"),
            ip=client_ip(request),
        )
    except APIError:
        # 刷新失败即会话失效：清 Cookie，避免前端无限重试
        _clear_auth_cookies(response)
        raise

    user: ORMUser | None = await SQLAlchemyUserRepository().get_by_email(db, email)
    if user is None or not user.is_active:
        if user is not None:
            await auth_session_service.revoke_all_for_user(db, str(user.id))
        # 账号失效时先落实撤销，再清 Cookie 拒绝，避免撤销随异常回滚
        await db.commit()
        _clear_auth_cookies(response)
        raise APIError(code=ErrorCode.UNAUTHORIZED)

    # 显式提交：轮换结果必须落库，否则前端紧随的请求会复用同一 refresh token
    await db.commit()
    _set_auth_cookies(response, tokens)
    return _auth_payload(user, tokens)


@router.post("/auth/logout")
async def logout(
    request: Request,
    response: Response,
    body: RefreshRequest | None = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """登出：撤销当前 refresh token 并清除全部认证 Cookie。"""
    token = (body.refresh_token if body else None) or request.cookies.get(REFRESH_COOKIE, "")
    _assert_same_origin(request)
    await auth_session_service.revoke_session(db, token)
    # 显式提交：登出后旧 refresh token 立即失效
    await db.commit()
    _clear_auth_cookies(response)
    return {"success": True}


@router.get("/auth/me", response_model=MeResponse)
async def me(
    user_claims: dict[str, object] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    email = user_claims.get("sub", "")
    repo = SQLAlchemyUserRepository()
    user: ORMUser | None = await repo.get_by_email(db, email)  # type: ignore[arg-type]
    if user is None:
        raise APIError(code=ErrorCode.USER_NOT_FOUND)
    return {
        "user_id": str(user.id),
        "email": user.email,
        "name": user.name,
        "role": str(user.role),
    }
