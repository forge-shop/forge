# Forge 待办总表（唯一真相）

> 最后核对日期：2026-12-26
> 基线提交：`dev` 最新 `b3192b4`（本次核对在派生分支 `fix/refund-currency-order-snapshot` 上进行，改动仅限 `docs/`）
> 核对方法：逐项对 `docs/` 下的 PLAN/TODO/TRACK 文档与当前代码、数据库、migration 交叉验证——
> 1. 代码检索（`Get-ChildItem -Recurse ... | Select-String`）确认能力是否真实存在，记录文件与行号；
> 2. `backend/migrations/versions/` 确认表结构是否已落库；
> 3. 运行中 `forge-postgres` 容器内 `\dt` / `select count(*)` 直接核对表与数据（如 i18n `content` 表 ar/de/fr 各 11 行）；
> 4. `git branch --no-merged dev`、`git ls-tree dev` 确认分支与提交是否已并入 dev。
>
> 收录规则：只收「经上述核对确认仍未实现 / 部分实现」的项。已被代码证明完成的事项一律不入表；因功能下线而取消的事项（如 DIY 页面装修第三阶段）不入表。

## 待办条目

| 编号 | 事项 | 优先级 | 模块 | 当前状态 | 证据位置 | 来源文档 |
|---|---|---|---|---|---|---|
| TM-01 | `SECRET_KEY` 生产环境强制注入 + 「使用默认密钥则启动失败」启动守卫 | P0 | 后端安全 / 配置 | **已完成（`810ea86`）** | `backend/src/forge/main/config.py` 新增 `verify_secret_key()`（生产环境空值 / 默认值 / 长度 <32 抛 `RuntimeError`）、`application.py` lifespan startup 首行调用；`docker/docker-compose.yml` 与 `k8s/templates/secrets.yaml` 由 `JWT_SECRET_KEY` 改为 `SECRET_KEY` 并补 `APP_ENV`；单测 `backend/tests/unit/main/test_secret_key_guard.py` 16 例通过 | `docs/AUTH-SECURITY-TODO.md` §P0-1 |
| TM-02 | Stripe 会话携带税费（`tax_amount` / `automatic_tax`） | P0 | 支付 / 税费 | 未实现 | `backend/src/forge/application/services/payment_stripe.py` 无 `tax_amount` / `automatic_tax` 命中；`docs/payment-stripe-integration.md` §7「税费」 | `docs/payment-stripe-integration.md` §7 |
| TM-03 | 支付 webhook 事件幂等（事件去重表） | P0 | 支付 / 幂等 | **已完成并合并 dev（PR #118，merge `2713a46`）** | 新增表 `payment_webhook_events`（migration `0056_payment_webhook_events`，唯一约束 `(channel, event_id)`）；`application/services/payment_webhook_idempotency.py` 实现 `claim_event`（`INSERT … ON CONFLICT DO UPDATE … RETURNING` 原子认领）、`mark_processed`、`mark_failed`、`payload_fingerprint` / `event_key`；`api/v1/webhooks.py` 验签后先认领并提交，重复投递返回 `duplicate=true`；`payment_gateway.py` 的 `WebhookEvent` 新增 `event_id`，Stripe / PayPal 渠道回填 `body.id`；DB 级实测首次认领 / 重复短路 / 终态不再认领 / failed 重投重试 全部符合预期 | `docs/payment-stripe-integration.md` §7 |
| TM-04 | 多币种汇率落单（下单按汇率换算 + 落库汇率快照） | P0 | 定价 / 支付 | **已合并（PR #120，merge `166a8aa`）** | 新增表 `currency_exchange_rates`（migration `0057_currency_exchange_rates`，唯一约束 `(base_currency, quote_currency)`）；`application/services/currency_service.py` 提供 `RateSnapshot` / `resolve_settlement`（严格，缺汇率抛 `EXCHANGE_RATE_MISSING`）/ `resolve_settlement_lenient`（只读回退基准币种 + `exchange_rate_missing` 标记）/ `convert_amount` / `convert_to_base` / 汇率 CRUD；C 端 `GET /api/v1/currencies` 返回 `baseCurrency`/`defaultCurrency`/`autoConvert` 与币种目录；Admin `GET|PUT|DELETE /api/admin/v1/currency-rates`（`PUT /settings` 改默认结算币种与 autoConvert，权限 `exchange_rate:view|manage`）；`api/v1/cart.py` 去掉 `CURRENCY="USD"` 硬编码，`GET /cart/items?currency=` 按币种换算；`OrderCreate.currency` 下单严格解析，订单落库 `currency`/`base_currency`/`exchange_rate`/`exchange_rate_source`/`exchange_rate_at`，订单行落库 `base_price`；支付会话金额与币种改用订单快照（不再硬编码 USD）；新增 `CURRENCY_UNSUPPORTED` 错误码 | 端点验证：USD identity=1、EUR 0.92（7.99→7.35 USD 单 15.98→14.70）、JPY 150 零小数（1199）、未配置 CHF 下单 400 `EXCHANGE_RATE_MISSING`、购物车 CHF 回退 USD + `exchange_rate_missing=true`、改汇率后历史订单快照不变、默认币种汇率删除 409、EUR 订单支付会话 `currency=EUR` | `docs/API-REFERENCE.md` §10 |
| TM-05 | Token refresh 机制（短效 access + 长效 refresh + 轮换） | P1 | 认证 / 会话 | **已完成并合并 dev（PR #121，merge `a870e7e`；门禁修复 `1a67d35` / `c4c5079`）** | 新增 `auth_refresh_tokens` 轮换台账（migration `0058_auth_refresh_tokens`，`jti` 唯一 + `revoked_at` / `replaced_by`）；`application/services/auth_session_service.py` 提供 `create_access_token`（30 分钟）/ `create_refresh_token`（7 天，含 `jti`）/ `issue_session` / `rotate_session` / `revoke_session` / `revoke_all_for_user`；`POST /api/v1/auth/refresh` 使用后轮换，旧 refresh 重放返回 401 并撤销整条会话族；`POST /api/v1/auth/logout` 撤销当前会话 | `docs/AUTH-SECURITY-TODO.md` §P1-3 |
| TM-06 | Cookie `httpOnly`（后端 `Set-Cookie` 或 BFF 代理方案） | P1 | 认证 / XSS 防护 | **已完成并合并 dev（PR #121，merge `a870e7e`）** | 后端 `api/v1/auth.py` 登录/注册/刷新直接下发 `Set-Cookie`：`forge_access`（`HttpOnly`，`Path=/`）、`forge_refresh`（`HttpOnly`，`Path=/api/v1/auth`，7 天）、`forge_session`（非 HttpOnly 标记位）；`get_current_user` 优先 `Authorization`，回落到 Cookie；Cookie 通道的写请求校验 `Origin` 同源（跨站 403）；Nuxt BFF 路由 `portal-web/app/server/api/v1/[...path].ts` 透传 Cookie，前端 `stores/auth.ts` 不再写入令牌 | `docs/AUTH-SECURITY-TODO.md` §P1-2 |
| TM-07 | 网关层限流（`limit_req` / `limit_conn`） | P1 | 网关 / 安全 | **已完成（`810ea86`）** | `gateway/nginx.conf` 新增 `forge_auth`（6r/m）、`forge_api`（30r/s）、`forge_conn` 三档，认证端点用精确 location 收紧；限流拒绝统一 429 + 与后端同构 JSON + `Retry-After`；实测 8 次登录 `401×5 → 429×3`，`products`/`admin` 200 不受影响；进程内限流保留为纵深防御 | `docs/AUTH-SECURITY-TODO.md` §P1-4、`docs/architecture-reverse-proxy-gateway.md` |
| TM-08 | RBAC 端到端权限矩阵测试与安全审计（Phase 5 / 阶段 4 验证） | P1 | 权限 / 测试 | **已完成，PR #128（`f87eb99` 修复 + `6a9c7e8` 用例 + `3eaa2c8` 文档）合并 dev** | 新增 `backend/tests/rbac/` 39 例：认证边界与令牌生命周期（未登录 / 伪造 / 过期 / 账号禁用 / 缺 `sub`）、四角色菜单可见性与角色隔离（含 `KNOWN_MENU_PERMISSION_DRIFT` 棘轮）、权限判定矩阵与越权拦截、`/auth/me` 权限载荷、`api/admin/v1` 全量路由 `require_permission` 静态审计；真实链路实测（后端 8002 直连 + 独立 E2E 账号）：未登录 401 `UNAUTHORIZED`、support/operator 访问 `/admin-users` 403 `FORBIDDEN`、禁用账号登录 403 `ACCOUNT_DISABLED`、伪造 JWT 401、超管改密后旧密码 401 / 新密码 200；审计同时发现并修复两处缺陷（共享 `meta["roles"]` 被 `pop` 导致跨请求菜单污染、多角色账号菜单只取首个角色）；质量门禁 `pytest 669 passed / 1 skipped`、`ruff`、`mypy` 全通过 | `docs/PLAN-RBAC-IMPLEMENTATION.md` Phase 5、`docs/EXECUTION-PLAN-RBAC.md` 阶段 4、`docs/IMPLEMENTATION-PLAN-RBAC.md` §4.1 |
| TM-09 | 宠物推荐接口从占位改为真实实现 | P1 | C 端 / 推荐 | **已完成，PR #139（基线 `ff2aac5`）** | `backend/src/forge/api/v1/pets.py` 的 `/pets/{pet_id}/recommendations` 改为调用 `recommend_for_pet()`，`limit` 校验 `1`–`20`（默认 `8`，越界 422）；`application/services/ai_chat_service.py` 新增 `recommend_for_pet()`，复用 `_catalog_snapshot`（新增 `status` 透传）+ `pick_recommendations` 同一套打分，只取 `status=active`，查询词由宠物画像（品种 / 品种备注 / 生命周期 / 物种 / 健康备注）合成；过敏源经 `PET_ALLERGY_ALIASES` 中英别名展开后**在打分前**按完整商品字段（名称 / 分类 / 标签 / 品种分组）过滤 catalog，物种严格隔离不跨物种凑数；返回条目与 AI 推荐同构（`product_id` / `product_name` / `confidence` / `reason` + 兼容字段）；单测 `backend/tests/unit/application/test_pet_recommendations.py` 18 例；端到端实测见 `docs/DEVELOPMENT-LOG.md` 2026-12-29 条目 | 代码核实；契约见 `docs/API-REFERENCE.md` §2.6 |
| TM-14 | 退款币种从硬编码 USD 改为订单快照币种 | P1 | 支付 / 多币种 | **已完成，PR #129 合并 dev（`f3e0e01` + `8c2b015` 用例格式化 + `1539b19` 文档同步，merge `9ed3da5`，CI 全绿）** | `PaymentChannel.refund` 协议新增必填 `currency`；`payment_gateway.normalize_refund_currency()` 统一 ISO-4217 校验（非法币种发起网络前抛 `CURRENCY_UNSUPPORTED`）；PayPal `amount.currency_code` 与 Stripe 金额换算/支持币种校验均改用订单币种；回归 `backend/tests/unit/application/test_payment_refund_currency.py` 15 例 | `docs/payment-stripe-integration.md` §9、`CHANGELOG.md` [Unreleased]·修复 |
| TM-10 | 前端按钮级权限码覆盖（`v-permission` 全量绑定） | P1 | 前端权限 | **已完成，PR #130 合并 dev（`fc2f49b` 代码 + `a1bb73d` 文档同步，merge `5e7665f`，CI 全绿：changes / security-scan / test-admin）** | `admin/src/plugins/permission.ts` 重构：`matchPermission()`（`'*'` 通配 + 多码任一命中 + 空白码过滤）、`usePermission()`（`{ permissions, ready, can }`）、`vPermission` 指令（字符串 / 数组）；修复权限异步就绪时序（未加载隐藏 → 就绪后重新求值，`unmounted` 释放 watcher）；`store/modules/auth` 新增 `permissionsLoaded`；`admin/src/views/**` 共 **112 处** `v-permission`、覆盖 20 个视图文件，手写 `permissions.includes(...)` 统一替换为 `usePermission()`；门禁 `pnpm typecheck` 通过、`eslint` 0 errors（10 个既有 warning）、`oxlint` 0 问题；纯函数用例 10/10 PASS（`temp/verify_permission.ts`）；Admin 镜像 `--no-cache` 重建 + `--force-recreate` 后 8080 正常 | `docs/EXECUTION-PLAN-RBAC.md` §3.2.2、`docs/IMPLEMENTATION-PLAN-RBAC.md` §2.2.3、`CHANGELOG.md` [Unreleased]·变更 |
| TM-11 | 角色查询 TTL 缓存（降低 `admin_users` 查询压力） | P2 | 权限 / 性能 | 未开始 | 仅 `backend/src/forge/main/config.py:53` 的 `lru_cache`，无角色查询 TTL 缓存 | `docs/AUTH-SECURITY-TODO.md` §P2-5 |
| TM-12 | 物流供应商 API 管理 + 自动取号（售后 Batch 3） | P2 | 履约 / 物流 | 未实施 | `backend/src/forge/api/admin/v1/orders.py:74` 的 `tracking_url` 仍为 `https://mock-track.example/`；无 provider/channel 表、无 `ShippingAdapter` 实现（migration 0037 为 `return_shipment`，与本项无关） | `docs/PLAN-AFTERSALES-LOGISTICS.md` Batch 3（问题 7）、`docs/PLAN-DUAL-FULFILLMENT.md` |
| TM-13 | 多语言页面 `hreflang` 备用链接 | P2 | SEO / i18n | 未实现 | `portal-web` 源码无 `hreflang`（仅 `node_modules` 命中） | `docs/I18N-CONTENT-BACKLOG.md` §3 |
| TM-15 | `portal-web` 依赖链 `domutils` 高危漏洞整链升级（ESM-only 迁移） | P2 | 工程质量 / 依赖 | **待决策（临时豁免中）** | `portal-web/pnpm-workspace.yaml` 已豁免 `GHSA-42h4-gpjh-8xhf` / `GHSA-67qx-9g9r-35qr`（影响 `>=2.8.0 <=4.0.2`，修复版 `>=4.0.3`）；`domutils@4.1.2` 为 ESM-only，而 `css-select@4 -> domutils@2` 构建链仍为 CJS，直接 override 会使 `require('domutils')` 失败，须随 `css-select@7` / `svgo` 整链升级后移除豁免 | `portal-web/pnpm-workspace.yaml`、PR #122（`ac6bc51`） |
| TM-16 | 按钮权限码与后端权限种子缺口（`content:manage` / `orders:manage` / `resources:manage`） | P1 | 权限 / 后端 | **已完成，PR #133 合并 dev（`05d9532` 代码 + 同批次 `docs(sync)` 文档提交，merge `9d345ec`，CI 全绿：changes / security-scan / test-backend）** | `backend/src/forge/main/rbac.py` 的 `ROLE_PERMISSIONS` 未定义这三个码（`content` 仅在 `MODULE_NAMES` 存在，`orders` 只有 view/detail/review/procure/logistics/refund/archive，`resources` 只有 view/upload），`seed_permissions()` 因而不会写入 `permissions` 表；但 `api/admin/v1/content.py`（7 处）、`orders.py` + `returns.py`（发货 / 取消 / 收货 / 退货裁决）、`resources.py`（9 处）实际以 `require_permission` 引用，导致非 `super_admin` 角色**无法被授予**上述能力，接口对运营 / 客服恒 403，Admin 对应按钮恒定隐藏；修复需补 `ROLE_PERMISSIONS` 动作项 + 新 migration 幂等插入并授权，随后重跑 `backend/tests/rbac/` 权限矩阵 | `backend/src/forge/main/rbac.py`、`backend/src/forge/api/admin/v1/{content,orders,returns,resources}.py`、`admin/src/views/**` 对应绑定；本次落地 `backend/migrations/versions/0059_admin_manage_permission_codes.py`、`backend/tests/rbac/{test_permission_enforcement,test_permission_payload,test_route_permission_audit}.py` |
| TM-17 | 写端点事务提交时机横向审计（写后读一致性） | P1 | 后端 / 数据一致性 | **已完成（PR #141 合并 dev）** | `backend/src/forge/api/v1/pets.py` 的 `create_pet` / `update_pet` / `delete_pet` 已改为返回响应前显式 `await db.commit()`（先取 `payload` 再提交再返回）；根因是仓储层只 `flush()`，`commit()` 由 `get_db` 依赖在响应发送之后执行，`POST /pets/` 201 后立即读详情 / 推荐同条件 5 轮中 3 轮 404；修复后 5/5 通过。auth 域同类形态（`GET /auth/me` 偶发 404 `USER_NOT_FOUND`）此前已修，见 `CHANGELOG.md` [Unreleased]·变更。其余域（cart / orders / returns / content / resources 及 `api/admin/v1` 各写端点）尚未按 §29 逐一对齐，需横向巡检 | `docs/DEV-RULES.md` §29、`docs/DEV-RULES-INDEX.md` |
| TM-18 | 角色名长度与 `admin_users.role` 列宽不匹配导致分配角色 500 | P2 | 数据校验 / 后端 | **已完成（分支 fix-tm18-role-name-length 待合并）** | `admin_users.role` 列为 `varchar(20)`，但 `api/admin/v1/admin_roles.py` 的 `RoleCreate` / `RoleUpdate` 对 `name` 无长度约束；创建超过 20 字符的角色名后，`POST /api/admin/v1/admin-users/` 或 `PUT /api/admin/v1/admin-users/{user_id}/roles` 引用该角色会触发 `asyncpg.StringDataRightTruncationError: value too long for type character varying(20)`，接口返回 500 而非 400。复现：建 `tm17-role-1798624396-5`（22 字符）→ 带该 `role_id` 建管理员 → 500；系统角色（`operator` / `support` / `admin` / `super_admin`）全部 200。修复方向二选一：① 端点层加 `name` 长度校验（`max_length=20`）返回 400；② migration 放宽 `admin_users.role` 至 `varchar(64)` 并同步角色名约束。修复落地：选方案 ② migration `0060_widen_admin_users_role` 放宽 `admin_users.role` 至 `varchar(64)`（覆盖 `roles.name` 50 + 余量，downgrade 用 `left(role,20)`），并叠加方案 ① `RoleCreate.name` 加 `max_length=50`、`display_name` 加 `max_length=100`，超长返 422；补单测 `tests/unit/api/test_admin_roles.py::TestRoleCreateNameLength`（5 例）；e2e 24 字符角色分配 5 轮 12/12 通过 | `backend/migrations/versions/0060_widen_admin_users_role.py`、`backend/src/forge/api/admin/v1/admin_roles.py`、`backend/src/forge/infrastructure/persistence/models.py`、`backend/tests/unit/api/test_admin_roles.py` |

## 优先级口径

- **P0**：安全红线或直接影响资金/数据正确性，上线前必须关闭。
- **P1**：影响安全纵深、可测试性或核心体验，建议下个迭代关闭。
- **P2**：性能优化、能力扩展与 SEO 完善，可迭代排期。

## 附：外部前提 / 阻塞项（非代码，需老板提供或决策）
| 编号 | 事项 | 现状 | 影响 |
|---|---|---|---|
| BL-01 | Stripe 生产/测试凭证（`sk_test_`/`sk_live_`、`whsec_`） | `docker/.env` 中 `STRIPE_SECRET_KEY`、`STRIPE_WEBHOOK_SECRET` 为空，`FORGE_PAYMENT_ENABLED_CHANNELS=paypal,mock`（stripe 未启用） | Stripe 渠道对 C 端保持关闭。TM-03 已完成代码级 + DB 级验证，真机重投递验证需补 `sk_test_` / `whsec_` 并把 `stripe` 加入启用渠道；TM-02 另需 Stripe Tax sandbox registration |
| BL-02 | PayPal Webhook ID | `docker/.env` 中 `PAYPAL_WEBHOOK_ID` 为空（`PAYPAL_MODE=sandbox`，client id/secret 已配置） | PayPal 异步通知无法验签，仅能靠前端回跳确认 |

## 附：待老板拍板的决策项（不属实现待办）

| 决策点 | 内容 | 现状 | 来源文档 |
|---|---|---|---|
| D3 | 退款方式一期范围：人工确认退款 + 凭证号，还是接网关自动原路退 | 一期代码为人工确认 + `credit_memo_no`，是否扩到自动退款待定 | `docs/PLAN-AFTERSALES-LOGISTICS.md` §10 |
| D4 | 物流轨迹服务选型：17TRACK / AfterShip / 暂不接 | 需第三方 API Key，与 TM-12 联动 | `docs/PLAN-AFTERSALES-LOGISTICS.md` §10 |

## 已核实完成、不再计入待办的事项（防重复认领）

| 事项 | 核实结论 | 证据位置 |
|---|---|---|
| TM-05 Token refresh 轮换 | 已完成并合并 dev | migration `0058_auth_refresh_tokens`；`application/services/auth_session_service.py`；`POST /api/v1/auth/refresh` 轮换、旧 refresh 重放 401 并撤销会话族；合并提交 `a870e7e`（PR #121） |
| TM-06 Cookie `httpOnly` + BFF 透传 | 已完成并合并 dev | `api/v1/auth.py` 下发 `forge_access` / `forge_refresh` / `forge_session`；`portal-web/app/server/api/v1/[...path].ts`；合并提交 `a870e7e`（PR #121） |
| 下单税费写入订单 | 已完成 | `api/v1/cart.py:138` 计算 `tax_amount`；`infrastructure/persistence/repositories/order_repo.py:720-728` 写入 `order.tax` / `tax_rate` / `tax_name` / `tax_inclusive`；`models.py:717-722` 对应列（`order_repo.py:381` 的 `Decimal("0")` 属退款拆分上下文，不是下单缺口） |
| 遗留分支清理 | 已完成 | `git branch --no-merged dev` 仅剩 `main` |
| i18n 三语内容录入（11 页 × ar/de/fr） | 已完成 | `content` 表 en/zh/ar/de/fr 各 11 行，合计 55 行，`max(updated_at)=2026-11-07 16:37:32` |
| Stripe 渠道主体接入 | 已完成并合入 dev | `application/services/payment_stripe.py`、`migrations/versions/0049_payment_channels.py`、`tests/unit/application/test_payment_stripe.py` |
| 双履约模式（自营/代发） | 已完成 | `migrations/versions/0034_products_fulfillment_mode.py`、`0035_order_refund_line_procure.py`；`products.fulfillment_mode`、`order_items` 履约快照字段 |
| 客户管理（代建/冻结/重置/删除保护） | 已完成 | `migrations/versions/0031_users_add_phone.py`；`api/admin/v1/users.py`（`require_permission` × 7）；`admin/src/views/users` |
| 图片保护 P0–P4 | 已完成 | `gateway/nginx.conf:82-108` referer 防盗链；`resources.py:280-292` 水印、`:905` pHash 检索、`:969` `/forensics/verify`；`minio_proxy.py:48-54` 签名 URL |
| 售后 Batch 1 / Batch 2（退货退款通道） | 已完成 | `api/v1/returns.py`、`api/admin/v1/returns.py`、`return_repo.py`、`0036_return_requests.py`、`0037_return_shipment.py`、`main/scheduler.py:88` `daily_return_expire` |
| 反向代理网关主体 | 已完成 | `gateway/nginx.conf`、`admin/nginx.conf` |
| RBAC Phase 1–3（后端权限码 + 前端指令与页面） | 已完成 | `main/rbac.py`；`api/admin/v1` 下 `require_permission` × 191；`admin/src/utils/permission.ts`；`admin/src/views/admin-users`、`views/roles` |
| 管理端登录冻结问题 | 已修复并归档 | `docs/TRACK-admin-login-freeze.md`（修复提交 `d15c7de`，已在 `dev`） |
| DIY 页面装修第一阶段/第二阶段 | 已完成（随后功能重构下线） | `migrations/versions/0010_drop_diy_tables.py`、提交 `527f210`；第三阶段三项随下线取消，不入待办 |
