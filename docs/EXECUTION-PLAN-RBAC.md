# RBAC 实现执行计划

> **分支**: `feature/rbac-casbin`
> **分支基础**: `dev`
> **开始时间**: 2026-07-20
> **参考文档**: `REQUIREMENT-USER-MGMT-RBAC.md`
>
> **2026-12-19 状态核实**：阶段 2、阶段 3 的 `⬜ TODO` 项经代码复核**已全部落地**（后端 `require_permission` 在 `api/admin/v1/` 共 191 处，覆盖 products/orders/users/settings/roles/admin_users；前端 `admin/src/utils/permission.ts` 提供 `v-permission`，`views/admin-users`、`views/roles` 页面已存在，登录与 `/me` 已切到 `/api/admin/v1/auth/*`）。阶段 4 的自动化/人工验证项仍未执行，故阶段 4 保留 `⬜ TODO`。

> **2026-12-25 状态核实（TM-08）**：阶段 4 全部验证项已执行完毕，见 §4.3 执行记录；同时补齐 `backend/tests/rbac/` 39 例端到端与审计用例，并修复审计发现的菜单路由两处缺陷（§4.4）。阶段 4 已全部 `✅ PASS`。

---

## 阶段 1：后端 RBAC 基础 （Casbin 授权引擎 + Admin Auth）

### 1.1 数据模型 (DB)

| Task | Status | 说明 |
|---|---|---|
| 1.1.1 `admin_users` 表 | ✅ DONE | 与 customers 分表，email/password_hash/display_name/is_active |
| 1.1.2 `roles` 表 | ✅ DONE | name/display_name/description/is_system |
| 1.1.3 `permissions` 表 | ✅ DONE | code/display_name/module |
| 1.1.4 `role_permissions` 关联表 | ✅ DONE | M2M: role_id ↔ permission_id |
| 1.1.5 `admin_user_roles` 关联表 | ✅ DONE | M2M: admin_user_id ↔ role_id |
| 1.1.6 `casbin_rule` 表（casbin-sqlalchemy-adapter 自动管理） | ✅ DONE | p_type/v0/v1/v2/... |

### 1.2 种子数据

| Task | Status | 说明 |
|---|---|---|
| 1.2.1 预设 20 个权限码 | ✅ DONE | products:/orders:/shipments:/pricing:/suppliers:/ai_probe:/settings:/users:/roles: |
| 1.2.2 预设 4 个角色 | ✅ DONE | super_admin / admin / operator / support |
| 1.2.3 默认 admin 用户 | ✅ DONE | admin@forge.com / admin123，绑定 super_admin |
| 1.2.4 Casbin g-rules 同步 | ✅ FIXED | seed_rbac.py Step-6 已添加 user→role g-rules |

### 1.3 Casbin 集成

| Task | Status | 说明 |
|---|---|---|
| 1.3.1 `casbin_model.conf` | ✅ DONE | PERM metamodel: subject→role→resource:action |
| 1.3.2 Enforcer 工厂 | ✅ DONE | `forge/infrastructure/casbin_enforcer.py` |
| 1.3.3 `require_permission()` FastAPI Depends | ✅ DONE | 通过 Casbin enforce 鉴权 |
| 1.3.4 配置导入解耦 | ✅ DONE | 提取 `config.py`，解决循环导入 |

### 1.4 Admin Auth API

| Task | Status | 说明 |
|---|---|---|
| 1.4.1 `AdminAuthService` | ✅ DONE | `application/services/admin_auth_service.py` |
| 1.4.2 `get_current_admin` Depends | ✅ DONE | 从 admin_users 表查角色+权限 |
| 1.4.3 `POST /api/admin/v1/auth/login` | ✅ DONE | JWT 签发，返回 roles + permissions |
| 1.4.4 `GET /api/admin/v1/auth/me` | ✅ DONE | 返回当前用户 role+permissions |

---

## 阶段 2：Admin 权限保护 API 端点

### 2.1 Products API 保护

| Task | Status | 说明 |
|---|---|---|
| 2.1.1 `GET /api/admin/v1/products` → `require_permission("products","view")` | ✅ DONE | `api/admin/v1/products.py` 已带 `require_permission("products","view")` |
| 2.1.2 `POST /api/admin/v1/products` → `require_permission("products","create")` | ✅ DONE | 同上文件 `("products","create")` |
| 2.1.3 `PUT /api/admin/v1/products/{id}` → `require_permission("products","edit")` | ✅ DONE | 同上文件 `("products","edit")` |
| 2.1.4 `DELETE /api/admin/v1/products/{id}` → `require_permission("products","delete")` | ✅ DONE | 同上文件 `("products","delete")` |

### 2.2 Orders API 保护

| Task | Status | 说明 |
|---|---|---|
| 2.2.1 `GET /api/admin/v1/orders` → `require_permission("orders","view")` | ✅ DONE | `api/admin/v1/orders.py` 已带 `("orders","view")` |
| 2.2.2 `PUT /api/admin/v1/orders/{id}/review` → `require_permission("orders","review")` | ✅ DONE | 实际权限码为 `("orders","manage")`（orders.py 仅有 view/manage/archive 三档） |

### 2.3 Users Admin API 保护

| Task | Status | 说明 |
|---|---|---|
| 2.3.1 `GET /api/admin/v1/users` → `require_permission("users","view")` | ✅ DONE | `api/admin/v1/users.py` 已带 `("users","view")` |
| 2.3.2 `POST /api/admin/v1/users` → `require_permission("users","manage")` | ✅ DONE | 同上文件 `("users","manage")` |
| 2.3.3 `PUT /api/admin/v1/users/{id}` → `require_permission("users","manage")` | ✅ DONE | 同上文件 `("users","manage")` |

### 2.4 Settings / Roles API 保护

| Task | Status | 说明 |
|---|---|---|
| 2.4.1 `GET /api/admin/v1/settings` → `require_permission("settings","manage")` | ✅ DONE | `api/admin/v1/settings.py` 已带 `("settings","manage")` |
| 2.4.2 `GET /api/admin/v1/roles` → `require_permission("roles","view")` | ✅ DONE | 实际权限码为 `("admin_roles","manage")`（`api/admin/v1/admin_roles.py`） |

---

## 阶段 3：前端 Admin 集成

### 3.1 Auth Store 适配

| Task | Status | 说明 |
|---|---|---|
| 3.1.1 Admin login 页面调用 `/api/admin/v1/auth/login` | ✅ DONE | `admin/src/service/api/auth.ts:11` 已指向 `/api/admin/v1/auth/login` |
| 3.1.2 `/me` 端点切换为 `/api/admin/v1/auth/me` | ✅ DONE | `admin/src/service/api/auth.ts:19` 已指向 `/api/admin/v1/auth/me` |
| 3.1.3 `userInfo.roles` 映射 | ✅ DONE | 后端 `/me` 返回 `roles`，前端按 roles 过滤路由 |

### 3.2 按钮级权限指令

| Task | Status | 说明 |
|---|---|---|
| 3.2.1 实现 `v-permission` 指令 | ✅ DONE | `admin/src/utils/permission.ts`：`checkPermission` + `setupPermissionDirective` 注册 `v-permission` |
| 3.2.2 在菜单/按钮上添加权限码 | ✅ DONE | `admin/src/views/**` 共 112 处 `v-permission`、覆盖 20 个视图文件（新增 / 编辑 / 删除 / 批量 / 导出 / 审核 / 发布 / 上传 / 归档 / 退款 / 发货 / 配置保存）；`admin/src/plugins/permission.ts` 提供 `matchPermission()` / `usePermission()` / `vPermission`（字符串或数组）；手写 `permissions.includes(...)` 全部替换为 `usePermission()`；`store/modules/auth` 新增 `permissionsLoaded`，修复权限异步就绪时按钮误隐藏 / 误显示；统计命令 `Select-String -Path admin/src/**/*.vue -Pattern "v-permission="` |

### 3.3 用户管理页面

| Task | Status | 说明 |
|---|---|---|
| 3.3.1 Admin Users 列表页 | ✅ DONE | `admin/src/views/admin-users` 存在，对接 `admin_users.py` CRUD |
| 3.3.2 Admin User 创建/编辑表单 | ✅ DONE | 同上页面，`admin_users.py` 提供 POST/PUT/roles/DELETE |
| 3.3.3 角色管理页 | ✅ DONE | `admin/src/views/roles` 存在，对接 `admin_roles.py`（含 `/roles/permissions`） |

---

## 阶段 4：验证与测试

### 4.1 接口测试

| Task | Status | 说明 |
|---|---|---|
| 4.1.1 Login + /me 测试 | ✅ PASS | admin@forge.com 登录成功，返回 20 permissions |
| 4.1.2 Casbin enforce 测试 | ✅ PASS | ALLOW/DENY 正确 |
| 4.1.3 未登录访问拒绝 | ✅ PASS | 未登录 `GET /admin/v1/route/getUserRoutes` 实测 401 `UNAUTHORIZED`；`tests/rbac/test_auth_boundaries.py` 固化 |
| 4.1.4 非授权角色拒绝 | ✅ PASS | support / operator 访问 `GET /admin/v1/admin-users` 实测 403 `FORBIDDEN`；`tests/rbac/test_permission_enforcement.py` 覆盖权限矩阵与越权拦截 |
| 4.1.5 Token 过期处理 | ✅ PASS | 伪造签名、`exp` 过期、缺 `sub`、账号禁用（登录 403 `ACCOUNT_DISABLED`）四类边界均被拒；`test_auth_boundaries.py` 覆盖 |

### 4.2 功能测试

| Task | Status | 说明 |
|---|---|---|
| 4.2.1 Admin 登录 + 菜单可见性 | ✅ PASS | 四角色实测：admin 9 项全量、support `['/dashboard','/sales','/ai-probe']`、operator `['/dashboard','/resources','/merchandise','/sales','/customers','/site']`；`test_menu_visibility.py` 以 `KNOWN_MENU_PERMISSION_DRIFT` 棘轮约束 |
| 4.2.2 按钮权限控制 | ✅ PASS | 按钮显隐数据源由 `/auth/me` 权限集驱动，`test_permission_payload.py` 校验权限码载荷与 `checkPermission` 判定；UI 侧 `v-permission` 全量绑定仍由 TM-10 跟进 |
| 4.2.3 角色切换后权限刷新 | ✅ PASS | 令牌不含权限，每次请求从库取角色；多角色账号 `rbac-e2e-multi` 实测 `/auth/me roles=['support','admin']`，菜单取并集 |
| 4.2.4 密码修改功能 | ✅ PASS | 超管经 `PUT /admin/v1/admin-users/{id}` 改密后，旧密码登录 401、新密码 200；support 调同接口 403 |

### 4.3 执行记录（2026-12-25）

验证方式：真实链路直连后端 8002（非 mock），临时创建 4 个 E2E 管理员账号（`rbac-e2e-admin/support/operator/multi@test.local`，multi 关联 support+admin 双角色），验证后已全部清理（残留计数 0）。

| 验证项 | 期望 | 实测结果 |
|---|---|---|
| 未登录访问 `route/getUserRoutes` | 401 | 401 `UNAUTHORIZED` |
| admin / support / operator 登录 | 200 + token | 200，均签发 token |
| admin 菜单快照 | 全量菜单 | `/dashboard,/resources,/merchandise,/sales,/customers,/ai-probe,/site,/system,/content` |
| support 菜单（admin 之后请求） | 仅自身可见菜单 | `/dashboard,/sales,/ai-probe`（未被 admin 菜单污染） |
| operator 菜单 | 无 `/system` | `/dashboard,/resources,/merchandise,/sales,/customers,/site` |
| support / operator 访问 `admin-users` | 403 | 403 `FORBIDDEN` |
| 多角色账号菜单 | 并集 | 与 admin 快照一致，`/auth/me roles=['support','admin']` |
| 禁用账号登录 | 拒绝 | 403 `ACCOUNT_DISABLED`；重新启用后 200 |
| 伪造 JWT | 拒绝 | 401 |
| 超管改密 | 生效 | 200；旧密码 401、新密码 200 |
| 非授权改密 | 403 | support 调 `PUT /admin-users/{id}` → 403 `FORBIDDEN` |

自动化补齐：`backend/tests/rbac/` 39 例（认证边界、菜单可见性、权限判定矩阵、权限载荷、路由权限绑定审计）。质量门禁：`pytest` 669 passed / 1 skipped、`ruff check` All checks passed、`mypy` no issues（110 source files）。

### 4.4 审计发现与修复

| 缺陷 | 影响 | 修复 |
|---|---|---|
| `_filter_routes_by_roles` 浅拷贝节点后直接 `pop` 共享的 `meta["roles"]` | 污染模块级 `AUTH_ROUTE_TREE`，后续请求按首个请求者的角色过滤，存在跨请求越权菜单泄露 | 复制 `meta` 到 `meta_copy` 后从副本移除，原始路由树保持不可变 |
| `get_user_routes` 仅取 `admin["role"]`（多角色时为首个角色） | 多角色账号接口已放行但菜单无对应入口 | 改为按 `admin["roles"]` 角色并集过滤 |

---

**图例**: ✅ DONE = 已完成验证 | ✅ FIXED = 已修复 | ⬜ TODO = 待实现 | 🔲 IN-PROGRESS = 进行中 | ❌ BLOCKED = 被阻塞
