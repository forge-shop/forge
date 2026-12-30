"""Admin Auth API — login / me / logout."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request
from jose import jwt
from passlib.context import CryptContext
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from forge.api.errors import APIError, ErrorCode
from forge.api.rate_limit import FailureLockout, SlidingWindowLimiter, client_ip
from forge.infrastructure.persistence.models import ORMAdminUser
from forge.infrastructure.persistence.repositories.user_repo import SQLAlchemyAdminUserRepository
from forge.main.config import settings
from forge.main.dependencies import get_current_admin, get_db
from forge.main.rbac import permissions_for

router = APIRouter()

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# 后台账号暴露面更敏感：单 IP 限流更严，连续失败锁定同一账号
_admin_login_ip_limiter = SlidingWindowLimiter(limit=5, window_seconds=60)
_admin_login_failures = FailureLockout(threshold=5, lockout_seconds=1800)


class LoginRequest(BaseModel):
    email: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict[str, object]


class UserInfo(BaseModel):
    id: str
    email: str
    name: str
    roles: list[str]
    permissions: list[str] = []


@router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)) -> dict[str, object]:
    _admin_login_ip_limiter.check(f"admin:login:ip:{client_ip(request)}")
    fail_key = f"admin:login:acct:{body.email.strip().lower()}"
    _admin_login_failures.ensure_allowed(fail_key)

    repo = SQLAlchemyAdminUserRepository()
    admin: ORMAdminUser | None = await repo.get_by_email(db, body.email)
    if admin is None or not pwd_context.verify(body.password, admin.password_hash):
        _admin_login_failures.fail(fail_key)
        raise APIError(code=ErrorCode.INVALID_CREDENTIALS)
    if not admin.is_active:
        raise APIError(code=ErrorCode.ACCOUNT_DISABLED)
    _admin_login_failures.succeed(fail_key)

    # Update last_login_at
    admin.last_login_at = datetime.now()  # type: ignore[assignment]
    await db.flush()

    payload = {
        "sub": admin.email,
        "role": admin.role,
        "exp": datetime.now(UTC) + timedelta(minutes=settings.access_token_expire_minutes),
    }
    token = jwt.encode(payload, settings.secret_key, algorithm="HS256")
    response_body: dict[str, object] = {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "user_id": admin.email,
            "email": admin.email,
            "name": admin.display_name,
            "role": admin.role,
        },
    }
    # 显式提交：last_login_at 必须在响应前落库，否则紧随的读请求看到旧登录时间（§29）。
    await db.commit()
    return response_body


@router.get("/me", response_model=UserInfo)
async def me(
    admin_claims: dict[str, object] = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    if not admin_claims:
        raise APIError(code=ErrorCode.UNAUTHORIZED)

    email = admin_claims.get("sub", "")
    repo = SQLAlchemyAdminUserRepository()
    admin: ORMAdminUser | None = await repo.get_by_email(db, email)  # type: ignore[arg-type]
    if admin is None:
        raise APIError(code=ErrorCode.USER_NOT_FOUND, http_status=401)

    roles = admin_claims.get("roles") or [admin_claims.get("role", "")]
    return {
        "id": str(admin.id),
        "email": admin.email,
        "name": admin.display_name,
        "roles": roles,
        "permissions": await permissions_for(db, roles),  # type: ignore[arg-type]
    }
