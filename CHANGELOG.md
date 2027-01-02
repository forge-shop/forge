# Changelog

本项目的所有重要变更记录于此文件。

格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

### 新增

**物流渠道可插拔架构（TM-12，分支 `feature/tm12-shipping-providers`）**
- 新增物流领域包 `backend/src/forge/application/services/shipping/`：`contracts.py`（`ShippingProvider` 抽象 + `ProviderSpec` / `ShippingCapabilities` / `TrackingSnapshot` 等契约）、`status.py`（`CanonicalStatus` 11 值归一状态与单调不回退的 `should_apply`）、`registry.py`（`pkgutil` 自动发现，`providers/` 下丢一个文件即完成注册）、`service.py`（渠道链降级、快照落库、回调处理、探活与配额快照）
- 内置适配器：`providers/manual.py`（人工单号 + 轨迹链接模板，零外部依赖、零费用）与 `providers/track17.py`（17TRACK v2.4：`/register` 批量上限 40、`/gettrackinfo` 免费缓存优先、`/getRealTimeTrackInfo` 仅在显式刷新时以 `cacheLevel=0` 调用、进程内 2.8 req/s 限流、webhook 以 `sha256(raw_body + "/" + api_key)` 常量时间验签）
- 新增 `shipping_providers` 表（`code` 唯一、启停、优先级、凭证 Fernet 密文、探活与配额快照）与 `shipment_events` 表（`(provider_code, dedupe_key)` 唯一约束，回调重放幂等）；`shipments` 扩 `provider_code` / `carrier_code` / `canonical_status` / `last_tracked_at`；migration `0061_tm12_shipping_providers` 幂等写入 `manual`（启用，priority 10）与 `track17`（停用，priority 20）两条种子
- 新增 Admin 渠道管理接口 `GET|POST /api/admin/v1/shipping-providers`、`PATCH|DELETE /api/admin/v1/shipping-providers/{code}`、`POST /api/admin/v1/shipping-providers/{code}/probe`（读 `shipments:view`、写 `shipments:manage`）：配置字段由适配器 `spec.fields` 动态下发，凭证只回显 `is_set` 与脱敏值，任何响应与日志不含明文
- 新增运单轨迹接口 `POST /api/admin/v1/shipments/{id}/track`（渠道不可用时返回 `degraded` 而非 500）与渠道回调入口 `POST /api/shipping-webhooks/{provider_code}`（独立前缀，避开既有 `/api/v1/webhooks/{channel}` 的路由抢占）
- 发货链路去 mock：`backend/src/forge/api/admin/v1/orders.py` 的 `tracking_url` 不再返回 `https://mock-track.example/`，改由渠道 `config.tracking_url_template` 渲染（`{tracking_number}` / `{carrier}` 占位符），未配置时留空；包裹支持 `provider_code` 显式指定渠道，缺省取声明 `register` 能力的最高优先级渠道
- Admin 前端新增 `admin/src/views/shipping-providers/index.vue`（渠道列表、启停、优先级、探活、配额告警、按 `spec.fields` 动态渲染配置表单），运单列表新增"轨迹状态 / 物流渠道 / 刷新轨迹"，路由与多语言词条按 `gen-route` 口径同步（手写 `elegant-router.d.ts` / `transform.ts` 映射保持与生成物一致）

**认证安全加固**
- 登录接口新增限流与失败锁定（`backend/src/forge/api/rate_limit.py`）：C 端 5 次/分钟/IP + 10 次失败锁 30 分钟，admin 端 5 次/分钟/IP + 5 次失败锁 30 分钟，超限统一返回 `RATE_LIMITED`
- `GET /api/v1/auth/me` 返回 `role`，前端不再将角色硬编码为空串
- C 端 Cookie 增加 `secure` 标记（生产 HTTPS 环境生效）

**密钥守卫与网关限流（TM-01 / TM-07，提交 `810ea86`）**
- `SECRET_KEY` 生产启动守卫：`backend/src/forge/main/config.py` 新增 `app_env` / `is_production` / `verify_secret_key()`，生产环境遇空值、仓库默认值或长度 < 32 直接抛 `RuntimeError` 并提示 `openssl rand -hex 32`；`application.py` 的 `lifespan()` startup 首行调用，非生产仅告警
- 网关层限流：`gateway/nginx.conf` 新增 `forge_auth`（6r/m）、`forge_api`（30r/s）两档 `limit_req` 与 `forge_conn` 单 IP 并发限制；登录、注册、后台登录使用精确 location 收紧；拒绝统一 429 + 与后端 `RATE_LIMITED` 同构 JSON + `Retry-After: 60`
- 新增单测 `backend/tests/unit/main/test_secret_key_guard.py`（16 例：强密钥放行、默认/空/短密钥拒绝、`APP_ENV` 别名、非生产仅告警）

**支付 Webhook 事件幂等（TM-03）**
- 新增事件台账表 `payment_webhook_events`（migration `0056_payment_webhook_events`）：`(channel, event_id)` 唯一约束，记录 `status`（`processing` / `processed` / `failed`）、`attempts`、`payload_hash`、`order_id`、`last_error`，并建 `(status, received_at)`、`order_id` 索引
- 新增 `backend/src/forge/application/services/payment_webhook_idempotency.py`：`claim_event()` 用 PostgreSQL `INSERT … ON CONFLICT (channel, event_id) DO UPDATE … WHERE status='failed' OR (status='processing' AND received_at < now()-5min) RETURNING id` 原子认领，`mark_processed()` / `mark_failed()` 维护终态，`payload_fingerprint()` / `event_key()` 为无事件 ID 的渠道提供 SHA-256 兜底键
- `backend/src/forge/api/v1/webhooks.py` 改为验签 → 认领并提交 → 执行业务 → 标记终态；重复投递在认领阶段短路返回 `duplicate=true`，业务异常时回滚业务变更后落 `failed` 并对外抛错，让渠道按自身策略重投
- `WebhookEvent` 新增 `event_id` 字段，Stripe（`body.id` / `evt_…`）与 PayPal（`body.id`）渠道适配器回填，`handle_webhook` 签名与既有调用方保持兼容

**多币种汇率落单（TM-04）**
- 新增 `currency_exchange_rates` 汇率台账表（`(base_currency, quote_currency)` 唯一约束，`rate` 为 numeric(20,10)，含 `source`/`fetched_at`）；migration `0057_currency_exchange_rates`
- 新增 `backend/src/forge/application/services/currency_service.py`：`RateSnapshot`、`normalize_currency`、`decimals_for`（零/三位小数币种）、`quantize_amount`、`convert_amount`/`convert_to_base`、严格 `resolve_settlement`（缺汇率抛 `EXCHANGE_RATE_MISSING`）与只读宽松 `resolve_settlement_lenient`（回退基准币种并返回 `rate_missing`）、币种设置与汇率 CRUD
- C 端新增 `GET /api/v1/currencies`：返回 `baseCurrency`/`defaultCurrency`/`autoConvert` 与币种目录（含 `decimals`、汇率来源）
- Admin 新增 `GET|PUT|DELETE /api/admin/v1/currency-rates` 与 `PUT /api/admin/v1/currency-rates/settings`，权限 `exchange_rate:view` / `exchange_rate:manage`；删除默认结算币种的汇率返回 409 `CONFLICT`
- 订单落库汇率快照：`orders.currency`/`base_currency`/`exchange_rate`/`exchange_rate_source`/`exchange_rate_at`，`order_items.base_price`；`OrderCreate` 新增 ISO-3 `currency`

**宠物推荐真实实现（TM-09）**
- `GET /api/v1/pets/{pet_id}/recommendations` 从占位 `{"items": []}` 改为真实推荐：`backend/src/forge/api/v1/pets.py` 调用 `recommend_for_pet()`，`limit` 校验 `1`–`20`（默认 `8`，越界 422）
- `backend/src/forge/application/services/ai_chat_service.py` 新增 `recommend_for_pet()`：复用 `_catalog_snapshot` + `pick_recommendations` 同一套打分逻辑，只取 `status=active` 商品，查询词由宠物画像（`breed` / `breed_custom` / `lifecycle` / 物种 / `health_notes`）合成
- 过敏源硬排除：`PET_ALLERGY_ALIASES` 中英别名展开后，在打分前按完整商品字段（名称 / 分类 / 标签 / 品种分组）过滤 catalog，命中即整条剔除；过滤后为空直接返回空数组，不回落热销（安全优先）。过滤位置必须在 `pick_recommendations` 之前——该函数输出已裁成前端契约字段，放到其后只能命中商品名
- 物种隔离：`target_species` 不符的商品不参与打分，无匹配时回落「同物种 + 热销」，不跨物种凑数
- 返回条目与 AI 对话推荐的 `recommendations` 同构：`product_id` / `product_name` / `confidence` / `reason` 为前端契约字段，`id` / `name` / `price` / `image` / `slug` 为兼容旧字段
- 新增单测 `backend/tests/unit/application/test_pet_recommendations.py`（18 例：上架过滤、物种隔离、中英过敏别名排除、仅标签声明过敏原的排除、`limit` 边界、空目录 / `None` 退化、返回字段契约、纯函数展开）

**多语言 SEO：hreflang 备用链接（TM-13）**
- 新增 `portal-web/app/utils/localeAlternates.ts`：纯函数 `normalizeLocaleCodes()` / `toAbsoluteUrl()` / `buildLocaleAlternates()`，按站点**生效**语言裁出 `<link rel="alternate" hreflang>` 列表，默认语言追加 `x-default`；单语站点不输出、同 URL 去重、语言路径缺失时跳过
- 新增 `portal-web/app/composables/useLocaleAlternates.ts`：组合 `useSiteProfile().activeLocales`（`site_profiles.config.i18n` 派生）+ `useSwitchLocalePath()`（带语言前缀的当前页路径）+ `useRequestURL().origin`（网关透传 `Host` / `X-Forwarded-Proto`）；`/admin` 前缀不输出
- `portal-web/app/app.vue` 以 getter 形式 `useHead` 注入 alternates，与 `htmlAttrs` 同一模式，切换语言或跳转页面自动重算
- 未采用 `useLocaleHead`：该 helper 按构建期 5 语全集输出，无法感知运行期生效语言，会把被 `portal-web/app/middleware/locale-guard.global.ts` 302 拦截的前缀写进 hreflang（软 404 / 重复内容）
- 新增单测 `portal-web/tests/utils/localeAlternates.test.ts`（13 例：语言码归一化、绝对 URL 拼接、单语不输出、生效语言裁剪、路径缺失跳过、`x-default` 归属、URL 去重、`origin` 缺失兜底）

### 变更

**认证缓存（TM-11）**
- 新增 `backend/src/forge/main/auth_cache.py`：进程内 TTL 缓存（`time.monotonic` 时钟，避免系统时间回拨导致条目长期不过期），缓存两类数据——「已确认存在且启用」的管理员身份（`admin:` + 邮箱小写归一键）与「角色集合 → 权限码」映射（`roles:` + 角色名去空去重排序键）
- 安全约束：只缓存肯定结果，账号不存在 / 已停用不入缓存；`get_current_admin` 查库后发现不存在或已停用时即时作废该键，避免停用后 TTL 窗口内继续放行
- `backend/src/forge/main/config.py` 新增 `AUTH_CACHE_TTL_SECONDS`（默认 `300`，配 `0` 关闭缓存，便于排障对照）；后端当前为 uvicorn 单进程，进程内缓存足够，多 worker 需换共享存储或事件广播（已在模块 docstring 标注）
- `get_current_admin` 命中缓存直接返回 claims，跳过 `admin_users`（含 `roles` 关联）查询；`role_permission_codes` 命中缓存跳过 `roles` + `permissions` 查询，`super_admin` 通配与空角色集合仍短路、不查库不写缓存
- 写端点显式失效：`update_admin_user` / `assign_roles` / `delete_admin_user` 在 `await db.commit()` 后作废该管理员身份缓存；`create_role` / `update_role` / `delete_role` 提交后清空角色权限缓存；TTL 仅作兜底
- 缓存读写均返回深拷贝（claims 内含 `roles` 列表、权限码为 `set`），调用方改动不会污染缓存本体
- 新增单测 `backend/tests/unit/main/test_auth_cache.py` 10 例（TTL 关闭 / 过期 / 大小写归一 / 深拷贝隔离 / 按键失效 / 键归一 / 命中不查库 / 停用拒绝 / 通配与空角色短路）；`backend/tests/rbac/conftest.py` 的 client 工厂增加缓存清空，隔离进程内全局状态

**Admin 按钮级权限码覆盖（TM-10）**
- `admin/src/plugins/permission.ts` 重构为前端权限核心：新增 `PermissionCode` 类型、纯函数 `matchPermission()`（`'*'` 全通配 + 多码任一命中 + 空白码过滤）、组合式 `usePermission()`（返回 `{ permissions, ready, can }`），`vPermission` 指令支持字符串 / 数组绑定，`setupPermissionDirective()` 统一注册
- 修复权限加载时序缺陷：原指令仅在 `mounted` 时读取 `userInfo.permissions`，登录后权限异步就绪时首帧会误隐藏或误显示受控按钮；改为「未加载先隐藏 + 权限就绪后重新求值」，`watch` 在 `permissionsLoaded` 变化时二次判定并在 `unmounted` 释放
- `admin/src/store/modules/auth/index.ts` 新增 `permissionsLoaded` 状态，区分「权限未加载」与「确实无权限」，`usePermission().can()` 在未加载时放行、加载后按码判定
- 全量绑定写操作按钮：`admin/src/views/**` 共 112 处 `v-permission`、覆盖 20 个视图文件（新增 / 编辑 / 删除 / 批量操作 / 导出 / 审核 / 发布 / 上传 / 归档 / 退款 / 发货 / 配置保存），历史手写 `userInfo.permissions.includes(...)` 判断统一替换为 `usePermission()`；`site-config/modules/PropertyPanel.vue` 保存按钮绑定 `site_config:manage`

**认证 Cookie 化与 Token 刷新（TM-05 / TM-06）**
- 新增 refresh 轮换台账 `auth_refresh_tokens`（migration `0058_auth_refresh_tokens`）：`jti` 唯一约束，`revoked_at` 标记轮换 / 登出，`replaced_by` 串联会话族，不落令牌原文
- 新增 `backend/src/forge/application/services/auth_session_service.py`：`create_access_token`（30 分钟）、`create_refresh_token`（7 天，含 `jti`）、`issue_session`、`rotate_session`、`revoke_session`、`revoke_all_for_user`
- 新增 `POST /api/v1/auth/refresh`：原子轮换 access + refresh；旧 refresh 再次使用判定为重放，返回 401 并撤销该用户全部会话
- 登录 / 注册 / 刷新改为后端下发 `Set-Cookie`：`forge_access`、`forge_refresh` 均 `HttpOnly`（`forge_refresh` 限 `Path=/api/v1/auth`），`forge_session` 为非 HttpOnly 登录标记；生产环境自动 `Secure`
- 响应体不再返回 `access_token` / `refresh_token`；`get_current_user` 优先 `Authorization`，回落到 Cookie，Cookie 通道写请求校验 `Origin` 同源
- 新增单测 `backend/tests/unit/api/test_auth_cookie_refresh.py`
- C 端登录 / 注册 / 刷新响应体改为 `{user, user_id, expires_in}`，前端 JS 不再持有凭证
- 修复写事务提交时机：登录 / 注册 / 刷新 / 登出的会话变更改为在端点内显式 `await db.commit()`，此前依赖 `get_db` 在响应后提交，导致紧随的 `GET /auth/me` 偶发 404 `USER_NOT_FOUND`、refresh 轮换结果可能不落地
- portal-web：新增同源 BFF 路由 `app/server/api/v1/[...path].ts` 透传 Cookie；`stores/auth.ts` 移除 `forge_token` 写入；`useApi.ts` / `useAdminApi.ts` 不再注入 `Authorization`

**GitOps 发布基线**
- 部署环境变量键名修正：`docker/docker-compose.yml`、`k8s/templates/secrets.yaml` 由 `JWT_SECRET_KEY` 改为后端实际读取的 `SECRET_KEY`（原键名不会被子进程读取，等同未注入）；`k8s/templates/configmap.yaml`、`k8s/values.yaml` 新增 `APP_ENV`，集群默认 `production`，未注入强密钥时启动失败
- chart 版本升至 `0.1.1`，默认镜像仓库切换为 `registry.mayflai.dpdns.org/forge`，并在 values 中标注镜像 tag 不可变约束（`sha-<7>` 或 `vX.Y.Z`）
- 修复 `k8s/templates/ingress/ingress.yaml` 中 `hosts[0]` 非法索引导致的渲染失败
- 修复 admin 与 portal-web deployment 模板中 `toYaml(index)` 缺括号导致的渲染失败
- DEV-RULES：§15.1 镜像 tag 规范改为 `sha-<7>`；新增 §15.5 GitOps 发布链路与 §16.2 Kubernetes 环境基线；§14.3 回滚流程改为 `forge-ops git revert`，namespace 统一为 `forge-eu` / `forge-na`

**认证与前端**
- portal-web 移除 `/admin` 占位守卫分支（管理端为独立应用，portal-web 不承载该路径）
- `docs/AUTH-SECURITY-TODO.md` 按真实代码复核重写：标记已完成项，剩余缺口收敛为 SECRET_KEY 部署核查、Token 刷新、Cookie httpOnly（BFF 评估）、网关层限流

**文档体系（docs/TODO-MASTER.md 建立）**
- 新增 `docs/TODO-MASTER.md` 作为唯一真相待办总表，登记 13 项真实待办（TM-01…TM-13）、2 项外部阻塞（BL-01/02）、2 项待决策（D3/D4），并单列"已核实完成"清单防止重复认领
- 按代码级核实结论更新 14 份历史文档状态：`PLAN-DUAL-FULFILLMENT.md`、`PLAN-CUSTOMER-MGMT.md`、`IMAGE-PROTECTION-PLAN.md`、`architecture-reverse-proxy-gateway.md`、`EXECUTION-PLAN-RBAC.md`、`PLAN-RBAC-IMPLEMENTATION.md`、`IMPLEMENTATION-PLAN-RBAC.md`、`PLAN-AFTERSALES-LOGISTICS.md`、`I18N-CONTENT-BACKLOG.md`、`PLAN-DIY-PAGE-DECORATION.md`、`TRACK-admin-login-freeze.md`、`payment-stripe-integration.md`、`AUTH-SECURITY-TODO.md`、`DEVELOPMENT-LOG.md`；已实现项转为历史记录，不删除正文
- DEV-RULES 新增 §26「文档 · 待办 · CHANGELOG 自动同步」：合入稳定分支或阶段性完工须在同一次任务内同步 CHANGELOG / TODO-MASTER / 受影响设计文档 / API-REFERENCE，未完成项强制写入子项进度、已完成清单、未完成清单、阻塞分类与后续规划；同步提交独立为 `docs(sync): ...`；同步更新 `docs/DEV-RULES-INDEX.md` 红线清单与任务映射

- `backend/src/forge/api/v1/cart.py` 移除 `CURRENCY = "USD"` 硬编码，`GET /cart/items` 支持 `currency` 查询参数并按汇率换算，缺汇率时只读回退基准币种并标记 `exchange_rate_missing`
- 下单不再硬编码 USD：金额按订单币种汇率换算后落库，支付会话金额/币种取自订单快照

### 验证
- `helm lint k8s` 通过；`helm template` 在 traefik IngressRoute、nginx Ingress、关闭 ingress 三种场景均渲染成功（helm v3.16.4）

- TM-04 端到端验证：USD identity、EUR 0.92、JPY 150（零小数）、未配置 CHF 下单 400、购物车回退、历史订单快照不受汇率变更影响、默认币种汇率删除 409、EUR 订单支付会话 `currency=EUR`；全量 `pytest tests/` 441 passed（覆盖率 52.54%），`ruff check`/`ruff format --check` 通过

### 测试

- TM-10 权限匹配器用例（`temp/verify_permission.ts`，esbuild 打包 + node 直跑真实源码，`vue` / auth store 以测试替身注入）：空绑定不限权、超管 `'*'` 全通配、单码命中 / 未命中、多码任一命中 / 全不命中、权限未加载全拒绝、空白码过滤、大小写敏感共 10 例，10/10 PASS；`admin` 无单测框架（无 vitest 配置与既有 spec），故以纯函数直跑 + typecheck + eslint + 真实链路验证替代
- 界面层对比验证（真实浏览器 + 真实 Admin 镜像）：`support` 账号在订单页看不到「批量归档 / 归档」，资源管理、管理员账号、客户页对应写按钮全部不渲染且页面被路由守卫重定向；`super_admin` 同页面按钮全部可见；`support` 保留「导出 CSV / 待采购清单」属设计如此（前端本地生成 CSV，数据源仅需 `orders:view`）
- 新增 `backend/tests/unit/api/test_auth_rate_limit.py` 覆盖滑动窗口、失败锁定与 429 行为；`tests/conftest.py` 增加限流状态自动隔离
- 新增 `backend/tests/unit/application/test_payment_webhook_idempotency.py`（10 例）：指纹稳定性、事件键兜底与截断、`ON CONFLICT … RETURNING` SQL 形态、重复投递短路、`processed`/`failed` 状态迁移、Stripe 事件 ID 提取与路由编排异常路径

- 新增 `backend/tests/unit/application/test_currency_service.py`（24 例）：币种校验、小数位、四舍五入、换算/反算、严格与宽松结算币种解析

- 新增 `backend/tests/rbac/`（39 例，TM-08）：`test_auth_boundaries.py` 认证边界与令牌生命周期（未登录、伪造/过期令牌、账号禁用、缺 sub）；`test_menu_visibility.py` 四角色菜单可见性与角色隔离，含 `KNOWN_MENU_PERMISSION_DRIFT` 棘轮约束；`test_permission_enforcement.py` 权限判定矩阵与越权拦截；`test_permission_payload.py` `/auth/me` 权限载荷与前端判定数据源；`test_route_permission_audit.py` 静态扫描 `api/admin/v1` 全量路由的 `require_permission` 绑定；`route_matrix.py` 为扫描器，`rbac_support.py` 提供测试替身与账号工厂

### 修复

**依赖审计：`portal-web` 高危依赖升级（恢复 dev CI）**
- `portal-web/pnpm-workspace.yaml` 的 overrides 由 `ws 8.23.0` → `8.23.4`、`js-yaml 4.3.2` → `4.3.3`，覆盖上游新发布的 4 条 `ws` high（`GHSA-rx28-c24h-x234` / `GHSA-w7p6-25gg-jppr` / `GHSA-8862-65x6-997w` / `GHSA-25qv-j4h4-x525`）与 1 条 `js-yaml` high（`GHSA-2xrw-5p2q-h55j`）；引入路径分别为 `nuxt>@nuxt/devtools>ws` 与 `nuxt>@nuxt/vite-builder>vite-plugin-checker>eslint>@eslint/eslintrc>js-yaml`
- 重新解析并更新 `portal-web/pnpm-lock.yaml`（`pnpm install --lockfile-only`，`lockfileVersion` 仍为 `9.0`）
- 效果：`pnpm audit --prod --audit-level=high` 由 `exit 1`（5 条 high 未豁免）降为 `exit 0`（剩余 4 条 high / 2 条 critical 均命中既有 `auditConfig.ignoreGhsas`）
- 背景：PR #144（TM-13）、PR #145 合并后 dev push CI 连续两次在 `test-frontend` 的 `Run dependency audit` 失败，同批次 `test-admin` / `test-backend` 均通过

**角色名校验与列宽对齐（TM-18）**
- `admin_users.role` 列由 `VARCHAR(20)` 放宽到 `VARCHAR(64)`（migration `0060_widen_admin_users_role`）：`assign_roles` 会把首个角色名回写该列，原列宽小于 `roles.name` 的 `VARCHAR(50)`，角色名 21~50 字符分配给管理员时触发 `StringDataRightTruncationError: value too long for type character varying(20)` 返回 500；`downgrade` 用 `left(role, 20)` 收窄，库内已有长值时也可安全降级
- `api/admin/v1/admin_roles.py` 的 `RoleCreate` 增加 `Field(min_length=1, max_length=50)`（`name`）与 `Field(min_length=1, max_length=100)`（`display_name`），与 `roles` 表列宽对齐，超长在请求校验阶段返回 422
- `ORMModel.ORMAdminUser.role` 列声明由 `String(20)` 改为 `String(64)`，与 migration 保持一致
- 新增单测 `backend/tests/unit/api/test_admin_roles.py::TestRoleCreateNameLength`（5 例：51 字符 422、50 字符通过、`display_name` 超长 422、空名 422、ORM 列宽覆盖 `roles.name`）
- 端到端验证：24 字符角色创建 → 分配给管理员 → 立即读，连续 5 轮共 12 项断言全部通过；同一事务内把列改回 `varchar(20)` 再写 24 字符必然报 `value too long`，判定稳定复现

**写后读一致性（TM-17，PR #141）**
- `api/admin/v1` 六个文件的 17 个写端点在返回响应前显式 `await db.commit()`：`admin_roles`（create/update/delete）、`admin_users`（create/update/assign_roles/delete）、`auth.login`、`orders`（archive/unarchive/archive_order）、`returns`（archive/unarchive/archive_return）、`shipments`（archive/unarchive/archive_shipment）；顺序统一为「先取 `payload` → `await db.commit()` → `return payload`」，避免 `expire_on_commit` 后读 ORM 属性触发懒加载
- 横向审计覆盖 `api/` 下全部 139 个写端点：`api/v1` 全域已合规；`admin/v1/ai_config.py`、`admin/v1/supplier_sources.py`、`api/v1/ai.py` 由 service 层提交（`_save_store()` / `supplier_source_service` / `ai_chat_service`），端点内不重复 `commit()`
- 修复前实测：角色 create/update/delete 各 0/5 命中，订单/退货/运单归档 3/5、取消归档 1/5~3/5；修复后 13 个用例各 5 轮全部通过（65/65）
- 顺带登记缺陷：`admin_users.role` 列 `varchar(20)`，而 `create_role` 未限制角色 `name` 长度，角色名超过 20 字符后分配给管理员账号会返回 500（`StringDataRightTruncationError`）而非 400，登记 `docs/TODO-MASTER.md` TM-18
- 横向复核（2027-01-01，TM-17 复核）：AST 重扫 `backend/src/forge/api/` 全部 139 个写端点，117 个在端点内显式 `await db.commit()`；其余 22 个逐项归类为 service 层提交（`ai_config_service._save_store()` L414、`supplier_source_service` L198/L243、`ai_chat_service` L790/L831/L861/L902、`resources.register_external_url` L454、`site_config._upsert_active_config` L61）、纯只读（`payment_config.test_channel`、`resources.check-names` / `search-similar` / `forensics/verify`、`tax_config.preview_tax`）或无库写入（`site_config.upload-image` 仅对象存储），无未覆盖端点
- 此前未实测域补测（真实链路后端 8002，每类连续 5 轮，写响应与读请求之间不插入其他请求）：C 端购物车 create / update / delete 15/15（`POST` 后立即读命中、`PUT` 后立即读见新数量、`DELETE 204` 后立即读不可见），admin 内容 create / patch / delete 15/15（`201` 后立即读命中、`PATCH` 后立即读见新标题、`DELETE 204` 后立即读 `404`），admin 外部资源登记 create / delete 10/10；测试账号与内容 / 资源记录用后即删，残留核对为 0
- 合并与回归（2027-01-01）：文档同步 PR #149 合并 dev（merge `02b43af`，docs-only；PR CI `changes` / `aigc-guard` / `security-scan` pass）；合并后 dev push CI run `53131874350` 的 `test-frontend` 失败，根因 `portal-web/tests/pages/admin/index.test.ts` 的 `renders current date` 断言硬编码 `/2026年/`（时间炸弹，跨年必红），与业务代码无关；修复 PR #150 改为按运行时年份 + `\d{4}年\d{1,2}月\d{1,2}日 星期[一二三四五六日]` 格式校验（merge `363c4e0`），dev push CI run `53142098674` 全绿（`changes` / `security-scan` / `aigc-guard` / `test-backend` / `test-admin` / `test-frontend` 均 success）

**Admin 菜单权限（TM-08）**
- `_filter_routes_by_roles` 浅拷贝路由节点后直接 `pop` 共享的 `meta["roles"]`，污染模块级 `AUTH_ROUTE_TREE`，后续请求按首个请求者的角色过滤，存在跨请求越权菜单泄露；改为复制 `meta` 到 `meta_copy` 后从副本移除
- `GET /api/admin/v1/route/getUserRoutes` 仅取 `admin["role"]`（多角色时为首个角色），多角色账号接口已放行但菜单无入口；改为按 `admin["roles"]` 角色并集过滤

**CI**
- 依赖审计登记 orjson 4 个存量漏洞忽略（PYSEC-2026-4403/4404/4405/4406）：影响至 3.13.0 且上游无修复版本，经 langgraph-sdk / langsmith 传递引入，与本次认证改动无关但阻塞 `test-backend`
- `test-frontend` 依赖审计 `node-forge` 提升至 `1.6.0`（GHSA-q5xr-2c22-5qfr 影响 `<=1.4.5`、GHSA-9qhm-wq3j-j774 影响 `>=1.4.3 <1.5.0`）：`portal-web/pnpm-workspace.yaml` 的 `overrides` 由 `1.4.1` 改为 `1.6.0` 并刷新 `portal-web/pnpm-lock.yaml`，`pnpm` 按 supply-chain 策略追加 `minimumReleaseAgeExclude: [node-forge@1.6.0]`；`pnpm audit --prod --audit-level=high` 退出码 0，剩余 4 high / 2 critical 均为 `auditConfig.ignoreGhsas` 已登记的上游未修复项

- `test-frontend` 依赖审计 `tar` 提升至 `8.2.3`（GHSA-q6pp-gp3x-fc7h 影响 `>=8.0.0 <=8.1.3`、GHSA-qxp6-2fh7-hvwj 影响 `>=8.0.0 <=8.1.4`，修复版分别 `>=8.1.4` 与 `>=8.1.5`）：`portal-web/pnpm-workspace.yaml` 的 `overrides` 由 `8.0.2` 改为 `8.2.3` 并刷新 `portal-web/pnpm-lock.yaml`；`tar` 经 `nuxt > @nuxt/nitro-server > nitropack > @vercel/nft > @mapbox/node-pre-gyp > tar` 传递引入（`@mapbox/node-pre-gyp@2.0.3` 声明 `tar ^7.4.0`，由 override 统一提升），`pnpm audit --prod --audit-level=high` 退出码 0，剩余 4 high / 2 critical 均为 `auditConfig.ignoreGhsas` 已登记的上游未修复项

**支付**
- `currency_service.delete_rate` 误用不存在的 `ErrorCode.CONFLICT_ERROR`，改为 `ErrorCode.CONFLICT`

**退款币种（TM-14）**
- `PaymentChannel.refund` 协议新增必填 `currency` 参数，退款币种改由订单快照决定，杜绝隐式回落 `USD`：`backend/src/forge/application/services/payment_gateway.py`
- 新增 `normalize_refund_currency()`：ISO-4217 三字母大写归一，非法币种在发起渠道请求前抛 `CURRENCY_UNSUPPORTED`
- PayPal 退款请求体 `amount.currency_code` 由 `"USD"` 改为订单币种（`payment_channels.py`）；Stripe 退款金额换算与支持币种校验改用订单币种（`payment_stripe.py`）
- 新增回归 `backend/tests/unit/application/test_payment_refund_currency.py`（15 例：协议必填、EUR/GBP 换算、JPY 零小数位、PayPal 请求体币种、非法币种前置拒绝），既有 Stripe 退款用例适配新签名

**按钮权限码种子（TM-16）**
- `backend/src/forge/main/rbac.py` 补齐 `content:manage`（内容管理-管理）、`orders:manage`（订单管理-管理）、`resources:manage`（资源管理-管理），并登记 `MODULE_NAMES["exchange_rate"]` 与 `exchange_rate:view` / `exchange_rate:manage`；角色权限数棘轮固定为 admin 52 / operator 24 / support 5
- 新增 migration `0059_admin_manage_permission_codes`（`down_revision = 0058_auth_refresh_tokens`）：`upgrade()` 以 `INSERT ... ON CONFLICT DO UPDATE` 幂等写入三个权限并授予 `admin` / `operator`（不授予 `support`），`downgrade()` 反向清理
- 修复后 `api/admin/v1/{content,orders,returns,resources}.py` 中 `require_permission` 引用的权限码全部有种子支撑，运营角色可执行内容 / 资源 / 发货 / 取消 / 收货 / 退货裁决等写操作，客服维持最小权限（仍 403）
- 同步更新 `backend/tests/rbac/`：`SUPER_ADMIN_ONLY`、`SUPER_ADMIN_ONLY_CODES`、`UNREGISTERED_MODULES` 清空，路由权限审计棘轮锁定 `admin=52, operator=24, support=5`

**宠物档案写事务提交时机（写后读一致性，§29）**
- `backend/src/forge/api/v1/pets.py` 的 `create_pet` / `update_pet` / `delete_pet` 改为在返回响应前显式 `await db.commit()`（先取 `payload = xxx.to_dict()`、再提交、最后返回，规避 `expire_on_commit` 之后读 ORM 属性触发懒加载）：此前仓储层只 `flush()`，`commit()` 由 `get_db` 依赖在响应发送之后执行，导致 `POST /pets/` 返回 `201` 后立即请求 `GET /pets/{id}` 或 `GET /pets/{id}/recommendations` 在同条件 5 轮中有 3 轮返回 404，而数据库内记录已存在且 `owner_id` 与 token 用户一致
- 修复后实测：创建宠物后立即读详情 / 推荐连续 5 轮 5/5 通过；`PATCH` 后立即读可见新值；`DELETE` 返回 `204` 后立即读为 `404`
- 同形态此前在 auth 域出现过（`GET /auth/me` 偶发 404 `USER_NOT_FOUND`），按 §28 归纳门槛固化 `docs/DEV-RULES.md` §29「写事务提交时机：写后读一致性」并同步 `docs/DEV-RULES-INDEX.md` 映射；其余域写端点审计登记 `docs/TODO-MASTER.md` TM-17
**构建链 domutils 高危整链升级（TM-15）**
- 移除 `portal-web` 中零使用的 `@nuxt/image`：`NuxtImg` / `NuxtPicture` / `useImage()` / `$img` 在 113 个源文件中引用数均为 0，图片全部为原生 `<img>`（25 处），整条 `@nuxt/image > ipx@2.1.2 > svgo@3.3.5 > css-select@5` 链随之消失
- `portal-web/pnpm-workspace.yaml` 新增 override `css-select@^6: 7.0.0`：`css-select@7` 依赖 `domutils ^4.0.2`，使构建链 `nuxt > cssnano > postcss-svgo@7.1.3 > svgo@4.1.0 > css-select` 的 `domutils` 由 `3.2.2` 提到 `4.1.2`；`css-select@7` 与 `domutils@4.x` 均为 ESM-only，`svgo@4.1.0` 同为 ESM 且自带 CJS 入口 `dist/svgo-node.cjs`，模块类型无冲突
- 移除 `GHSA-42h4-gpjh-8xhf` / `GHSA-67qx-9g9r-35qr` 两条豁免与对应注释块，`auditConfig.ignoreGhsas` 由 7 条减少到 5 条
- 重解后 lockfile 中 `domutils` 只剩 `4.1.2`、`css-select` 只剩 `7.0.0`、`svgo` 只剩 `4.1.0`，`ipx` 与 `@nuxt/image` 完全消失
- 验证：剔除 domutils 豁免后 `pnpm audit --prod --audit-level=high` 仍 exit 0（`4 low | 22 moderate | 2 high (2 ignored) | 2 critical (2 ignored)`）；最小环境等价验证 `svgo@4.1.0 + css-select@7.0.0 + domutils@4.1.2 + domhandler@6.0.1` 的 `preset-default`、`inlineStyles`（走 css-select 选择器匹配 xast 节点）、`minifyStyles` 三项全部通过；`eslint nuxt.config.ts` exit 0
- 环境限制（如实记录）：本机 `pnpm install` 报 `ERR_PNPM_SYMLINK_FAILED [symlinkAllModules] Maximum call stack size exceeded`，改 `--config.node-linker=hoisted` 会拉取全平台可选依赖（`lightningcss-linux-*` 等）且超时，本机 `nuxt build` 未完成；CI 中 `pnpm build` 仅在 `main` / `v*` 触发，本次以 PR 阶段 `test-frontend` 与合入后的构建作为最终验证
- 合入：PR #152（merge `d36f02d`）；PR CI run `53311367957` 中 `changes` / `aigc-guard` / `security-scan` pass、`test-frontend` pass 1m3s，后端与 admin 相关任务按变更类型 skipping；合入后 dev push CI run `53311693887`
- 本机质量门禁（pre-commit 未跳过）：`pnpm lint` → `157 problems (0 errors, 157 warnings)`；`pnpm typecheck`（`nuxt typecheck`）pass；另注入 `TS2322` 探针反向验证，`vue-tsc` 退出码 2 并报错，移除后恢复 0，确认类型门禁真实生效
- 环境说明修正：`pnpm run` 卡住的根因是 pnpm 11 在运行脚本前校验依赖并自动触发 `pnpm install`，本机沙箱禁止其清理 `node_modules` 导致 install 挂起；`.npmrc` 的 `verify-deps-before-run=false` 与环境变量均无效，仅 `pnpm-workspace.yaml` 的 `verifyDepsBeforeRun: false` 生效（临时本地改动，未提交）

## [0.1.0] - 2026-12-10

### 新增

**商品与媒体资源**
- 商品图片统一收敛为 `resource_id` 引用，上传收敛为单一入口，支持外链 URL 登记与更新
- 商品图片编辑器新增旋转与标注能力；拖拽调序后主图标识跟随新的第一位
- 富文本块渲染预览、段落对齐与底部操作栏；媒体资源三入口统一管理
- 详情富文本与详情块图片固定限宽比例（1080px 上限），不随窗口放大
- 上传图片视觉无损压缩为 WebP

**图片防盗与取证（P0–P4）**
- 网关层热链保护（P0）
- 上传链路角标水印（P1）
- 资源 pHash 指纹（P2）
- 受保护图片路径签名 URL（P3）
- 隐写取证与后台核验入口（P4）

**支付与站点配置**
- 接入 Stripe 托管收银台，打通 C 端多渠道支付选择
- 多渠道路由网关与 PayPal 适配器（沙箱环境变量接入）
- 支付渠道与税费配置后台化，菜单由 System 迁入 Site
- 站点设置收敛为 3 组 11 项，新增店铺信息、信任标识、商品审核、订单面板与 C 端 favicon 配置
- 店铺级配置迁移至站点设置：信任标识、商品审核、订单设置接入站点配置读取
- 法务主体信息收编为站点配置项，管辖地支持按语言覆盖并驱动 CMS 占位符渲染

**多语言与 CMS**
- 站点多语言总闸与生效语言派生联动 admin / portal
- 打通 ar / de / fr 多语言全链路，RTL 物理方向与滑入动画完整适配
- CMS 内容管理：后台页面与路由、后端 CRUD API 与 `0050` migration、C 端 SSR 渲染与分类 slug 联动
- content i18n en/zh 拆分与 admin locale 支持
- 富文本排版可配置与内容模板化

**AI 能力**
- AI 客服多供应商路由与额度治理
- 空回复视为失败并续切供应商；系统提示词禁止编造时效与赔付
- ai-config 接入用量趋势与转人工工单面板
- 历史会话侧栏（窄屏抽屉式）与聊天记录跨登录持久化

**C 端体验**
- Liquid Glass 设计系统：暗色模式、自托管字体、SVG 分类图标、金色强调扩展至全站
- 滚动揭示、页面转场与微交互
- 商品 slug 化 URL，数字 id 自动跳转 slug
- 购物车抽屉接入头部导航，订单号使用等宽字体
- 购物区购物信息与信任标识配置化，商品介绍去重并下沉详情块

### 修复

**后端与基础设施**
- PostgreSQL 优雅停机与连接池释放，消除 crash recovery 与 broken pipe
- 连接池启用探活与回收，避免 PostgreSQL 恢复后复用失效连接
- RocketMQ 容器停止时转发 SIGTERM，避免 SIGKILL（`137` 退出）
- 依赖安全：msgpack 升级至 1.2.4 修复 CVE-2026-114613；前后端漏洞依赖升级以通过 audit 门禁
- 静态文件挂载前注册缺失 MIME 类型；MinIO 镜像 pin 至 ghcr 并修正 DNS alias、entrypoint 绕过 s6
- 新增 `dev-down` 优雅停机脚本；容器启动前 preflight 校验与统一启动入口

**Admin**
- 并发 401 未授权提示去重
- 菜单排序拖拽列表不渲染、内容管理菜单上移后 elegant-router 重生成丢失 `content-list` 声明
- cropperjs v2 自定义元素注册，修复裁剪弹窗黑屏
- 商品详情编辑页开始编辑无响应；商品图片主图标识改用主题色变量
- 商品语言基准按站点配置派生，修复详情页 SSR 与 SEO
- 客服用量趋势按区间补齐缺失日期，避免折线断裂
- 站点配置保存时 category nameKey 规范化与乱码清洗

**C 端（portal-web）**
- `pets` 与子路由冲突导致详情页/新建页不渲染
- SSR 因 `v-reveal` 报 500，头部滚动玻璃态绑定失效
- 商品标题为站点后缀预留长度，整条 title 不超过 60 字符
- 商品详情页主图容器方形白底与细节展示图居中布局
- `trust_badges` 出口转换为 snake_case 契约，避免站点配置 camelCase 破坏渲染
- 产品接口重复定义 `trust_badges` 清理

**AI**
- 推荐卡片字段错配与跨物种、跨品类误推荐
- LLM 客户端显式声明 User-Agent，规避 Cloudflare AI Gateway 1010 拦截
- 工单处理赋值改用 Any 视图消除 mypy 报错；商品快照兼容 dict/ORM 两种仓储返回

### 变更

**工程质量门禁**
- backend `mypy` 检查范围由 `src/` 扩为全量 `.`（含根级脚本与 `scripts/`），避免根级死代码逃过 CI
- CI `test-backend` 新增 `ruff format --check` 步骤，对齐 DEV-RULES §13.1 三连门禁
- 依赖审计修复：解决 `pip-audit` / `pnpm audit` 阻塞 CI 的漏洞项
- 门户依赖审计豁免 `domutils` 两条 high advisory（`GHSA-42h4-gpjh-8xhf` / `GHSA-67qx-9g9r-35qr`）：`portal-web/pnpm-workspace.yaml` 登记临时豁免并注明 ESM-only 技术债（PR #122，`ac6bc51`）
- admin 依赖覆盖 `axios@^1` 由 `1.20.0` 提升至 `1.21.0`，消除原型污染导致 unsubscribe 崩溃的高危漏洞（`admin/pnpm-workspace.yaml`、`admin/pnpm-lock.yaml`，PR #123，`8985885`）
- gitleaks diff 扫描跳过已删除行，避免密钥扫描误报
- pre-commit 自动切换到合规 node 版本；admin 设置页统一 UTF-8 保存

**运维与流程**
- 代理端口从 v2rayN 配置动态读取，禁止写死
- 固化 gvproxy usermode 端口转发失效的 NAT 修复方案
- DEV-RULES 新增 §18–§24：admin 请求层自愈兜底、方案行业对标评审、admin 页面冻结观测、重建范围纪律、拖拽组件插槽规范、Podman Machine 运维基线、运行态版本一致性
- DEV-RULES 新增 §27 / §27.5：Git 仓库元数据损坏（`packed-refs` BOM/CRLF、孤立 peel 行、`refs` 不落盘）与死锁残留（0 字节 `*.lock` 致 `update-ref` / `reset` / `fetch` 返回 0 却不落盘）的排查与修复铁律；`docs/DEV-RULES-INDEX.md` 同步映射
- `scripts/merge-dev.ps1` 推送后同步校验加固：清理死锁 + 显式 refspec fetch + `git ls-remote` 远端真值复核，消除引用层故障下的 `Push not synced` 误报
- DEV-RULES 新增 §28「故障复盘双问：偶发判定与规则归纳」：任何故障处理完成后必须判定①偶发还是稳定复现（复现尝试计命中率、条件变量表、证据留痕、结论三选一）②修复方法能否归纳成规则（五条归纳门槛 + 落点表 + 不固化留痕要求），并强制在当轮回复给出「故障｜偶发稳定｜证据｜修复｜规则落点」表；§17 增加第 6 步交叉引用；`docs/DEV-RULES-INDEX.md` 同步映射与变更记录；并补 §27.5 第 6 条「写操作后必须回读 ref」（`switch -c` / `commit` / `fetch` 退出码 0 不等于 ref 落盘）

### 移除

- `backend/seed_rbac.py`、`seed_profiles.py`、`seed_full.py`、`seed_admin.py`、`seed_simple.py` 与 `backend/scripts/verify_casbin.py`
  以上脚本均引用已被重构移除的模块（`forge.infrastructure.persistence.database`、`casbin_enforcer` 与 `ORMRegion`），运行必然 `ImportError`，属死代码；admin 初始账号由 migration `0033_bootstrap_admin_account.py` 承担，`Dockerfile` 同步移除 `COPY seed_admin.py`
