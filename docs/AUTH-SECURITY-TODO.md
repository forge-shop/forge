# 认证鉴权安全加固清单

> **状态**：2026-12-15 复核。本文档已按仓库真实代码重写，此前版本中"JWT 占位、角色占位"的描述已过时。
>
> **2026-12-19 状态核实**：上方"已完成"表 8 项经代码复核全部成立；P0（1 项）与 P1（3 项）、P2（2 项）**均未落地**。本文档仍为**有效待办清单**，不是历史记录。
>
> **涉及位置**：
> - `backend/src/forge/main/dependencies.py`（admin 侧鉴权）
> - `backend/src/forge/api/v1/auth.py`（C 端鉴权）
> - `backend/src/forge/api/admin/v1/auth.py`（admin 登录）
> - `backend/src/forge/api/rate_limit.py`（登录限流）
> - `portal-web/app/stores/auth.ts`、`portal-web/app/middleware/auth.ts`
> - `backend/src/forge/main/config.py`（密钥配置）

---

## 已完成（复核确认 + 本轮落地）

| 项 | 状态 | 实现位置 |
| --- | --- | --- |
| JWT 真实签名与过期校验 | 已完成 | `dependencies.get_current_admin`：`jwt.decode(HS256)`，无效/过期返回 401 |
| 角色以数据库为准 | 已完成 | `get_current_admin` 依据 `payload["sub"]` 查 `ORMAdminUser`，roles 取 `admin.roles`/`admin.role`，不信任 token 内 role |
| 账号停用即失效 | 已完成 | `admin is None or not admin.is_active` → 401 |
| C 端 token 校验 | 已完成 | `api/v1/auth.get_current_user` 校验签名与过期（`TOKEN_EXPIRED`） |
| `GET /auth/me` 返回 role | 2026-12-15 完成 | `MeResponse.role` 取自 `ORMUser.role`；前端 `fetchUser()` 不再硬编码空串 |
| Cookie `secure` 标记 | 2026-12-15 完成 | `stores/auth.ts`：`secure: import.meta.env.PROD` |
| 登录限流 + 失败锁定 | 2026-12-15 完成 | `api/rate_limit.py`；C 端 5 次/分钟/IP + 10 次失败锁 30 分钟；admin 5 次/分钟/IP + 5 次失败锁 30 分钟 |
| 前端 `/admin` 死路径清理 | 2026-12-15 完成 | `middleware/auth.ts` 删除占位分支（portal-web 不承载 `/admin` 页面，管理端为独立应用 `admin/`） |

---

## P0 — 上线前必须确认

### 1. `SECRET_KEY` 必须由部署环境覆盖

**当前**：`backend/src/forge/main/config.py` 默认值 `dev-secret-key-change-in-production`。

**风险**：若生产环境变量未覆盖，任何人都可用公开默认密钥伪造管理员 JWT。

**要求**：部署清单强制注入 `SECRET_KEY`，发布前核查 `forge-backend` 容器环境变量已生效；后续可加"生产环境使用默认密钥则启动失败"的启动守卫。

**2026-12-19 证据**：`backend/src/forge/main/config.py:14` 默认值仍为 `dev-secret-key-change-in-production`；全后端无生产环境校验或启动守卫。

**2026-12-19 已关闭（提交 `810ea86`）**：

- `config.py` 新增 `DEFAULT_INSECURE_SECRET_KEY`、`MIN_SECRET_KEY_LENGTH = 32`、`PRODUCTION_ENV_ALIASES`、`app_env`、`is_production`、`verify_secret_key()`；生产环境遇空值 / 仓库默认值 / 长度 < 32 一律抛 `RuntimeError`，并给出 `openssl rand -hex 32` 注入指引。
- `application.py` 的 `lifespan()` startup 首行调用守卫，非生产环境只记 `warning` 不阻断（实测开发环境启动日志：`SECRET_KEY 弱配置（app_env=development）：SECRET_KEY 仍为仓库内置默认值`，随后 `Application startup complete.`）。
- 修复部署链路键名不一致：`docker/docker-compose.yml` 与 `k8s/templates/secrets.yaml` 的 `JWT_SECRET_KEY` 改为后端实际读取的 `SECRET_KEY`；`k8s/templates/configmap.yaml` / `values.yaml` 补 `APP_ENV`（集群默认 `production`）。
- 单测 `backend/tests/unit/main/test_secret_key_guard.py` 16 例通过；容器内 `APP_ENV=production` 实测抛 `RuntimeError`。

---

## P1 — 建议上线前完成

### 2. Cookie `httpOnly`（需 BFF 或后端下发 Cookie）

**当前**：`forge_token` 由前端写入，JS 可读，XSS 下可被窃取；已具备 `secure`(PROD) + `sameSite=lax`。

**为何未直接改**：Nuxt `useCookie` 写的是 document.cookie，设置 `httpOnly` 无效；真正 httpOnly 需二选一：

| 方案 | 说明 | 影响面 |
| --- | --- | --- |
| A. 后端 `Set-Cookie` | 登录接口直接下发 httpOnly Cookie，前端不再持有 token | 需改 C 端接口契约、Nuxt SSR 转发、CSRF 防护 |
| B. BFF 代理 | Nuxt server 路由持有 token，浏览器只拿会话 Cookie | 需新增 server 层，改动最大 |

**结论**：单独立项评估，不在本清单内顺手改。

**2026-12-19 证据**：全后端无 `set_cookie` 调用，Cookie 仍由前端写入。

### 3. Token 有效期错配（缺 refresh）

**当前**：JWT `access_token_expire_minutes = 30`，Cookie `maxAge` 为 7 天。

**表现**：登录 30 分钟后接口 401，前端 `fetchUser()` 收到 401 会清 token 并跳登录页，用户被"莫名登出"。

**要求**：签发短效 access + 长效 refresh（access 15–30 分钟，refresh 7 天，使用后轮换），或按产品决策统一为单一有效期。

**2026-12-19 证据**：`config.py:48` 存在 `refresh_token_expire_days` 但全仓无任何使用点，无 refresh 端点；`refresh` 仅出现在物流供应商凭证逻辑中。

### 4. 限流的多副本局限

**当前**：`api/rate_limit.py` 为进程内实现，无外部依赖、单实例精确。

**局限**：多副本 / 多 Pod 部署时各实例独立计数，实际放行量为 N 倍。

**要求**：Ingress / 网关层叠加同等策略（如 `limit_req` / Traefik RateLimit 中间件），后端限流保留为纵深防御；需全局精确计数时再引入 Redis。

**2026-12-19 证据**：`gateway/nginx.conf` 中 `limit_req` / `limit_conn` 计数为 0；现有进程内 `SlidingWindowLimiter` 位于 `api/v1/auth.py:26`（登录 5/60s）、`:27`（注册 3/60s）、`api/admin/v1/auth.py:24`（5/60s）。

**2026-12-19 已关闭（提交 `810ea86`）**：

- `gateway/nginx.conf` 新增 `limit_req_zone ... zone=forge_auth:10m rate=6r/m`、`zone=forge_api:10m rate=30r/s`、`limit_conn_zone ... zone=forge_conn:10m`。
- 精确 location 收紧认证端点：`/api/v1/auth/login`、`/api/v1/auth/register`、`/api/admin/v1/auth/login` 各 `limit_req zone=forge_auth burst=5 nodelay` + `limit_conn forge_conn 20`；通用 `^~ /api` 为 `forge_api burst=60 nodelay` + `limit_conn 50`。
- `limit_req_status` / `limit_conn_status` 统一 429，`error_page 429 = @rate_limited` 输出与后端 `ErrorCode.RATE_LIMITED` 同构 JSON 并带 `Retry-After: 60`（nginx 默认 503 + HTML 会破坏前端契约）。
- 实测：`nginx -t` 通过；连续请求登录 8 次状态码 `401 401 401 401 401 429 429 429`；同时 `products=200`、`/admin/=200` 未受影响。后端进程内限流保留为纵深防御。

---

## P2 — 可迭代

### 5. 角色查询缓存

`get_current_admin` 每次请求查 `admin_users`，高频接口可加 TTL 缓存（5 分钟）降低 DB 压力。属性能项，非安全阻塞。

**2026-12-19 证据**：仅 `backend/src/forge/main/config.py:53` 的 `lru_cache`，无角色查询 TTL 缓存。

### 6. C 端角色路由守卫

C 端当前只需登录态，无按角色区分页面的需求；未来若出现，再在 `middleware/auth.ts` 按 `store.user.role` 判定。

---

## 修复顺序建议

```
SECRET_KEY 部署核查 → Token 刷新 → Cookie httpOnly（BFF 评估）→ 网关层限流 → 角色缓存
```

## 完成后清理

本清单 P0/P1 全部关闭后，删除本文件并在 `CHANGELOG.md` 记录。
