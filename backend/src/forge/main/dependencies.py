from collections.abc import AsyncGenerator
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload

from forge.infrastructure.persistence.models import ORMAdminUser
from forge.main.auth_cache import forget_admin_identity, get_admin_identity, remember_admin_identity
from forge.main.config import settings

# 连接池配置：PostgreSQL 在 WSL/rootless Podman 下发生 crash recovery 时会断开服务端连接，
# 若无探测机制，池内已失效连接会被直接复用，asyncpg 抛 InterfaceError 并被兜底成 HTTP 500。
# pool_pre_ping 在取出连接前探活，失效则丢弃重建；pool_recycle 定期回收，pool_use_lifo 减少空闲连接老化。
engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    pool_pre_ping=True,
    pool_recycle=300,
    pool_size=10,
    max_overflow=20,
    pool_timeout=10,
    pool_use_lifo=True,
)
async_session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

security_scheme = HTTPBearer(auto_error=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def get_current_admin(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(security_scheme),  # noqa: B008 — FastAPI 依赖标准写法
    db: AsyncSession = Depends(get_db),  # noqa: B008 — FastAPI 依赖标准写法
) -> dict[str, Any]:
    """校验 JWT 并返回当前管理员 claims。

    - 无 token / 无效 token → 401
    - 账号不存在或已禁用 → 401
    - role 以 admin_users.role 为准（不信任 token 中的 role）

    令牌来源：优先 Authorization: Bearer（admin 独立端），其次 httpOnly Cookie
    `forge_access`（portal-web 内嵌管理页，凭据不再由 JS 持有）。
    """
    raw_token = credentials.credentials if credentials is not None else request.cookies.get("forge_access")
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="UNAUTHORIZED")
    try:
        payload = jwt.decode(
            raw_token,
            settings.secret_key,
            algorithms=["HS256"],
        )
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from None

    email = payload.get("sub", "")
    # 命中缓存直接返回：缓存只保存「已确认存在且启用」的身份（TM-11），
    # 停用 / 删除 / 改角色由写端点显式失效，不会靠 TTL 兜底才发现。
    cached = get_admin_identity(email)
    if cached is not None:
        return cached

    admin = (
        await db.execute(
            select(ORMAdminUser).where(ORMAdminUser.email == email).options(selectinload(ORMAdminUser.roles))
        )
    ).scalar_one_or_none()
    if admin is None or not admin.is_active:
        # 账号刚被停用/删除时可能命中上一次的缓存值，这里顺手作废，避免 TTL 窗口内继续放行。
        forget_admin_identity(email)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="UNAUTHORIZED")

    roles = [r.name for r in admin.roles] or ([admin.role] if admin.role else [])
    claims = {
        "sub": admin.email,
        "user_id": str(admin.id),
        "role": roles[0] if roles else "",
        "roles": roles,
    }
    remember_admin_identity(email, claims)
    return claims
