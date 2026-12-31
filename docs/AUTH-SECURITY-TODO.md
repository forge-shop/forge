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
| Cookie `httpOnly` 下发（TM-06） | 2026-12-25 完成 | `api/v1/auth.py`：`forge_access` / `forge_refresh` 均为 `HttpOnly`，响应体不再返回令牌；Cookie 通道写请求校验 `Origin` |
| Token refresh + 轮换（TM-05） | 2026-12-25 完成 | `application/services/auth_session_service.py` + `auth_refresh_tokens` 台账；`POST /auth/refresh` 轮换、重放撤销 |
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

**2026-12-25 已关闭（方案 A：后端 `Set-Cookie`，分支 `feature/auth-cookie-refresh`）**：

- 后端 `backend/src/forge/api/v1/auth.py` 在登录 / 注册 / 刷新后直接下发 Cookie：`forge_access`（`HttpOnly`、`SameSite=lax`、`Path=/`）、`forge_refresh`（`HttpOnly`、`Path=/api/v1/auth`、7 天）、`forge_session`（非 HttpOnly，仅作"已登录"标记供前端守卫读取）；生产环境自动带 `Secure`。
- 响应体不再返回 `access_token` / `refresh_token`，浏览器侧 JS 无法读取令牌，XSS 无法直接窃取凭证。
- CSRF：`SameSite=lax` 为主防线，叠加 `get_current_user` 对 Cookie 通道写请求的 `Origin` 同源校验（跨站写请求实测 403）。
- 前端改造：`portal-web/app/server/api/v1/[...path].ts` 作为同源 BFF 透传 Cookie 与 `Set-Cookie`；`stores/auth.ts` 不再写 `forge_token`；`useApi.ts` / `useAdminApi.ts` 不再注入 `Authorization`。
- 配置项：`auth_cookie_secure`、`auth_cookie_domain`、`auth_cookie_samesite`、`cors_allow_origins`（携带凭据时 CORS 必须回具体来源）。
- 端到端验证：注册 → 紧随 `GET /auth/me` 200（脚本 9 项断言全绿，含无 Cookie 401、跨站 Origin 403、登出后 401）。

### 3. Token 有效期错配（缺 refresh）

**当前**：JWT `access_token_expire_minutes = 30`，Cookie `maxAge` 为 7 天。

**表现**：登录 30 分钟后接口 401，前端 `fetchUser()` 收到 401 会清 token 并跳登录页，用户被"莫名登出"。

**要求**：签发短效 access + 长效 refresh（access 15–30 分钟，refresh 7 天，使用后轮换），或按产品决策统一为单一有效期。

**2026-12-19 证据**：`config.py:48` 存在 `refresh_token_expire_days` 但全仓无任何使用点，无 refresh 端点；`refresh` 仅出现在物流供应商凭证逻辑中。

**2026-12-25 已关闭（分支 `feature/auth-cookie-refresh`）**：

- 新增轮换台账 `auth_refresh_tokens`（migration `0058_auth_refresh_tokens`，`down_revision=0057_currency_exchange_rates`）：`jti` 唯一、`revoked_at` 标记轮换/登出、`replaced_by` 串联会话族，不落令牌原文。
- 新增 `backend/src/forge/application/services/auth_session_service.py`：`create_access_token`（`access_token_expire_minutes=30`）、`create_refresh_token`（`refresh_token_expire_days=7`，含 `jti`）、`issue_session`、`rotate_session`、`revoke_session`、`revoke_all_for_user`。
- `POST /api/v1/auth/refresh`：校验 `typ=refresh` 后原子轮换，旧 refresh 再次使用判定为重放 → 401 并撤销该用户全部会话。
- 账号停用或不存在时轮换后撤销整条会话并清 Cookie。
- 单测 `backend/tests/unit/api/test_auth_cookie_refresh.py`；端到端实测：刷新 200、access 与 refresh 均轮换、旧 refresh 重放 401、登出后 `/auth/me` 401。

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

**2026-12-31 已落地并合并 dev（TM-11，PR #147，merge `10ff689`）**：新增 `backend/src/forge/main/auth_cache.py`，进程内 TTL 缓存（`time.monotonic` 时钟）覆盖两类查询——`get_current_admin` 的管理员身份（含 `roles` 关联）与 `role_permission_codes` 的「角色集合 → 权限码」映射。安全约束：只缓存「已确认存在且启用」的身份，账号不存在 / 已停用不入缓存且查库时即时作废，因此停用后不会存在 TTL 放行窗口；`update_admin_user` / `assign_roles` / `delete_admin_user` 提交后作废该管理员身份缓存，`create_role` / `update_role` / `delete_role` 提交后清空角色权限缓存，TTL（`AUTH_CACHE_TTL_SECONDS`，默认 300，`0` 关闭）仅作兜底。`super_admin` 通配与空角色集合仍短路、不查库不写缓存。实测：改角色后同 token 立即 403、停用后同 token 立即 401、角色加权限后同 token 立即生效、还原后立即失效。

### 6. C 端角色路由守卫

C 端当前只需登录态，无按角色区分页面的需求；未来若出现，再在 `middleware/auth.ts` 按 `store.user.role` 判定。

---

## 修复顺序建议

```
SECRET_KEY 部署核查 → Token 刷新（已完成）→ Cookie httpOnly（已完成）→ 网关层限流（已完成）→ 角色缓存
```

## 完成后清理

本清单 P0/P1 全部关闭后，删除本文件并在 `CHANGELOG.md` 记录。
