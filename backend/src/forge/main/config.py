from functools import lru_cache

from pydantic_settings import BaseSettings

# 仓库内置的弱默认密钥：仅限本地开发使用。生产环境使用该值会被启动守卫拒绝
# （见 ``Settings.verify_secret_key``）。JWT 签名与系统配置密文密钥均由该值派生。
DEFAULT_INSECURE_SECRET_KEY = "dev-secret-key-change-in-production"
# SECRET_KEY 最小长度：HS256 签名密钥过短可被离线暴力破解。
MIN_SECRET_KEY_LENGTH = 32
# 视为生产环境的 app_env 取值（大小写不敏感）。
PRODUCTION_ENV_ALIASES = frozenset({"production", "prod", "live"})


class Settings(BaseSettings):
    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5433/forge"

    # Redis
    redis_url: str = "redis://:redispass@localhost:6380/0"

    # App
    # 运行环境：development / staging / production。production 时 SECRET_KEY 必须由环境变量注入，
    # 否则启动守卫会让进程启动失败（见 verify_secret_key）。
    app_env: str = "development"
    secret_key: str = DEFAULT_INSECURE_SECRET_KEY
    debug: bool = True
    region: str = "na"
    default_currency: str = "USD"

    # OpenAI
    openai_api_key: str = "sk-placeholder"

    # LLM（OpenAI 兼容协议）默认值；Admin「AI 配置」页保存后会覆盖此处
    ai_llm_base_url: str = "https://integrate.api.nvidia.com/v1"
    ai_llm_api_key: str = ""
    ai_llm_model: str = "meta/llama-3.3-70b-instruct"
    ai_llm_temperature: float = 0.7
    ai_llm_max_tokens: int = 1024

    # AI Service
    ai_service_url: str = "http://localhost:8001"

    # Supplier MCP (P2-5)
    zendrop_mcp_url: str = "https://app.zendrop.com/mcp/v1"

    # MinIO
    minio_endpoint: str = "localhost:9002"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "product-images"
    # 显式指定 MinIO 协议（true=HTTPS），不依赖主机名猜测；容器内服务名走 HTTP
    minio_secure: bool = False
    # 签名 URL 密钥（P3）：配置后 /minio/**、/uploads/** 强制校验 exp+sig；为空则降级不校验
    minio_signed_url_secret: str = ""
    minio_signed_url_ttl: int = 7 * 24 * 3600

    # JWT
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # 认证缓存（TM-11）：管理员身份与「角色 → 权限码」的进程内 TTL 缓存秒数。
    # 0 表示关闭缓存（每个请求查库），用于排障对照。
    # 注意：后端当前为 uvicorn 单进程（Dockerfile CMD 无 --workers），进程内失效即时生效；
    # 若改为多 worker，需换共享缓存（Redis）或事件广播，否则各进程失效不同步。
    auth_cache_ttl_seconds: int = 300

    # 认证 Cookie（TM-06）：浏览器只持有 httpOnly Cookie，前端 JS 不再读取令牌。
    # secure 留空表示按 app_env 推导（生产 HTTPS 强制 true），本地 HTTP 调试可显式置 false。
    auth_cookie_secure: bool | None = None
    # Cookie 作用域：留空表示仅当前域名（不含子域）。多子域共享登录态时填 .example.com。
    auth_cookie_domain: str = ""
    # SameSite 策略：lax 阻止跨站 POST 携带 Cookie（CSRF 主防线），同时兼容顶层导航回站。
    auth_cookie_samesite: str = "lax"

    # 允许携带凭据（Cookie）的跨源来源，逗号分隔，例如
    # "https://www.example.com,https://admin.example.com"。
    # 认证凭据改为 Cookie 后，浏览器要求 Access-Control-Allow-Origin 必须是具体来源且
    # 不能是 "*"，否则带凭据的跨源请求会被拦截；留空表示只放通同源调用（BFF/Nitro 代理场景）。
    cors_allow_origins: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        """解析后的跨源白名单；空列表表示未配置（仅同源可用）。"""
        return [item.strip() for item in self.cors_allow_origins.split(",") if item.strip()]

    @property
    def is_production(self) -> bool:
        """当前是否运行在生产环境。"""
        return self.app_env.strip().lower() in PRODUCTION_ENV_ALIASES

    def verify_secret_key(self) -> list[str]:
        """校验 SECRET_KEY 强度，返回问题清单（空列表表示合格）。

        生产环境存在问题时直接抛 ``RuntimeError``，让进程启动失败（fail fast），
        避免带着可公开推导的默认密钥上线；非生产环境只返回问题清单，
        由调用方决定是否告警，不阻断本地开发。
        """
        value = self.secret_key.strip()
        problems: list[str] = []
        if not value:
            problems.append("SECRET_KEY 为空")
        elif value == DEFAULT_INSECURE_SECRET_KEY:
            problems.append("SECRET_KEY 仍为仓库内置默认值")
        if len(value) < MIN_SECRET_KEY_LENGTH:
            problems.append(f"SECRET_KEY 长度 {len(value)} < {MIN_SECRET_KEY_LENGTH}")
        if problems and self.is_production:
            raise RuntimeError(
                "生产环境 SECRET_KEY 校验失败：" + "；".join(problems) + "。"
                f"请通过环境变量 SECRET_KEY 注入 ≥{MIN_SECRET_KEY_LENGTH} 字符随机值"
                "（例如 openssl rand -hex 32）。注意 JWT 签名与系统配置密文密钥均由该值派生，"
                "轮换后既有密文需在后台重新填写。"
            )
        return problems

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "case_sensitive": False}


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
