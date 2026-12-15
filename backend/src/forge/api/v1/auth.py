"""C-end Auth API — login / register / me."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from forge.api.errors import APIError, ErrorCode
from forge.api.rate_limit import FailureLockout, SlidingWindowLimiter, client_ip
from forge.infrastructure.persistence.models import ORMUser
from forge.infrastructure.persistence.repositories.user_repo import SQLAlchemyUserRepository
from forge.main.config import settings
from forge.main.dependencies import get_db

router = APIRouter(tags=["C-end Auth"])

security_scheme = HTTPBearer(auto_error=False)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# 登录/注册限流：进程内滑动窗口 + 账号连续失败锁定。
# 单实例精确；多副本部署需在 Ingress/网关层叠加同等策略（见 docs/AUTH-SECURITY-TODO.md）。
_login_ip_limiter = SlidingWindowLimiter(limit=5, window_seconds=60)
_register_ip_limiter = SlidingWindowLimiter(limit=3, window_seconds=60)
_login_failures = FailureLockout(threshold=10, lockout_seconds=1800)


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
    access_token: str
    token_type: str = "bearer"
    user_id: str
    user: dict[str, object]


class MeResponse(BaseModel):
    user_id: str
    email: str
    name: str
    role: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _create_token(email: str, role: str) -> tuple[str, dict[str, object]]:
    now = datetime.now(UTC)
    expire = now + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": email,
        "role": role,
        "iat": now,
        "exp": expire,
    }
    token = jwt.encode(payload, settings.secret_key, algorithm="HS256")
    return token, payload


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme),
) -> dict[str, object]:
    if credentials is None:
        raise APIError(code=ErrorCode.UNAUTHORIZED)
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.secret_key,
            algorithms=["HS256"],
        )
        return {"sub": payload.get("sub", ""), "role": payload.get("role", "customer")}
    except JWTError:
        raise APIError(code=ErrorCode.TOKEN_EXPIRED) from None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/auth/login", response_model=AuthResponse)
async def login(body: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)) -> dict[str, object]:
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
    token, _ = _create_token(str(user.email), str(user.role))
    return {
        "access_token": token,
        "token_type": "bearer",
        "user_id": str(user.id),
        "user": {
            "id": str(user.id),
            "email": user.email,
            "name": user.name,
            "role": user.role,
        },
    }


@router.post("/auth/register", response_model=AuthResponse)
async def register(body: RegisterRequest, request: Request, db: AsyncSession = Depends(get_db)) -> dict[str, object]:
    _register_ip_limiter.check(f"c:register:ip:{client_ip(request)}")
    repo = SQLAlchemyUserRepository()
    existing = await repo.get_by_email(db, body.email)
    if existing is not None:
        raise APIError(code=ErrorCode.EMAIL_ALREADY_REGISTERED)

    password_hash = pwd_context.hash(body.password)
    user: ORMUser = await repo.create(db, body.email, password_hash, body.name)
    # commit is handled by get_db dependency; flush + refresh to get full row
    await db.flush()
    await db.refresh(user)

    token, _ = _create_token(str(user.email), str(user.role))
    return {
        "access_token": token,
        "token_type": "bearer",
        "user_id": str(user.id),
        "user": {
            "id": str(user.id),
            "email": user.email,
            "name": user.name,
            "role": user.role,
        },
    }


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
