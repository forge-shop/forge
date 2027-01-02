import logging
import mimetypes
import typing
from collections.abc import AsyncIterator, Awaitable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import cast

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from forge.main.config import settings

logger = logging.getLogger(__name__)

# Windows 的 mimetypes 不识别部分媒体扩展名，StaticFiles 会回退为
# application/octet-stream，导致浏览器/下载器（IDM 等）把图片当未知二进制
# 频繁弹出下载。在此补齐常用缺失映射，必须在挂载 /uploads 之前生效。
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("image/avif", ".avif")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("font/woff", ".woff")

_UPLOADS_DIR = Path(__file__).resolve().parents[3] / "uploads"
_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Startup
    # P0 启动守卫：生产环境 SECRET_KEY 为默认值/空/过短时直接启动失败，
    # 避免带着可推导密钥上线导致 JWT 可伪造、配置密文可解密；开发环境仅告警。
    _secret_key_problems = settings.verify_secret_key()
    if _secret_key_problems:
        logger.warning(
            "SECRET_KEY 弱配置（app_env=%s）：%s",
            settings.app_env,
            "；".join(_secret_key_problems),
        )
    try:
        from forge.main.scheduler import start_scheduler

        start_scheduler()
    except ImportError:
        pass
    yield
    # Shutdown
    try:
        from forge.main.scheduler import stop_scheduler

        stop_scheduler()
    except ImportError:
        pass
    # 显式释放数据库连接池。uvicorn 收到 SIGTERM 后若仍有存活连接，进程退出时
    # 内核会向残留 TCP 连接发 RST/FIN，PostgreSQL 后端进程写结果集即触发
    # "server process ... was terminated by signal 13: Broken pipe"，
    # 并让数据库在下次启动时进入 crash recovery。dispose 主动送终止包并等
    # 连接归还，是消除该信号的最小必要动作。
    try:
        from forge.main.dependencies import engine

        await engine.dispose()
    except ImportError:
        pass


app = FastAPI(
    title="Forge Backend",
    version="0.1.0",
    lifespan=lifespan,
)

from forge.api.errors import register_error_handlers  # noqa: E402

register_error_handlers(app)


async def _product_validation_handler(request: Request, exc: Exception) -> JSONResponse:
    """ProductValidationError -> 400 with field-level errors (never 500)."""
    pve = cast("ProductValidationError", exc)
    errors = [{"field": field, "code": "VALIDATION_ERROR", "message": message} for field, message in pve.errors.items()]
    return JSONResponse(
        status_code=400,
        content={"code": "BAD_REQUEST", "message": "Bad request.", "status": 400, "errors": errors},
    )


try:
    from forge.application.services.product_service import ProductValidationError

    app.add_exception_handler(ProductValidationError, _product_validation_handler)
except ImportError:
    pass

# 认证凭据改为 httpOnly Cookie 后，浏览器禁止 `Access-Control-Allow-Origin: *` 与
# 凭据同时使用；这里按 CORS_ALLOW_ORIGINS 白名单放通，未配置时退化为「跨源只读、
# 不带凭据」，同源（含 Nitro / nginx 代理）不受影响。
_CORS_ORIGINS = settings.cors_origin_list
app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS or ["*"],
    allow_credentials=bool(_CORS_ORIGINS),
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount(
    "/uploads",
    StaticFiles(directory=str(_UPLOADS_DIR), check_dir=False),
    name="uploads",
)


@app.middleware("http")
async def _uploads_signature_gate(
    request: Request, call_next: typing.Callable[[Request], Awaitable[Response]]
) -> Response:
    """P3 signed-URL gate for /uploads/** (local-storage fallback path).

    /minio/** is gated inside minio_proxy.py; this middleware covers the
    StaticFiles mount so both protected media paths share the same policy.
    """
    if request.url.path.startswith("/uploads/"):
        from forge.infrastructure.services.url_signer import verify_url

        if not verify_url(
            request.url.path,
            exp=request.query_params.get("exp"),
            sig=request.query_params.get("sig"),
        ):
            return Response(status_code=403, content="forbidden: missing or invalid signature")
    return await call_next(request)


try:
    from forge.api.minio_proxy import minio_router

    app.include_router(minio_router)
except ImportError:
    pass


@app.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "healthy", "version": "0.1.0"}


# Include routers
try:
    from forge.api.admin.v1.router import admin_router

    app.include_router(admin_router)
except ImportError:
    pass

try:
    from forge.api.v1.auth import router as public_auth_router

    app.include_router(public_auth_router, prefix="/api/v1")
except ImportError:
    pass

try:
    from forge.api.v1.site_profile import router as public_site_profile_router

    app.include_router(public_site_profile_router, prefix="/api/v1")
except ImportError:
    pass

try:
    from forge.api.v1.products import router as public_products_router

    app.include_router(public_products_router, prefix="/api/v1")
except ImportError:
    pass

try:
    from forge.api.v1.pets import router as public_pets_router

    app.include_router(public_pets_router, prefix="/api/v1")
except ImportError:
    pass

try:
    from forge.api.v1.cart import router as public_cart_router

    app.include_router(public_cart_router, prefix="/api/v1")
except ImportError:
    pass

try:
    from forge.api.v1.orders import router as public_orders_router

    app.include_router(public_orders_router, prefix="/api/v1")
except ImportError:
    pass

try:
    from forge.api.v1.currencies import router as public_currencies_router

    app.include_router(public_currencies_router, prefix="/api/v1")
except ImportError:
    pass

try:
    from forge.api.v1.webhooks import router as webhooks_router

    app.include_router(webhooks_router, prefix="/api/v1")
except ImportError:
    pass

try:
    from forge.api.v1.shipping_webhooks import router as shipping_webhooks_router

    app.include_router(shipping_webhooks_router, prefix="/api")
except ImportError:
    pass

try:
    from forge.api.v1.reviews import public_reviews_router as public_product_reviews_router
    from forge.api.v1.reviews import router as public_reviews_router

    app.include_router(public_reviews_router, prefix="/api/v1")
    app.include_router(public_product_reviews_router, prefix="/api/v1")
except ImportError:
    pass

try:
    from forge.api.v1.returns import router as public_returns_router

    app.include_router(public_returns_router, prefix="/api/v1")
except ImportError:
    pass

try:
    from forge.api.v1.resource_download import router as public_resource_download_router

    app.include_router(public_resource_download_router, prefix="/api/v1")
except ImportError:
    pass

try:
    from forge.api.v1.content import router as public_content_router

    app.include_router(public_content_router, prefix="/api/v1")
except ImportError:
    pass

try:
    from forge.api.v1.ai import router as public_ai_router

    app.include_router(public_ai_router, prefix="/api/v1")
except ImportError:
    pass

try:
    from forge.api.admin.v1.routes import router as routes_router

    app.include_router(routes_router)
except ImportError:
    pass

# 对外 MCP Server（P3）：/mcp/sse + /mcp/messages/
try:
    from forge.mcp import build_mcp_app

    app.mount("/mcp", build_mcp_app(), name="mcp")
except ImportError:
    pass
