# RBAC 实现执行计划

> **分支**: `feature/rbac-casbin`
> **分支基础**: `dev`
> **开始时间**: 2026-07-20
> **参考文档**: `REQUIREMENT-USER-MGMT-RBAC.md`
>
> **2026-12-19 状态核实**：阶段 2、阶段 3 的 `⬜ TODO` 项经代码复核**已全部落地**（后端 `require_permission` 在 `api/admin/v1/` 共 191 处，覆盖 products/orders/users/settings/roles/admin_users；前端 `admin/src/utils/permission.ts` 提供 `v-permission`，`views/admin-users`、`views/roles` 页面已存在，登录与 `/me` 已切到 `/api/admin/v1/auth/*`）。阶段 4 的自动化/人工验证项仍未执行，故阶段 4 保留 `⬜ TODO`。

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
| 3.2.2 在菜单/按钮上添加权限码 | 🔲 IN-PROGRESS | 指令已就绪但实际绑定仅 4 处（`Get-ChildItem -Recurse admin\src \| Select-String "v-permission"` 计数 4），覆盖不足 |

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
| 4.1.3 未登录访问拒绝 | ⬜ TODO | 403 检查 |
| 4.1.4 非授权角色拒绝 | ⬜ TODO | operator 角色访问 settings:manage → 403 |
| 4.1.5 Token 过期处理 | ⬜ TODO | |

### 4.2 功能测试

| Task | Status | 说明 |
|---|---|---|
| 4.2.1 Admin 登录 + 菜单可见性 | ⬜ TODO | super_admin 可见所有菜单 |
| 4.2.2 按钮权限控制 | ⬜ TODO | 编辑/删除按钮按角色显隐 |
| 4.2.3 角色切换后权限刷新 | ⬜ TODO | |
| 4.2.4 密码修改功能 | ⬜ TODO | |

---

**图例**: ✅ DONE = 已完成验证 | ✅ FIXED = 已修复 | ⬜ TODO = 待实现 | 🔲 IN-PROGRESS = 进行中 | ❌ BLOCKED = 被阻塞
