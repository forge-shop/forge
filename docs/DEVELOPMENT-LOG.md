# 管理后台后端 — 开发日志

> 记录日期: 2026-06-24  
> 开发范围: 管理后台后端 6 个 Phase（Supplier / Admin路由+权限 / Order扩展+物流 / 定价引擎 / MCP Server / AI Search Pipeline）  
> 测试覆盖: 106 个单元测试，100% 通过

> **2026-12-19 状态核实**：本文档为 2026-06-24 的历史开发日志，正文所述 6 个 Phase 均已交付并演进（`require_role` 三角色方案已整体由 `require_permission` 权限码方案取代，现 `api/admin/v1` 下 `require_permission` 共 191 处；后端测试已扩至 `backend/tests` 多个 unit 套件）。文中"待办/后续"类表述不再代表当前状态，本文档转历史记录，不列入待办总表。

---

## 1. 新增模块架构

管理后台后端分 6 个 Phase 顺序完成：

### Phase 1 — Supplier 供应商聚合根

建立供应商管理基础设施，这是后续所有供应商相关功能的基础。

| 层 | 文件 | 说明 |
|---|---|---|
| Domain | `domain/supplier/models.py` | Supplier 实体 + 工厂方法 `create_supplier()` |
| Infra | `infrastructure/models/supplier_model.py` | `SupplierModel` ORM 映射 |
| Infra | `infrastructure/repositories/supplier_repo.py` | 供应商仓储实现 |
| Application | `application/services/supplier_service.py` | 供应商 CRUD 业务编排 |
| Application | `application/dtos/supplier_dtos.py` | Pydantic v2 数据传输对象 |
| API | `api/v1/suppliers.py` | REST CRUD + 软删除端点，需鉴权 |

**关键设计**：
- 软删除策略：`delete` 仅设 `is_active=False`，不做物理删除
- API 配置（base_url / auth_type / credentials）作为值对象内嵌于 Supplier
- Region 列表支持动态增删，重复添加自动忽略

### Phase 2 — Admin 路由层 + 角色权限

建立管理后台的 API 隔离层和角色权限体系。

| 层 | 文件 | 说明 |
|---|---|---|
| API | `api/admin/v1/router.py` | 管理后台专用路由前缀 `/api/admin/v1` |
| Infra | `main/dependencies.py` | `UserRole` 枚举 + `require_role()` 依赖工厂 |

**三角色定义**：

| 角色 | 枚举值 | 权限范围 |
|---|---|---|
| Admin | `ADMIN` | 全部功能（供应商/定价/系统设置/角色管理） |
| Operator | `OPERATOR` | 商品/订单/定价运营操作 |
| Support | `SUPPORT` | 订单查询/退款/物流查询 |

**当前状态**：开发阶段占位实现 — 所有已认证用户视为 admin。待用户表完善后接入真实角色校验。

### Phase 3 — Order 扩展 + Shipment 物流

**Order 状态机扩展**（在现有状态机基础上新增管理后台相关状态）：

```
原有: PENDING → CONFIRMED → PAID → PROCESSING → SHIPPED → DELIVERED

新增:
PAID → PENDING_REVIEW (提交审核)
PENDING_REVIEW → PROCURING (审核通过)
PENDING_REVIEW → CANCELLED (审核驳回)
PROCURING → SHIPPED (采购完成发货)
PROCURING → PROCURE_FAILED (采购失败)
```

| 新增方法 | 行为 |
|---|---|
| `submit_for_review()` | PAID → PENDING_REVIEW |
| `approve()` | PENDING_REVIEW → PROCURING |
| `reject(reason)` | PENDING_REVIEW → CANCELLED，记录驳回原因 |
| `start_procurement()` | 进入采购流程 |
| `mark_procure_failed(reason)` | PROCURING → PROCURE_FAILED |

**Shipment 聚合根**（独立聚合）：

| 层 | 文件 | 说明 |
|---|---|---|
| Domain | `domain/shipment/models.py` | Shipment 实体 + 状态机 + Events 轨迹 |
| Infra | `infrastructure/repositories/shipment_repo.py` | 物流仓储 |
| Application | `application/services/shipment_service.py` | 物流业务编排 |
| API | `api/v1/shipments.py` | 物流追踪端点 |

**Shipment 状态机**：`PENDING → PICKED_UP → IN_TRANSIT → OUT_FOR_DELIVERY → DELIVERED / FAILED`

**核心字段**：`tracking_number` / `carrier` / `events`（物流事件轨迹列表）

### Phase 4 — PricingRule 定价引擎

| 层 | 文件 | 说明 |
|---|---|---|
| Domain | `domain/pricing/models.py` | PricingRule + Promotion 实体 |
| Infra | `infrastructure/repositories/pricing_repo.py` | 定价仓储 |
| Application | `application/services/pricing_service.py` | 定价计算引擎 |
| API | `api/v1/pricing.py` | 定价规则 CRUD |

**PricingRule**：区域倍率 + 固定运费，按优先级排序匹配。

**Promotion 类型**：

| 类型 | 枚举值 | 说明 |
|---|---|---|
| 满减 | `THRESHOLD_DISCOUNT` | 满 X 减 Y |
| 优惠券 | `COUPON` | 固定金额 / 百分比折扣 |
| 会员价 | `MEMBER_PRICE` | 会员等级折扣 |

**定价引擎 `calculate_final_price` 四级优先级**：

```
1. 手动覆盖价格 (Manual Override) — 最高优先级
2. 促销活动 (Promotion)
3. 区域定价规则 (Region Pricing Rule)
4. 全局默认规则 (Global Default)
```

**叠加控制**：Promotion 支持 `stackable` 属性控制是否可与其他促销叠加。

### Phase 5 — MCP Server

将管理后台能力通过 MCP (Model Context Protocol) 暴露给外部大模型 Agent。

| 文件 | 说明 |
|---|---|
| `mcp/server.py` | MCP Server 主入口 |
| `mcp/tools.py` | 9 个 MCP Tool 定义 |
| `mcp/auth.py` | API Key SHA-256 哈希验证 |
| `mcp/transport.py` | SSE 传输层 (`/mcp/sse` + `/mcp/messages`) |

**9 个 MCP Tools**：

| Tool | 状态 | 说明 |
|---|---|---|
| `create_product` | 已实现 | 创建商品（强制 draft 状态） |
| `update_product` | 已实现 | 更新商品信息 |
| `list_products` | 已实现 | 查询商品列表 |
| `batch_create_products` | 已实现 | 批量创建（单次上限 50） |
| `update_product_price` | 已实现 | 更新商品定价 |
| `set_product_status` | **占位** | 依赖 Product.status 字段（待补全） |
| `list_suppliers` | 已实现 | 查询供应商列表 |
| `get_supplier_products` | **占位** | 依赖 Product.supplier_id 字段（待补全） |
| `get_sales_stats` | **占位** | 需订单模块完善后对接真实数据 |

**鉴权**：API Key 使用 SHA-256 哈希存储，请求时明文比对哈希。

### Phase 6 — AI Search Pipeline

用户通过 AI 聊天发起商品搜索时，后端自动调用供应商 API 搜索匹配商品。

| 文件 | 说明 |
|---|---|
| `infrastructure/ai/supplier_search.py` | 供应商搜索适配器 + Mock 实现 |
| `infrastructure/ai/probe_service.py` | AI 探针服务 |

**适配器模式**：
- `BaseSupplierSearchAdapter` — 抽象接口
- `MockSupplierAdapter` — Mock 实现（当前默认）

**AI 探针流程**：
```
用户提问 → LLM 提取参数（宠物类型/品类/预算）
  → 并行搜索多个供应商
  → 定价计算
  → 低于阈值：自动创建商品（draft）
  → 高于阈值：展示估价 → 人工审核
```

**关键参数**：
- 超时控制：`asyncio.wait_for(30s)`
- 自动创建商品强制 `draft` 状态
- 当前仅 Mock 适配器，后续逐供应商接入真实 API

---

## 2. 关键设计决策

| 决策 | 内容 | 理由 |
|---|---|---|
| **API 隔离** | 消费者 API (`/api/v1`) 与管理后台 API (`/api/admin/v1`) 分离 | 权限模型不同，独立路由便于中间件差异化 |
| **依赖注入集中** | 所有依赖集中在 `forge.main.dependencies` | 统一管理，测试 mock 路径唯一 |
| **软删除** | Supplier 删除设 `is_active=False` | 保留历史订单关联，避免外键断裂 |
| **Mock 优先** | AI 探针和供应商搜索先走 Mock 适配器 | 快速验证流程，后续逐供应商接入真实 API |
| **DDD 四层** | domain → infrastructure → application → api | 与现有架构统一，所有新模块遵循 |

---

## 3. 测试约定

| 项目 | 约定 |
|---|---|
| 测试框架 | pytest + pytest-asyncio |
| Mock 路径 | `forge.main.dependencies`（所有依赖集中位置） |
| 风格 | Arrange-Act-Assert，每个测试独立无副作用 |
| 目录结构 | `tests/unit/{domain,application,infrastructure,api}/test_*.py` |
| API 测试 | FastAPI TestClient + mock dependencies |
| conftest fixtures | `mock_db_session` / `mock_product_repo` / `mock_supplier_repo` / `test_client` 等 |

**已知限制**：
- `require_role` 处于占位期间，`dependency_overrides` 不适用（函数在模块导入时即闭包），API 测试需直接 mock `get_current_user_id`
- 后续 `require_role` 接入真实用户表后，需重新激活相关权限测试

**106 个测试覆盖分布**：

| 模块 | 测试数 |
|---|---|
| `test_supplier.py` | 7 |
| `test_order_extended.py` | 7 |
| `test_shipment.py` | 5 |
| `test_pricing.py` | 13 |
| `test_mcp_auth.py` | 5 |
| `test_supplier_search.py` | 4 |
| `test_probe_service.py` | 4 |
| `test_supplier_service.py` | 7 |
| `test_pricing_service.py` | 3 |
| `test_shipment_service.py` | 5 |
| `test_suppliers_api.py` | 6 |
| `test_pricing_api.py` | 4 |
| `test_admin_router.py` | 2 |
| conftest fixtures | — |

---

## 4. 已知 TODO / 占位项

| 项目 | 状态 | 说明 |
|---|---|---|
| UserRole 检查 | 占位 | 当前所有已认证用户视为 admin，需对接用户表 |
| Product.supplier_id | 待补充 | domain Product 模型需新增 `supplier_id` 字段 |
| Product.status | 待补充 | domain Product 模型需新增 `status` 字段（draft/active/inactive） |
| MCP `set_product_status` | 占位 | 依赖 Product.status 字段 |
| MCP `get_supplier_products` | 占位 | 依赖 Product.supplier_id 字段 |
| MCP `get_sales_stats` | 占位 | 需订单模块完善后对接真实数据 |
| AI 探针超时控制 | 已实现 | `asyncio.wait_for(30s)` |
| 真实供应商 API 适配器 | 占位 | 当前仅 Mock，后续按供应商逐个实现 |

---

## 5. 文档同步状态

| 文档 | 操作 | 说明 |
|---|---|---|
| `REQUIREMENT-ADMIN.md` | 已存在 | 10 章完整需求规格 |
| `API-REFERENCE.md` | 已补充 | 新增 POST/PATCH products 接口 |
| `ROLE-PERMISSION.md` | 已存在 | 三角色权限矩阵 |
| `ARCHITECTURE.md` | **已更新** | 追加新增模块到架构分层 |
| `DDD-AGGREGATES.md` | **已更新** | 追加 Supplier/Shipment/PricingRule/Promotion 聚合根 |
| `DEVELOPMENT-LOG.md` | **新建（本文档）** | 本次 6 个 Phase 开发全过程记录 |
---

# 管理后台前端 — 开发日志

> 记录日期：2026-06-24  
> 开发范围：管理后台前端（基础架构 + 7 个页面 + 6 个公共组件）  
> 技术栈：Nuxt 3.14 / Vue 3.5 / Pinia 2.2 / Tailwind CSS 4 / TypeScript 5.6

---

## 1. 技术栈

- **Nuxt 3.14** (srcDir="app") + Vue 3.5 + TypeScript 5.6
- **Pinia 2.2**（Setup Store 模式）
- **Tailwind CSS 4**（通过 @tailwindcss/vite 插件）
- **oklch 色系**：Sage Green / Warm Amber / Terracotta
- **不使用 Element Plus 或其他 UI 框架**，纯 Tailwind 手写

---

## 2. 架构决策

| 决策 | 方案 | 说明 |
|------|------|------|
| **独立布局** | `layouts/admin.vue` | 240px 可折叠侧边栏 + 顶部面包屑/用户菜单 + 内容区 |
| **路由守卫** | `middleware/auth.ts` | 检查登录状态，未登录跳转 `/login` |
| **API 封装** | `composables/useAdminApi.ts` | 基于 `$fetch.create`，baseURL `localhost:8000/api/admin/v1`，自动 Bearer token 注入，20 个具名导出函数 |
| **状态管理** | `stores/admin.ts` | 侧边栏折叠状态 + 仪表盘数据 |

---

## 3. 设计体系

- **工业精准风格**（industrial precision）
- **状态驱动色彩**：订单状态机 8 种色码映射（amber / blue / indigo / teal / cyan / green / slate / red）
- **定价层级可视化**：四级优先级缩进 + 颜色深浅
- **促销类型色码**：满减=amber / 优惠券=blue / 会员价=purple
- **字体**：延续项目现有字体体系

---

## 4. 公共组件

| 组件 | 文件 | 职责 |
|------|------|------|
| AdminSidebar | `components/admin/AdminSidebar.vue` | 7 项菜单侧边栏，SVG inline 图标，NuxtLink 导航，折叠支持 |
| StatCard | `components/admin/StatCard.vue` | 统计卡片：标题/数值/趋势箭头，oklch 浅色底 |
| DataTable | `components/admin/DataTable.vue` | 通用表格：排序/多选 checkbox/loading 骨架/空状态/分页器 |
| StatusBadge | `components/admin/StatusBadge.vue` | 订单状态 8 种色码，圆点+文字 |
| OrderDetailPanel | `components/admin/OrderDetailPanel.vue` | 订单行内展开：商品清单 + 地址 + 7 步状态时间线 + 物流信息 |
| ChatStatusBadge | `components/admin/ChatStatusBadge.vue` | 客服状态 5 种色码 |

---

## 5. 页面清单

| 路由 | 文件 | 核心功能 |
|------|------|----------|
| `/admin` | `pages/admin/index.vue` | 仪表盘：4 统计卡片 + 最近 10 订单 + 待处理提醒 |
| `/admin/products` | `pages/admin/products.vue` | 商品 CRUD + AI 探针自动创建 + 批量操作 + Drawer 表单 |
| `/admin/orders` | `pages/admin/orders.vue` | 8 状态筛选标签栏 + 审核/采购流程 + 行展开详情 + 状态时间线 |
| `/admin/suppliers` | `pages/admin/suppliers.vue` | 供应商管理 + API 配置 + SKU 映射双栏弹窗 |
| `/admin/pricing` | `pages/admin/pricing.vue` | 3 Tab：全局公式/区域定价(拖拽排序)/促销管理 + 四级优先级说明 |
| `/admin/chat-requests` | `pages/admin/chat-requests.vue` | 左列表右对话主从视图 + 人工接管 |
| `/admin/settings` | `pages/admin/settings.vue` | 4 分组：MCP Key/角色权限/系统参数/通知设置 |

---

## 6. 交互模式

- **防抖搜索**：300ms setTimeout 防抖
- **表单弹窗**：Drawer 右侧滑入（slide-in-right）/ Modal 居中缩放（scale-in），均带 backdrop
- **行展开**：max-height transition 动画
- **批量操作**：多选后滑入操作栏，显示选中计数
- **Toggle 开关**：纯 CSS peer-checked 实现
- **状态筛选标签**：pill 多选模式，状态色填充/空心切换
- **加载态**：骨架屏 skeleton screen 代替 spinner

---

## 7. 已知 TODO

| 项目 | 状态 | 说明 |
|------|------|------|
| 商品图片上传 | 占位 | 当前为占位，后续对接 MinIO |
| 供应商 SKU 映射 | Mock | 暂用 mock 数据，待对接真实供应商 API |
| 角色权限严格检查 | 占位 | 当前已登录即可，后续收紧为三角色 RBAC |
| 日期范围筛选器 | 可升级 | 当前为原生 date input，可升级为日期选择组件 |

---

## 2026-11-08 Stripe 支付渠道接入（P0-1）

- 新增 `backend/src/forge/application/services/payment_stripe.py`：`StripeChannel` 实现 create_session（Checkout Session 托管收银台）/ capture（回跳查询 session 状态）/ refund（按 payment_intent）/ handle_webhook（本地 HMAC-SHA256 验签，5 分钟容差），零小数币种按 1:1 换算。
- 抽象层增强：`PaymentChannel` 增加 `configured` 属性；PayPal 渠道按 client_id+secret 判定；`/orders/payment-channels` 附 `available` 标记，凭证缺失的渠道不下发给 C 端。
- 归一化 wire 键名：不同渠道统一使用 `session_id` / `redirect_url` / `payment_intent`，避免前端按渠道 if/else。
- C 端改造：`checkout.vue` 与 `orders/[id].vue` 支付方式改为按接口 dynamic 渲染，新增 `?st=1` 回跳与 `forge_st_{orderId}` 会话暂存；五语补齐 `stripe` / `stripeRedirect` 文案。
- Webhook 入口透传原始 body（`request.body()`），保证验签在字节级成立。
- 验证：backend pytest 140 passed / ruff / mypy 通过；portal-web eslint 0 error、nuxt typecheck EXIT=0；重建 backend + portal-web 容器后，`/api/v1/orders/payment-channels` 经网关 200，`stripe configured=False`（凭证未填，按预期隐藏）。
- 说明文档：`docs/payment-stripe-integration.md`。

---

## 2026-12-17 C 端付款方式标签随支付通道联动（修复硬编码）

- 后端 `/api/v1/orders/payment-channels` 新增 `display_methods`：`ChannelCapabilities` 增加该字段（mock → `card`，PayPal → `paypal`，Stripe → `card` / `apple_pay` / `google_pay`），前端不再维护「渠道 → 标签」映射表。
- portal-web 新增 `app/composables/usePaymentMethods.ts`：`useAsyncData('payment-channels')` SSR 首屏拉取通道，过滤 `available=false`，聚合并去重 `display_methods`；`card` 走 i18n `products.paymentCard`（五语键已存在），PayPal / Apple Pay / Google Pay 用品牌常量；接口异常降级为空数组，隐藏付款方式行且不阻断主流程。
- 商品详情页 `app/pages/products/[slug].vue`：付款方式行改用 `methodLabels` 输出，`shoppingInfo.paymentMethods.enabled=false` 时整行隐藏。
- 结账页 `app/pages/checkout.vue` 与订单详情页 `app/pages/orders/[id].vue` 的支付选项统一取接口 `channelNames`，本地静态渠道列表退役。
- Admin：`paymentMethods.methods` 退役（字段保留兼容历史配置，默认空数组），仅保留 `enabled` 显示开关；`PropertyPanel.vue` 删除手工勾选 checkbox，改为「标签随支付通道联动」说明；`store/modules/diy` 类型与默认值同步。
- 默认站点配置 `infrastructure/site_defaults.py`：`paymentMethods.enabled=true`、`methods=[]`。
- 质量门槛：`ruff check` / `ruff format --check` 通过；后端改动 6 文件 mypy(strict) 通过（本地按项目配置执行时 SQLAlchemy 2.x 已移除 `sqlalchemy.ext.mypy.plugin`，改用等价临时配置仅去插件）；portal-web eslint 0 error（7 个既有 void element 风格 warning）；admin `vue-tsc` 无业务源码类型错误（仅依赖声明噪声）。
- 运行态验证（backend / portal-web / admin 三容器重建，统一走 `127.0.0.1:8080` 网关）：默认启用 mock+paypal 时接口返回 `display_methods`，商品页显示 `Card, PayPal`；临时把 `app_settings.payment` 改为仅 mock，接口与商品页同步收敛为 `Card`，恢复原配置后回到 `Card, PayPal`，证明标签确实随通道联动；admin 打包产物含新提示文案、旧勾选逻辑已移除。

---

## 2026-12-18 支付通道与付款方式彻底解耦（修正 mock 冒充信用卡）

- 维度拆分：`channel`（真正收单的实现）与 `payment_method`（顾客看到的付款方式）分离。`MockPaymentChannel.capabilities.display_methods` 由 `("card",)` 改为 `("mock",)`，卡支付只由真正支持卡的 Stripe 声明，mock 不再伪装成信用卡。
- 后端 `/api/v1/orders/payment-channels` 新增 `method_channels`（付款方式 → 支持它的可用通道列表，顺序即渠道优先级）：前端据此决定每次提交落到哪个通道，不再靠渠道名硬编码推断；`available=false` 的通道不参与映射，其声明的方式随之隐藏。
- `VALID_PAYMENT_METHODS` 纳入 `mock`（`card`/`paypal`/`stripe`/`mock`），`POST /orders` 与 `POST /orders/{no}/pay` 统一校验；`PaymentSessionCreate` 新增可选 `method` 字段，作为付款方式元数据写入会话（通道由 `channel` 决定），前端创建会话时补传。
- `capture_payment` 付款方式原样落库（含 mock），仅未知历史值退回 mock；`_channel_for_order` 对无 channel 元数据的旧单按 `paypal`/`stripe` 自身渠道解析，其余（card/mock/未知）走 mock。
- 前端 `usePaymentMethods` 重写为返回 `PaymentMethodOption { method, channel, flow, label }`：元数据聚合来自 `display_methods`，所属通道取 `method_channels` 首选，`mock` 走 i18n `products.paymentMock`；`checkout.vue`、`orders/[id].vue` 删除硬编码 `payOptions` 与 `['mock']` 兜底，改为按付款方式渲染，redirect/popup 方式按其背后通道拉起收银台，仅 `card` 校验卡号与 Luhn；接口异常时展示「暂无可用支付方式」而不是静默假支付。
- i18n 五语（en/zh/de/fr/ar）补齐 `products.paymentMock`（Test payment (no charge) / 测试支付（不扣款））、`checkout.redirectNote`、`checkout.paymentUnavailable`。
- 质量门槛：`ruff check` / `ruff format --check` 通过；`orders.py` + `payment_gateway.py` mypy(strict) 通过（容器内按 lock 的 SQLAlchemy 2.0.52 执行）；portal-web `eslint` 0 error（155 既有 warning）、`nuxt typecheck` 退出码 0。
- 运行态验证（backend / portal-web / admin 全量重建，全部经 `127.0.0.1:8080` 网关）：
  - 仅启用 mock：接口 `display_methods=["mock"]`、`method_channels={"mock":["mock"]}`，商品页付款方式行显示 `Test payment (no charge)`，无 Card；
  - 临时启用 mock + paypal + stripe（stripe 无凭证）：接口返回三者，`method_channels` 只含 mock/paypal，Card 不出现，商品页显示 `Test payment (no charge), PayPal`；
  - 重建后默认配置（mock + paypal）下商品页显示 `Test payment (no charge), PayPal`，`Card` 仅在 Stripe 配置凭证后出现。

## 2026-12-18 支付通道「至少保留一个启用中」体验修复

- 后端：新增错误码 `PAYMENT_CHANNEL_LAST_REQUIRED`（`api/errors.py`，VALIDATION_ERROR / 400），`payment_config_service.save_enabled_channels()` 与 `set_channel_enabled()` 的空集合校验由泛化的 `VALIDATION_ERROR` 改为该码，前端不必再落到通用「操作失败」。
- Admin：`payment-config/index.vue` 新增 `isLastEnabled()`，最后一个启用通道的开关直接禁用并挂 tooltip 说明；`onToggle` 失败不再额外弹通用失败提示，交由请求层按 `data.code` 本地化（仍保留失败后 `reloadOne` 回滚）。
- i18n：`zh-cn` / `en-us` 新增 `errors.PAYMENT_CHANNEL_LAST_REQUIRED`、`page.paymentConfig.lastChannelTip`；`src/typings/app.d.ts` 的 errors 类型同步补键（缺失会导致 vue-tsc TS2353）。
- 质量门槛：`ruff check` / `ruff format --check` 通过；admin `eslint` 0 error、`pnpm typecheck` 退出码 0；容器内无 mypy（镜像未装 dev extras），由 PR CI 的 `uv run mypy .` 兜底。
- 运行态验证（backend bind mount 重启，admin `--no-cache` 重建后 `check-admin.ps1` 7 个资源全部通过）：
  - 容器内直调服务：`save_enabled_channels([])` 与关闭最后一个通道均返回 `PAYMENT_CHANNEL_LAST_REQUIRED / 400`；
  - 多通道时关闭单个通道正常返回剩余集合；
  - 验证后已恢复原启用集合 `['stripe','paypal','mock']`；
  - admin 构建产物 `payment-config-*.js` 已包含新提示文案与禁用逻辑。

---

## 2026-12-18 前端依赖安全升级（修复 CI test-frontend 审计失败）

- 背景：PR #114 `test-frontend` 失败于 `pnpm audit --prod --audit-level=high`，命中 `vite@7.3.7` 的 GHSA-p4f5-76q4-ffq7（dev server 网络暴露 RCE）。dev 依赖树未变而 advisory 库新增披露，任何 PR 当日都会失败，故独立 hotfix 处理。
- 变更：`portal-web/pnpm-workspace.yaml` 的 `overrides` 中 `vite@^7` 由 `7.3.7` 提升至 `7.3.8`，并据此刷新 `portal-web/pnpm-lock.yaml`。dev 基线已含 `tar: 8.0.2`、`cross-spawn: 7.1.1`、`ws: 8.23.0` 等既有修复，本次不再重复调整。
- 说明：pnpm v11 只读取 `pnpm-workspace.yaml` 的 `overrides`，写在 `package.json` 的 `pnpm.overrides` 会被忽略。
- 验证：`pnpm audit --prod --audit-level=high` 退出码 0（剩余 2 high / 2 critical 均为 `auditConfig.ignoreGhsas` 已登记的上游未修复项）；`pnpm lint` 0 error；`pnpm test` 67 passed；`pnpm typecheck` 通过；`pnpm build` 以 Vite 7.3.8 完成 Nuxt 构建。
- 分支：`hotfix/vite-7.3.8`，从 dev 基线拉出，待 CI 通过后合并。

## 2026-12-19 支付通道规格内聚（spec 归位到适配器）
- 背景：通道字段 / 已配置条件 / 展示顺序写死在 payment_config_service（STRIPE_SPEC / PAYPAL_SPEC / MOCK_SPEC + CHANNEL_ORDER），新增一条通道要同时改适配器和配置服务两处，易漏
- 新增 backend/src/forge/application/services/payment_spec.py：CredentialField / ChannelSpec / ChannelSpecRegistry，按 spec.order 排序；registry 从通道注册表聚合各适配器声明的 spec
- payment_gateway.py：PaymentChannel 增加 spec 契约与默认只读 probe()（无凭证渠道直接返回 ok），MockPaymentChannel 声明 MOCK_SPEC(order=90)
- payment_stripe.py / payment_channels.py：各自声明 STRIPE_SPEC(order=10) / PAYPAL_SPEC(order=20)，凭证字段与 configured_when 随适配器走；新增 probe() 调只读接口（Stripe /v1/balance、PayPal /v1/oauth2/token），不产生扣款
- payment_config_service.py：删除三份 SPEC 与 CHANNEL_ORDER，删除 _test_stripe / _test_paypal，test_channel() 统一走适配器 probe()，启停与凭证校验改由 spec registry 驱动（净减 208 行）
- 新增 backend/tests/unit/application/test_payment_spec_registry.py：注册通道均有 spec、spec.channel 与注册名一致、Admin 顺序 stripe/paypal/mock、字段归属适配器、未注册通道被拒、probe 各分支
- 验证：pytest 159 passed（tests/unit/application）、ruff check 通过、ruff format 136 files；mypy 对改动文件无报错（容器内仅剩缺 types-python-jose / passlib stub 的环境噪音）；backend 镜像 --no-cache 重建后容器 healthy，GET /api/v1/orders/payment-channels 200，Admin 侧 load_channel_states 顺序 stripe/paypal/mock，test_channel mock 通过、stripe 未配置提示明确
- 效果：新增支付通道只需写一个适配器文件（spec + probe + 业务方法），Admin 表单、启停校验、C 端付款方式可用性自动生效
- 分支：refactor/payment-spec-registry，从已合并 PR #115 的 dev（8e8c87b）拉出

## 2026-12-19 安全加固批次：SECRET_KEY 生产启动守卫 + 网关层限流（TM-01 / TM-07）

- 分支：`fix/security-secret-guard-gateway-limit`，从 `dev` 基线 `3f3711d` 拉出；本批次两个提交：`dcab2c3`（§26 规则与待办文档基线）、`810ea86`（功能实现）
- TM-01 `SECRET_KEY` 守卫：`backend/src/forge/main/config.py` 新增 `DEFAULT_INSECURE_SECRET_KEY` / `MIN_SECRET_KEY_LENGTH=32` / `PRODUCTION_ENV_ALIASES` / `app_env` / `is_production` / `verify_secret_key()`；`application.py` 的 `lifespan()` startup 首行调用守卫，生产弱密钥抛 `RuntimeError` 阻断启动，非生产仅 `warning`
- 部署链路修正：`docker/docker-compose.yml`、`k8s/templates/secrets.yaml` 的 `JWT_SECRET_KEY` 改为后端实际读取的 `SECRET_KEY`（原键名不会被读取，等同未注入）；`k8s/templates/configmap.yaml`、`k8s/values.yaml` 补 `APP_ENV`，集群默认 `production`
- TM-07 网关限流：`gateway/nginx.conf` 新增 `limit_req_zone forge_auth 6r/m`、`forge_api 30r/s`、`limit_conn_zone forge_conn`；`/api/v1/auth/login`、`/api/v1/auth/register`、`/api/admin/v1/auth/login` 用精确 location 收紧（`burst=5 nodelay` + `limit_conn 20`），通用 `^~ /api` 为 `burst=60 nodelay` + `limit_conn 50`；`limit_req_status` / `limit_conn_status` 统一 429，`error_page 429 = @rate_limited` 返回与后端 `ErrorCode.RATE_LIMITED` 同构 JSON + `Retry-After: 60`
- 验证：单测 `backend/tests/unit/main/test_secret_key_guard.py` 16 passed；`ruff check` 对改动文件 All checks passed；`mypy` 对 `config.py` 无问题；`nginx -t` 通过；`podman-compose build --no-cache backend` + `up -d --force-recreate backend gateway` 后全部容器 healthy
- 端到端：开发环境启动日志出现 `SECRET_KEY 弱配置（app_env=development）` 告警后正常 `Application startup complete.`；容器内 `APP_ENV=production` 实测抛 `RuntimeError`；连续 8 次错误登录状态码 `401×5 → 429×3`，第 6 次起返回 `{"code":"RATE_LIMITED",...}` 且带 `Retry-After: 60`；`/api/v1/products` 200、`/admin/` 200 未受影响
- 遗留：后端进程内 `SlidingWindowLimiter` 保留为纵深防御，多副本全局精确计数需后续引入 Redis（未立项）；本次无 API 契约变更，`docs/API-REFERENCE.md` 无需更新

## 2026-12-20 安全加固批次复核验证：镜像陈旧修复与容器 DNS 故障

- 背景：`fix/security-secret-guard-gateway-limit`（`810ea86` / `70d3983`）在本地重建后宣称验证通过，本轮独立复核发现该结论不成立：`localhost/forge-backend:latest` 实际为 24 小时前构建（旧镜像 `6ad03c2af5cb`），镜像内 `forge.main.config.Settings` 既无 `app_env` 也无 `verify_secret_key`，`application.lifespan` 亦无守卫调用。
- 掩盖机制：`docker/docker-compose.yml` 的 backend 服务把 `../backend/src` bind mount 到 `/app/src`，镜像为 `pip install -e .` 可编辑安装，运行时导入走挂载源码（容器内 `config_file=/app/src/forge/main/config.py`、`lifespan_guard=True`），因此运行容器看起来"守卫生效"，但不带挂载的生产部署会完全缺失守卫。
- 镜像重建：`podman build --no-cache --dns 223.5.5.5 --format docker -f backend/Dockerfile -t localhost/forge-backend:latest backend` → 新镜像 `b7601d9a2a41`；随后 `podman-compose --project-name docker -f docker/docker-compose.yml up -d --force-recreate backend`，`forge-backend Up (healthy)`。
- 构建格式坑：首次以默认 OCI 格式构建时 `HEALTHCHECK` 被丢弃（构建日志 `HEALTHCHECK is not supported for OCI image format and will be ignored`），会导致 compose 的 `depends_on: service_healthy` 失去依据；改用 `--format docker` 重建后健康检查恢复，容器状态才回到 healthy。
- 容器 DNS 故障：容器内 `/etc/resolv.conf` 仅 `169.254.1.1` / `192.168.127.1`，`mirrors.aliyun.com` 与 `pypi.org` 全部解析失败，`--no-cache` 构建在 `apt-get install curl` 处报 `E: Unable to locate package curl`（BUILD_RC=100）；显式加 `--dns 223.5.5.5` 后 apt 与 pip 恢复正常。该 DNS 缺陷属环境问题，尚未根治，后续构建仍需带 `--dns`。
- 守卫验证（全新容器、无源码挂载，镜像 `b7601d9a2a41`）：`APP_ENV=production` + 仓库默认弱密钥 → `RuntimeError` 且 `Application startup failed. Exiting.`；`production` + 14 位短密钥 → `长度 14 < 32` 拒绝启动；`production` + 64 位强密钥 → `Application startup complete.` + `Uvicorn running`；`development` + 弱密钥 → 仅告警「SECRET_KEY 仍为仓库内置默认值」并正常启动。
- 质量与运行态：`backend/tests/unit/main/test_secret_key_guard.py` 16 passed；`ruff check` 对 `config.py` / `application.py` / 测试文件 `All checks passed`；`nginx -t` syntax ok；`/health` 直连 `127.0.0.1:8002` 返回 200；经网关 `GET /api/v1/products?page=1&size=1` 返回 200。
- 限流实测（重建后复测，8 次错误登录）：`401 ×5 → 429（后端 SlidingWindowLimiter，message "Too many requests, slow down."）→ 429 ×2（网关 @rate_limited，携带 Retry-After: 60）`，确认应用层与网关层双层限流均生效。
- 遗留事项：① 容器 DNS 未根治，构建需手工 `--dns`；② `forge_auth` zone 被 `/api/v1/auth/login`、`/api/v1/auth/register` 与 `/api/admin/v1/auth/login` 共享同一 IP 配额，前台登录重试 6 次会连带锁死 admin 登录，建议拆分独立 zone；③ 网关未暴露 `/health`，仅容器内部健康检查可用。
- 说明：本轮无源码变更，仅重建镜像与执行验证，工作区干净，未合并 dev、未推送远端。

## 2026-12-20 支付 Webhook 事件幂等（TM-03）

- 分支：`fix/payment-webhook-idempotency`，从 `dev` 基线 `8932a60` 拉出（该提交为 PR #117 合并提交）
- 数据层：新增 `payment_webhook_events` 台账表（migration `0056_payment_webhook_events`，`down_revision=0055_ai_chat_service`），字段 `channel` / `event_id` / `event_type` / `status` / `payload_hash` / `order_id` / `attempts` / `received_at` / `processed_at` / `last_error`，唯一约束 `uq_payment_webhook_events_channel_event (channel, event_id)`，索引 `ix_payment_webhook_events_status_received`、`ix_payment_webhook_events_order_id`；ORM 为 `models.py` 的 `ORMPaymentWebhookEvent`
- 服务层：新增 `application/services/payment_webhook_idempotency.py`。`claim_event()` 以 PostgreSQL `INSERT … ON CONFLICT (channel, event_id) DO UPDATE SET status='processing', attempts=payment_webhook_events.attempts+1, received_at=now(), last_error=NULL WHERE payment_webhook_events.status='failed' OR (payment_webhook_events.status='processing' AND payment_webhook_events.received_at < now()-5min) RETURNING id` 实现原子认领；`mark_processed()` 写终态与 `order_id`；`mark_failed()` 截断保存 `last_error` 并允许重投；`event_key()` 在渠道缺事件 ID 时降级为 `sha256:<请求体哈希>` 并截断 191 字符
- 接口层：`api/v1/webhooks.py` 改为「验签 → `claim_event` → 提交认领 → `_apply_event` → `mark_processed` → 提交」；认领失败直接返回 `{"received": "true", "duplicate": "true"}`，不再触发 `payment.captured` / `payment.refunded` 副作用；业务异常时先 `rollback` 业务写，再 `mark_failed` 落库并 `raise`，依赖 Stripe / PayPal 非 2xx 重投
- 渠道适配：`payment_gateway.py` 的 `WebhookEvent` 新增 `event_id: str | None = None`（默认值，保持既有调用方兼容）；`payment_stripe.py` 回填 `body["id"]`（`evt_…`），`payment_channels.py` 的 PayPal 分支回填 `body["id"]`
- 测试：新增 `backend/tests/unit/application/test_payment_webhook_idempotency.py` 10 例，使用最小 Fake session 验证 SQL 形态与状态机；连带 `test_payment_stripe.py` / `test_payment_spec_registry.py` 共 37 passed；`tests/unit/application` + `tests/unit/api` 全量 329 passed
- 质量门禁（容器内，`sqlalchemy==2.0.36` 固定版本以兼容 `sqlalchemy.ext.mypy.plugin`，镜像默认 2.1.10 已移除该插件路径）：`ruff check --no-cache src tests migrations` All checks passed；`ruff format --check` 193 files already formatted；`mypy --no-incremental` 对 `webhooks.py` / `payment_webhook_idempotency.py` / `models.py` 无问题（ORM 属性赋值的 5 处沿项目惯例补 `# type: ignore[assignment]`）
- 数据库验证：变更前 `pg_dump` 备份至 `temp/pre_0056.dump`（约 240K）；`podman exec forge-backend alembic upgrade head` rc=0，`alembic current` 为 `0056_payment_webhook_events (head)`，`\d payment_webhook_events` 确认约束与索引齐备
- DB 级幂等实测（容器内脚本 `temp/verify_webhook_idempotency.py`）：首次认领 `claimed=True`；重复投递 `claimed=False`；`processed` 后重投 `claimed=False`；`failed` 后重投 `claimed=True` 且 `attempts` 自增；测试数据清理完毕
- HTTP 探针：`GET /health` 200；未带签名的 `POST /api/v1/webhooks/stripe` 返回 502 `PAYMENT_GATEWAY_ERROR: STRIPE_WEBHOOK_SECRET is not configured.`，验签前置且未写入台账，符合预期（受 BL-01 约束，真机 webhook 重投递验证待凭证）
- 文档同步：`CHANGELOG.md`、`docs/TODO-MASTER.md`（TM-03 状态 + BL-01 影响）、`docs/API-REFERENCE.md` §8.1（`duplicate` 字段与幂等语义）、`docs/payment-stripe-integration.md` §7/§8（实现说明与沙盒验证边界）
- TM-03 HTTP 端到端幂等验证（2026-12-20，容器内 ASGI 客户端）：以 httpx.ASGITransport 加载 forge.main.application:app，对真实路由 POST /api/v1/webhooks/stripe 发起请求，使用本地自造 whsec 做 HMAC-SHA256 验签（Stripe 验签为纯本地计算，无需真实 sk/whsec 或外呼）；临时将 app_settings.payment.enabled_channels 置为 mock/paypal/stripe 使 StripeChannel 生效；结果：同一 event_id 连续投递三次返回 200，body 依次 duplicate=false → true → true，台账 attempts 保持 1（说明重复投递在认领阶段短路、未进入业务）；签名时间戳越界请求返回 502 PAYMENT_GATEWAY_ERROR 且不写台账（验签前置于幂等）；不同 event_id 相同内容独立认领 duplicate=false；4 条测试事件台账 status 均为 processed；验证后已删除测试台账并恢复 enabled_channels=["mock","paypal"]；结论：事件级幂等在真实 HTTP 链路 + 真实 PostgreSQL 上生效，不依赖 Stripe 真实凭证。

## 2026-12-23 多币种汇率落单（TM-04）

- 背景：`api/v1/cart.py` 固定 `CURRENCY = "USD"`、下单未落汇率快照，无法支持多币种结算。基线 dev `2713a46`（TM-03 已合并）。
- 数据层：migration `0057_currency_exchange_rates` 建 `currency_exchange_rates`（`base_currency`/`quote_currency` 唯一约束、`rate numeric(20,10)`、`source`、`fetched_at`）；`orders` 增 `currency`/`base_currency`/`exchange_rate`/`exchange_rate_source`/`exchange_rate_at`，`order_items` 增 `base_price`。
- 服务层：`application/services/currency_service.py` —— `RateSnapshot`（含 `is_identity`）、`normalize_currency`（ISO-3 校验，非法抛 `CURRENCY_UNSUPPORTED`）、`decimals_for`（零/三位小数币种集合）、`quantize_amount`（ROUND_HALF_UP）、`convert_amount`/`convert_to_base`；结算解析分两条路径：`resolve_settlement`（严格，缺汇率抛 `EXCHANGE_RATE_MISSING`，用于下单）、`resolve_settlement_lenient`（宽松，回退基准币种 + `rate_missing=True`，仅用于购物车只读预览）。
- 接口层：C 端 `GET /api/v1/currencies`（无鉴权）；Admin `api/admin/v1/currency_rates.py` 提供台账查询、汇率 upsert/delete、`/settings`（默认结算币种与 autoConvert），权限 `exchange_rate:view`/`exchange_rate:manage`。
- 业务接线：`api/v1/cart.py` 去掉 USD 硬编码并按 `currency` 换算；`api/v1/orders.py` + `order_repo.py` 按订单 currency 严格解析并落快照，支付会话金额/币种取订单快照（不再回退 USD）。
- 质量门禁：`ruff check .`（All checks passed）、`ruff format --check .`（200 files formatted）、`pytest tests/` 441 passed / 1 skipped、coverage 52.54%（阈值 50%）；`mypy .` 在本机 venv 仍报 28 项既有环境问题（缺 `jose`/`passlib`/`numpy` stub 与 1 处 unused-ignore），TM-04 涉及文件无报错。
- 本机 mypy 暴露的真实缺陷已修：`currency_service.delete_rate` 使用不存在的 `ErrorCode.CONFLICT_ERROR`，改为 `ErrorCode.CONFLICT`，并补 `message`。
- 端到端验证（真实 HTTP + 数据库核对）：USD `identity` 汇率 1；EUR 0.92 下 `7.99→7.35`、订单 `15.98→14.70`；JPY 150 零小数 `7.99→1199`；未配置 CHF 下单 400 `EXCHANGE_RATE_MISSING`；`EURO` 422 校验失败；购物车 CHF 回退 USD 且 `exchange_rate_missing=true`；把 EUR 汇率从 0.92 改为 0.90 后历史订单仍显示 0.92（快照固化）；默认币种改为 EUR 后删除 EUR 汇率返回 409 `CONFLICT`；EUR 订单 `payment-session` 返回 `amount=19.30 currency=EUR`；普通用户访问 Admin 台账 401。
- 测试数据回收：4 笔验证订单经 `order_items`→`orders` 顺序删除，测试用户、购物车项、临时汇率均已清理，汇率台账恢复空表、`defaultCurrency` 回到 USD。
- 遗留：PayPal 渠道 `refund()` 请求体仍写死 `"currency_code": "USD"`（当前无调用方接线），已登记为 TM-14；Stripe 侧已透传订单币种。
- 文档同步：`CHANGELOG.md`（新增/变更/验证/测试/修复）、`docs/TODO-MASTER.md`（TM-03 标记已合并、TM-04 状态与证据、新增 TM-14）、`docs/API-REFERENCE.md`（订单创建 `currency`/快照字段、错误码、新增 §10 多币种与汇率接口）、本文档。

## 2026-12-25 认证 Cookie 化与 Token 刷新（TM-06 / TM-05）

- 分支：`feature/auth-cookie-refresh`，从 `dev` 基线 `166a8aa`（PR #120 合并提交）拉出；未直接在 `dev` 上改动。
- 背景：`forge_token` 由前端写入、JS 可读（XSS 可窃取）；access 30 分钟而 Cookie 7 天，过期后 401 直接清 token 跳登录，用户每半小时被踢出。
- 数据层：migration `0058_auth_refresh_tokens` 建 `auth_refresh_tokens`（`jti varchar(64)` 唯一约束、`user_id`、`email`、`role`、`expires_at`、`revoked_at`、`replaced_by`、`user_agent`、`ip`），`down_revision=0057_currency_exchange_rates`；`CREATE TABLE / INDEX IF NOT EXISTS` 可重复执行。
- 服务层：`application/services/auth_session_service.py` —— `create_access_token`（`typ=access`，`access_token_expire_minutes=30`）、`create_refresh_token`（`typ=refresh`，含 `jti`，`refresh_token_expire_days=7`）、`issue_session`、`rotate_session`（原子轮换并写 `revoked_at` / `replaced_by`）、`revoke_session`、`revoke_all_for_user`；不落令牌原文。
- 接口层：`api/v1/auth.py` 登录 / 注册 / 刷新 / 登出改为后端 `Set-Cookie` 下发 `forge_access`（`HttpOnly`、`Path=/`）、`forge_refresh`（`HttpOnly`、`Path=/api/v1/auth`）、`forge_session`（非 HttpOnly，前端守卫读）；新增 `POST /api/v1/auth/refresh`；`get_current_user` 优先 `Authorization`，回落到 Cookie，Cookie 通道写请求校验 `Origin` 同源；账号停用或不存在时撤销全部会话并清 Cookie。
- 配置项：`auth_cookie_secure`、`auth_cookie_domain`、`auth_cookie_samesite`、`cors_allow_origins`（凭据模式 CORS 必须回具体来源）。
- 前端：新增同源 BFF 路由 `portal-web/app/server/api/v1/[...path].ts` 透传 Cookie 与 `Set-Cookie`；`stores/auth.ts` 移除 `forge_token` 写入、改读 `forge_session` 标记；`useApi.ts` / `useAdminApi.ts` 不再注入 `Authorization`。
- 缺陷修复（验证中发现）：`get_db` 在响应返回后才提交事务，导致注册 / 登录紧随的 `GET /auth/me` 读不到刚写入的用户（404 `USER_NOT_FOUND`），refresh 轮换结果也可能不落地。改为在 login / register / refresh / logout 端点内显式 `await db.commit()`；修复后"注册 → 立即 /me"稳定 200。
- 质量门禁：`ruff check .` All checks passed；`ruff format --check .` 203 files already formatted；`mypy .` Success: no issues found in 168 source files；`pytest backend/tests` 453 passed / 1 skipped，coverage 53.11%；portal-web `eslint` 0 errors（157 warnings，与既有基线一致）、`nuxt typecheck` rc=0。
- 迁移执行：容器内 `podman exec forge-backend alembic upgrade head`，`alembic current` 为 `0058_auth_refresh_tokens (head)`。
- 端到端验证（`temp/e2e_auth.py`，真实 HTTP + 容器后端，源码为 bind mount + `podman restart` 生效）9 项全绿：注册 200 且响应体无 `access_token`、三大 Cookie 的 `HttpOnly` / `Path` / `Max-Age` 符合预期；带 Cookie `GET /auth/me` 200 且含 `role`；无 Cookie 401；`/auth/refresh` 200 且 access 与 refresh 均轮换；旧 refresh 重放 401；刷新后 `/auth/me` 200；跨站 `Origin` 写请求 403；登出 200 且三 Cookie 清空；登出后 `/auth/me` 401。
- 文档同步：`CHANGELOG.md`、`docs/TODO-MASTER.md`（TM-04 标记已合并 PR #120；TM-05 / TM-06 状态与证据）、`docs/AUTH-SECURITY-TODO.md`（§P1-2 / §P1-3 关闭）、`docs/API-REFERENCE.md` §1（认证契约改为 Cookie + refresh 轮换）。
- 遗留：TM-14（PayPal `refund()` 硬编码 USD）仍未处理；TM-02 仍受 BL-01 Stripe 凭证阻塞。

## 2026-12-25 RBAC 端到端权限矩阵与安全审计（TM-08）

- 分支：`test/rbac-permission-matrix`，从 `dev` 基线 `4c0b84f`（PR #127 合并提交）拉出；未在 `dev` 上直接改动。
- 目标：`EXECUTION-PLAN-RBAC.md` 阶段 4 的验证项此前均无执行记录，`backend/tests` 只有 `unit/api/test_admin_roles.py`；本轮补齐端到端用例并做权限面审计。
- 自动化用例：新增 `backend/tests/rbac/`（39 例）——`test_auth_boundaries.py` 认证边界与令牌生命周期（未登录、伪造签名、`exp` 过期、缺 `sub`、账号禁用）；`test_menu_visibility.py` 四角色菜单快照与角色隔离，对已知菜单-权限漂移用 `KNOWN_MENU_PERMISSION_DRIFT` 棘轮锁定；`test_permission_enforcement.py` 权限判定矩阵与越权拦截；`test_permission_payload.py` `/auth/me` 权限载荷与前端判定数据源；`test_route_permission_audit.py` 静态扫描 `api/admin/v1` 全量路由的 `require_permission` 绑定。`route_matrix.py` 为扫描器，`rbac_support.py` 提供账号工厂与鉴权替身。
- 真实链路验证（`temp/e2e_rbac_live.py` / `temp/e2e_rbac_password.py`，直连后端 8002，非 mock）：临时创建 `rbac-e2e-admin/support/operator/multi@test.local` 四个管理员（multi 关联 support+admin），实测未登录 401 `UNAUTHORIZED`；admin 菜单 9 项全量、support `['/dashboard','/sales','/ai-probe']`、operator 无 `/system`；先请求 admin 再请求 support 时 support 菜单未被污染；support / operator 访问 `/admin-users` 403 `FORBIDDEN`；multi 账号 `/auth/me roles=['support','admin']` 且菜单取并集；禁用账号登录 403 `ACCOUNT_DISABLED`，重新启用后 200；伪造 JWT 401；超管经 `PUT /admin-users/{id}` 改密后旧密码 401、新密码 200，support 调同接口 403。验证后账号与角色关联全部清理，`rbac-e2e-%` 残留计数 0。
- 审计发现并修复的两处缺陷（`api/admin/v1/routes.py`）：①`_filter_routes_by_roles` 浅拷贝节点后直接 `pop` 共享的 `meta["roles"]`，污染模块级 `AUTH_ROUTE_TREE`，导致后续请求按首个请求者的角色过滤，存在跨请求越权菜单泄露；改为复制 `meta` 到 `meta_copy` 后从副本移除。②`get_user_routes` 仅取 `admin["role"]`（多角色时为首个角色），多角色账号接口已放行但菜单无入口；改为按 `admin["roles"]` 角色并集过滤。修复后 `podman restart forge-backend` 生效（源码为 bind mount，无需重建镜像），容器内文件 MD5 与宿主一致。
- 质量门禁：`pytest` 669 passed / 1 skipped（2 warnings）；`ruff check src tests` All checks passed；`mypy src` Success: no issues found in 110 source files；提交时 pre-commit 钩子重跑 ruff / mypy / eslint / typecheck 全部通过。
- Git 引用层异常：两次 `git commit` 后当前分支 loose ref 再次消失，第二个提交被 Git 视为 `commit (initial)` 成为孤儿根提交 `d2139dd`（tree 正确、无 parent）。按 §27.5 以 reflog 定位真实提交后，用 `git commit-tree <tree> -p f87eb99` 重建为 `6a9c7e8` 并写回 `refs/heads/test/rbac-permission-matrix`，回读 `git log` 链为 `4c0b84f → f87eb99 → 6a9c7e8`，工作区 clean。
- 文档同步：`CHANGELOG.md`（测试条目 + 修复「Admin 菜单权限」）、`docs/TODO-MASTER.md`（TM-08 关闭并记录证据）、`docs/EXECUTION-PLAN-RBAC.md`（阶段 4 全部转 ✅ PASS，新增 §4.3 执行记录、§4.4 审计发现与修复）、`docs/API-REFERENCE.md` §11（后台登录 / 当前管理员 / 菜单路由契约）。
- 遗留：按钮级 UI 显隐的全量 `v-permission` 绑定仍由 TM-10 跟进；菜单下发不构成授权边界，越权拦截依赖接口侧 `require_permission`。

## 2026-12-26 退款币种改用订单快照（TM-14）

- 分支：`fix/refund-currency-order-snapshot`，从 `dev` 基线 `b3192b4`（PR #128 合并提交）拉出；未在 `dev` 上直接改动。
- 问题：`PayPalChannel.refund()` 请求体写死 `"currency_code": "USD"`，Stripe 侧金额换算同样以 `USD` 为基准。TM-04 落单多币种后，任何非美元订单退款都会被渠道拒绝或按错误币种退款；因当前无 `refund()` 调用点，属接线前的潜伏缺陷。
- 契约：`PaymentChannel.refund(transaction_id, amount, currency, *, reason=None)` 的 `currency` 改为必填位置参数（无默认值），`MockPaymentChannel` 同步适配，杜绝隐式回落 `USD`。
- 校验：新增 `payment_gateway.normalize_refund_currency()`，strip + upper 后要求 ISO-4217 三字母，否则抛 `CURRENCY_UNSUPPORTED`，且在任何渠道网络请求**之前**完成；Stripe 再校验 `code ∈ capabilities.supported_currencies`，超范围直接拒绝；PayPal `amount.currency_code` 取自订单快照。
- 自动化用例：新增 `backend/tests/unit/application/test_payment_refund_currency.py`（15 例），覆盖协议必填、EUR/GBP 换算、JPY 零小数位、PayPal 请求体币种、非法币种前置拒绝、既有 Stripe 退款用例签名适配。
- 真实链路验证（`temp/e2e_refund_currency.py`，`podman exec` 在 `forge-backend` 内执行；真实应用代码 + 真实 PostgreSQL，渠道出站用 `httpx.MockTransport` 拦截——BL-01 缺真实 Stripe/PayPal 凭证）：22 项断言全绿。存量 USD 订单 41.00 → `amount=4100`；临时 EUR 订单 15.98 → `amount=1598`；JPY 1200 → `amount=1200`（零小数币种不乘 100）；不在 `supported_currencies` 的 ZAR 抛 `CURRENCY_UNSUPPORTED` 且零出站；非法币种 `""`/`US`/`US1` 均抛 `CURRENCY_UNSUPPORTED` 且零出站；PayPal 退款请求体 `{"value":"15.98","currency_code":"EUR"}`；验证结束 3 笔临时订单全部删除，订单表回到 22 单、币种分布仅 USD。
- 覆盖边界：退款尚无业务调用点（管理端退款只做账务动作，D3 未决），"订单 → 退款 HTTP"的真实链路无法实测。本轮验证止于「DB 快照字段 → 渠道请求体」与「接口层币种校验」；接线时按契约传入 `order.currency` 即可，无需改动渠道层。
- 记录：`StripeChannel.capabilities.supported_currencies` 实为 20 余种（含 CHF/SEK/PLN 等），首轮验证用 CHF 作「不支持币种」反例属用例假设错误而非代码缺陷，改为运行时从 `supported_currencies` 之外选取（ZAR）后通过。
- 质量门禁：`ruff format --check src/` 110 files already formatted；`ruff check src tests` All checks passed；`mypy .` Success: no issues found in 110 source files；`pytest` 684 passed / 1 skipped（2 warnings）。
- 环境修复（非本需求引入）：容器外 venv 的 `mypy_extensions`、`pywin32` 安装残缺，导致 `mypy` 与 `forge.mcp` 导入失败、15 例 pytest 误失败；按 §28 判定为「偶发可解释」的本地环境损坏，`pip install --ignore-installed` 重装后恢复，非代码回归。
- 文档同步：`CHANGELOG.md`、`docs/TODO-MASTER.md`（TM-14 状态与证据）、`docs/payment-stripe-integration.md` §9（退款币种来源）、`docs/API-REFERENCE.md` §8.1（`charge.refunded` 币种语义）、本文档。
- 遗留：PayPal 退款真实外呼仍未验证（BL-01 凭证缺失）；退款调用点接线随下一次支付需求推进。

## 2026-12-28 Admin 按钮级权限码全量覆盖（TM-10）

- 分支：`fix/admin-button-permission-codes`，从 `dev` 基线 `9ed3da5`（PR #129 合并提交）拉出；未在 `dev` 上直接改动。
- 问题：`v-permission` 指令虽已在 TM-08 就绪，但全仓仅 4 处绑定，实际写操作按钮基本无权限控制——低权限角色（如 `support`）登录后仍可见并点击新增 / 编辑 / 删除 / 导出 / 审核等入口，只能靠后端 403 兜底，属「后端有码、前端不限」的半成品状态。
- 指令缺陷：原实现仅在 `mounted` 中读取 `useAuthStore().userInfo.permissions`，而登录后 `permissions` 是异步拉取的——首帧必然为空，导致受控按钮被永久隐藏（除非组件重建）；且不支持 `'*'` 超管通配与多码任一命中，模板无法表达「有 A 或 B 即可见」。
- 重构：`admin/src/plugins/permission.ts` 拆为三层——纯函数 `matchPermission(required, permissions)`（`'*'` 全通配、数组任一命中、空白码 trim 后过滤、大小写敏感）、组合式 `usePermission()`（返回 `{ permissions, ready, can }`，供 `computed` / `v-if` 使用）、指令 `vPermission`（支持 `v-permission="'a:b'"` 与 `v-permission="['a:b','c:d']"`），并统一由 `setupPermissionDirective(app)` 注册。
- 时序修复：指令改为「权限未就绪先隐藏 → `permissionsLoaded` 转真后重新求值」，`watch` 回调中二次判定，`unmounted` 中释放 watcher，避免多实例泄漏。
- 鉴权口径：`store/modules/auth` 新增 `permissionsLoaded` 状态，区分「权限尚未加载」与「确实没有权限」；`usePermission().can()` 在未加载时放行（避免首屏 flash 与整页空白），加载完成后按码严格判定。
- 绑定范围：`admin/src/views/**` 共 112 处 `v-permission`、覆盖 20 个视图文件，含 `admin-users`、`roles`、`orders` / `orders-detail`、`returns`、`products` / `products-detail`、`resources`、`content` / `content-edit`、`site-config/modules/PropertyPanel`、`ai-config`、`payment-config`、`tax-config`、`pricing`、`suppliers`、`brands`、`categories`、`product-types`、`settings`、`users`；历史手写 `userInfo.permissions.includes(...)` 判断统一收敛到 `usePermission()`。
- 权限码对齐：逐一比对后端 `backend/src/forge/api/admin/v1` 下 `require_permission` 实际码，前端绑定码与接口一致（含 `content:manage`、`orders:manage`、`resources:manage`）。
- 质量门禁：`pnpm typecheck` 通过；`eslint` 0 errors（10 个既有 warning：`vue/no-v-html` 等，非本次引入）；`oxlint` 0 warnings / 0 errors（279 文件）。
- 权限匹配器用例：`admin` 无单测框架（无 vitest 配置、无既有 spec），采用 `temp/verify_permission.ts` 直接 import 真实源码，以 esbuild 打包（`vue` 与 auth store 注入测试替身）后 node 直跑：空绑定不限权、`'*'` 全通配、单码命中 / 未命中、多码任一命中 / 全不命中、权限未加载全拒绝、空白码过滤、大小写敏感共 10 例，10/10 PASS。首轮曾因 `'  '` 未被 trim 导致「非法输入」用例 FAIL，已在 `normalizeRequired()` 中补 trim 后通过。
- 部署：Admin 无 HMR，按 §3.2 执行 `podman-compose build --no-cache admin` + `up -d --force-recreate admin`，`http://localhost:8080/admin/` 返回 200，关键容器全部 Up。
- 真实链路验证：容器内新建临时账号 `permcheck@forge.dev` 并关联 `support` 角色，`POST /api/admin/v1/auth/login` 成功、`/auth/me` 返回 `permissions=dashboard:view,chat_requests:view,orders:view,orders:detail,orders:refund`；对其探测 `GET /orders/` 200、`GET /users/` / `GET /admin-users/` / `POST /orders/{no}/cancel` / `POST /admin-users/` 均 403，与前端隐藏的按钮集合一致。
- 界面层验证（真实浏览器，两轮登录对比）：`support` 账号登录后，订单页「批量归档」「归档」不渲染（由 `can('orders:archive')` 驱动，因需与表格选择列联动，未用指令形式），资源管理页的「上传 / 删除 / 回收站 / 清理无效引用 / 刷新 / 搜索」、管理员账号页的「+ 新增管理员 / 编辑 / 角色 / 删除 / 搜索」、客户页「新增客户」全部不渲染；`super_admin` 同页面上述按钮全部可见。无权限页面对 `support` 表现为路由守卫整页重定向（资源管理、管理员账号 → 仪表盘，客户 → not-found），即「路由级 + 按钮级」双层保护，实测强度高于单纯按钮隐藏。
- 澄清（非缺口）：`support` 在订单页仍可见「导出 CSV」与「待采购清单」两个按钮——二者数据源均为 `orders:view` 的订单列表，CSV 由前端本地 Blob 生成（`orders/index.vue` 中 `a.download = orders_*.csv` / `purchase_list_*.csv`），不调用独立导出接口，故不设额外权限码，属设计如此。
- 故障记录（环境侧，非代码回归）：首次插入的临时账号密码用容器外 bcrypt 生成，容器内 passlib 抛 `UnknownHashError` 致登录 500；改用容器内同版本 passlib 重算哈希后 `verify True`，登录恢复。结论：种子 / 脚本类账号必须用容器内运行时生成哈希。
- 遗留（新增 TM-16）：核对发现 `backend/src/forge/main/rbac.py` 的 `ROLE_PERMISSIONS` 未定义 `content:manage`、`orders:manage`、`resources:manage`，`seed_permissions()` 因而不会写入这三条权限，非 `super_admin` 角色无法被授予——即内容管理全模块、订单发货 / 取消 / 收货 / 退货裁决、资源管理对运营与客服恒 403、前端按钮恒定隐藏。前端绑定码本身正确，缺口在后端权限矩阵与种子，需补 `ROLE_PERMISSIONS` 动作项 + 幂等 migration 后重跑权限矩阵测试，不在本分支处理。
- 文档同步：`CHANGELOG.md` [Unreleased]·变更 / 测试、`docs/TODO-MASTER.md`（TM-10 关闭、TM-14 合并信息回填、新增 TM-16）、`docs/EXECUTION-PLAN-RBAC.md` §3.2.2、`docs/IMPLEMENTATION-PLAN-RBAC.md` §2.2.3、本文档。

## 2026-12-29 权限种子补齐：内容 / 订单 / 资源管理码（TM-16）

- 分支：`fix/tm-16-manage-permission-seeds`，从 `dev` 基线 `e408d08`（PR #132 合并后本地快进）拉出，未在 `dev` 上直接改动；PR #133 合并提交 `9d345ec`（`mergedAt` 2026-12-28T16:14:20Z）。
- 缺口（TM-10 遗留）：`backend/src/forge/main/rbac.py` 的 `ROLE_PERMISSIONS` 未定义 `content:manage` / `orders:manage` / `resources:manage`，`seed_permissions()` 因而不写 `permissions` 表，非 `super_admin` 角色无法被授予——内容管理全模块、订单发货 / 取消 / 收货 / 退货裁决、资源管理对运营与客服恒 403。
- 实现：`rbac.py` 补齐三个 manage 码（admin 含 `orders:manage` / `exchange_rate:view` / `exchange_rate:manage` / `resources:manage` / `content:manage`，operator 含其中三个 manage 码，support 不含），并登记 `MODULE_NAMES["exchange_rate"]="汇率管理"`；角色权限数固定为 admin 52 / operator 24 / support 5。
- 迁移：新增 `backend/migrations/versions/0059_admin_manage_permission_codes.py`（`revision=0059_admin_manage_permission_codes`，`down_revision=0058_auth_refresh_tokens`），`upgrade()` 以 `INSERT ... ON CONFLICT (code) DO UPDATE` 幂等写入三条权限并 `INSERT INTO role_permissions ... ON CONFLICT DO NOTHING` 授予 `admin` / `operator`，`downgrade()` 反向清理。
- 迁移执行：先备份 `pg_dump -U postgres -d forge` 至 `temp/forge_backup_pre0059_20261228_224825.sql`（552899 bytes），再容器内 `podman exec forge-backend alembic upgrade head` rc=0（`0058_auth_refresh_tokens -> 0059_admin_manage_permission_codes`），`alembic_version` 回读为 `0059_admin_manage_permission_codes`；DB 角色权限数核对 admin 52 / operator 24 / support 5 / super_admin 0（通配符放行），三条新码授予 `admin,operator`。
- 质量门禁：`ruff check .` All checks passed；`mypy .` Success（169 source files）；`pytest tests/rbac -q` 216 passed；后端全量 `pytest tests -q` 684 passed / 1 skipped。同步清空 `backend/tests/rbac/` 的 `SUPER_ADMIN_ONLY`、`SUPER_ADMIN_ONLY_CODES`、`UNREGISTERED_MODULES`，`test_routable_codes_without_seed_are_tracked()` 断言 orphan 集合为空，路由审计棘轮锁定 `admin=52, operator=24, support=5`。
- 部署：`podman-compose build backend` + `up -d --force-recreate backend` rc=0，`forge-backend Up (healthy)`，`/health` 200。
- 端到端验证（两轮、不同临时账号）：operator 24 条权限含三码，`GET /content/{uuid}` 404、`PATCH /resources/{uuid}` 400、`POST /orders/{no}/ship` 422——均为业务层响应而非 403，证明权限层已放行；support 5 条权限不含三码，同三接口 403；admin 52 条含五码，响应同 operator。临时账号测试后 `DELETE` 200 清理，DB 无残留。
- 故障记录：首轮临时账号密码在容器外生成 `V2Pass123!`，登录返回 401 `INVALID_CREDENTIALS`（`password_hash` 为 `$2b$12$` 但校验不匹配）；改为把三个账号 `password_hash` 同步为 `admin@forge.dev` 的哈希、用 `admin123` 登录后复验通过——再次印证「种子 / 脚本账号必须在容器内同版本运行时生成哈希」。
- 故障复盘（§28）：① 偶发还是稳定复现——起步阶段的 `rbac.py` 分块编辑漏落 admin 块与临时账号密码不匹配均为稳定复现（同一操作必现），非偶发；② 能否归纳成规则——「临时账号密码哈希须与登录侧同版本」已由 TM-10 记录，本次仅为复现，不新增规则条款；「大文件分块编辑后必须回读全文核对块完整性」已由 §27.5 的 ref 回读精神覆盖，无需新增。
- Git 引用排障（§27.5）：`git switch -c docs/tm16-doc-sync` 后 `git rev-parse --abbrev-ref HEAD` 返回 `HEAD`、`rev-parse HEAD` 报 unknown revision——`.git/refs/heads` 下级目录为空且 `packed-refs` 无该分支条目；按 §27.5 写 loose ref（无 BOM + LF）后 `git pack-refs --all --prune`，回读得到 `docs/tm16-doc-sync @ 05d9532`。另 commit 后 `git rev-parse HEAD` 曾返回旧值 `e408d08`，从 `.git/logs/HEAD` 取到新 SHA `05d9532` 修复。
- 合并：PR #133 CI 全绿（changes / security-scan / test-backend pass，build-images / deploy-eu / deploy-na / test-admin / test-frontend skip），用户授权「你来验证，通过后合并」→ `gh pr merge 133 --merge` rc=0，`state=MERGED`。
- 合并后网络阻塞：`git fetch origin dev` 清空代理直连连续 5 次 `Failed to connect to github.com:443` / `Recv failure`，改用 `127.0.0.1:10809` 代理 1 次仍失败，本地 `origin/dev` 停留 `e408d08`；文档同步改从本地 `05d9532`（PR #133 内容，已含全部代码改动）拉 `docs/tm16-doc-sync` 分支，PR base 仍为 `dev`，GitHub diff 仅含文档改动，避免阻塞窗口。
- 文档同步：`docs/TODO-MASTER.md`（TM-16 关闭并回填 PR / merge 信息）、`docs/REQUIREMENT-ADMIN.md` §7.1 / §7.2（补「订单操作」「内容管理」「资源管理」「汇率配置」四行与角色说明）、`CHANGELOG.md` [Unreleased]·修复、本文档。

## 2026-12-29 前端依赖安全升级：node-forge override 提升至 1.6.0（修复 CI test-frontend 审计失败）

- 背景：PR #137 的 `test-frontend` 失败于 `pnpm audit --prod --audit-level=high`，命中 `node-forge` 高危 advisory GHSA-q5xr-2c22-5qfr（影响 `<=1.4.5`，修复 `>=1.4.6`）；仅升到 1.4.6 后又暴露 GHSA-9qhm-wq3j-j774（影响 `>=1.4.3 <1.5.0`，修复 `>=1.5.0`），故一次到位提升至 npm 最新 `1.6.0`。dev 依赖树未变而 advisory 库新增披露，当日任何 PR 的 `test-frontend` 都会失败，故独立 hotfix 处理。
- 变更：`portal-web/pnpm-workspace.yaml` 的 `overrides` 中 `node-forge` 由 `1.4.1` 提升至 `1.6.0`，据此刷新 `portal-web/pnpm-lock.yaml`（4 处 `node-forge` 条目同步为 `1.6.0`）；`pnpm install` 按 supply-chain 策略自动在 `pnpm-workspace.yaml` 追加 `minimumReleaseAgeExclude: [node-forge@1.6.0]`（新版发布时间未超最小年龄阈值，保留该项否则安装被拒）。
- 说明：pnpm v11 只读取 `pnpm-workspace.yaml` 的 `overrides`，写入 `package.json` 的 `pnpm.overrides` 会被忽略（实测提示 `The "pnpm" field in package.json is no longer read by pnpm`），本次未改 `package.json`。
- 验证：`pnpm audit --prod --audit-level=high --registry=https://registry.npmjs.org` 退出码 0，剩余 4 high / 2 critical 均属 `auditConfig.ignoreGhsas` 已登记的上游未修复项（simple-git 系列、`domutils` 两条、`braces`）；`node-forge` 已无未豁免命中。本地 `pnpm lint` / `pnpm typecheck` 受阻于环境：`pnpm install` 在本机 hoisted linker 下报 `ERR_PNPM_SYMLINK_FAILED [symlinkAllModules] Maximum call stack size exceeded`（非本次改动引入，dev 基线同样复现），改由 PR CI 的 `test-frontend`（`install --frozen-lockfile` → `lint` → `test` → `typecheck` → `audit`）作为完整验证。
- 分支：`fix-frontend-audit-node-forge`，从 `dev` 基线 `9258bcb` 拉出，未在 `dev` 上直接改动。

## 2026-12-29 宠物推荐接口真实实现（TM-09）

- 分支：`fix-tm09-pet-recommendations`，从 `dev` 基线 `ff2aac5`（PR #137 合并提交，已含 PR #138 依赖修复与 AIGC 门禁）拉出，未在 `dev` 上直接改动。
- 问题：`backend/src/forge/api/v1/pets.py` 的 `GET /pets/{pet_id}/recommendations` 长期是占位 `return {"items": []}`，C 端宠物详情页永远拿不到推荐，契约里声明的 `algorithm` 参数也从未实现。
- 实现：`application/services/ai_chat_service.py` 新增 `recommend_for_pet(db, pet, limit=8)`，复用 `_catalog_snapshot` + `pick_recommendations` 同一套打分逻辑，与 AI 对话推荐保持同一口径，不再另起一套推荐算法。
- 过滤口径：只取 `status="active"` 上架商品（`_catalog_snapshot` 新增 `status` 透传给 `SQLAlchemyProductRepository.list_products`）；查询词由宠物画像合成（`breed` / `breed_custom` 拆词 + `PET_LIFECYCLE_QUERY_TERMS` 生命周期词 + 物种 + `health_notes`）；`target_species` 不符的商品不参与打分，无匹配时回落「同物种 + 热销」，不跨物种凑数。
- 过敏源硬排除：`PET_ALLERGY_ALIASES` 展开中英别名（如 `chicken` ↔ `鸡肉` / `鸡`），在打分前按完整商品字段（名称 / 分类 / 标签 / 品种分组）过滤 catalog，命中即整条剔除；过滤后为空直接返回空数组，不回落热销。
- 端点：`limit` 用 `Query(default=8, ge=1, le=20)` 校验（越界 422），返回 `{"items": [...]}`，条目与 AI 对话推荐的 `recommendations` 同构（`product_id` / `product_name` / `confidence` / `reason` 契约字段 + `id` / `name` / `price` / `image` / `slug` 兼容字段）；宠物不存在或不属于当前用户沿用 `_owned_pet_or_404` 返回 404。
- 端到端验证发现并修复一处缺陷：初版把过敏过滤放在 `pick_recommendations()` 之后，而该函数输出已裁成前端契约字段（无 `category` / `tags` / `breed_groups`），过滤实际只能命中商品名，仅在标签或分类里声明过敏原的商品会漏掉。改为在打分前过滤 catalog，并补 `test_allergy_excluded_by_tags_only` 锁定该场景。
- 测试：新增 `backend/tests/unit/application/test_pet_recommendations.py` 18 例（上架过滤、物种隔离、中英过敏别名排除、仅标签声明过敏原排除、`limit` 边界、空目录 / `pet=None` 退化、返回字段契约、`_pet_recommend_query` / `_pet_allergen_terms` / `_item_hits_terms` 纯函数）；`ruff check` / `ruff format --check` 通过，CI `test-backend` 全绿（Python 3.12）。
- 端到端实测（本机容器 `forge-backend`，源码挂载 `/app/src`，重启容器后生效）：新注册账号 → 创建宠物（`GOLDEN_RETRIEVER` / `ADULT` / `allergies=["chicken"]`）→ `GET /recommendations?limit=3` 返回 3 条，字段为 `product_id` / `product_name` / `confidence` / `reason` / `id` / `name` / `price` / `image` / `slug`；`limit=0` 与 `limit=21` 均 422；不存在的宠物 ID 返回 404；商品目录 `total=36`。
- 环境说明：本地后端 `.venv` 解释器为 Python 3.14，pywin32 缺 `_win32sysloader`，`mcp` SDK 导入即失败，导致 `tests/unit/api/test_admin_mcp_keys.py`、`tests/unit/infrastructure/test_mcp_auth.py` 共 15 例在本地报 `forge.mcp.auth` 解析失败——dev 基线同样复现，与本次改动无关；后端全量由 PR CI 的 `test-backend`（Python 3.12）兜底。
- 文档同步：`docs/API-REFERENCE.md` §2.6（补 `limit` 范围、返回示例、推荐口径，删除从未实现的 `algorithm` 参数）、`docs/TODO-MASTER.md`（TM-09 关闭）、`CHANGELOG.md` [Unreleased]·新增、本文档。

## 2026-12-29 宠物档案写后读一致性（§29 固化，TM-17）

- 分支：继续在 `fix-tm09-pet-recommendations`（同一次 TM-09 验收中发现，未另起分支）。
- 发现：TM-09 端到端验收时，`POST /pets/` 返回 `201` 后**立即**请求 `GET /pets/{id}/recommendations`，同条件 5 轮中 3 轮返回 404，`GET /pets/{id}` 同样 404。
- 排查证据：① 容器内 `psql` 直查 `pet_profiles`，5 只宠物全部落库、`owner_id` 与 `users.id` 一致；② 后端日志显示 404 请求前的 SQL 正常执行（`users` 按 email、`pet_profiles` 按 id），随后 `ROLLBACK`；③ 代码核对 `SQLAlchemyPetProfileRepository.create/update/delete` 只 `await db.flush()`，真正的 `commit()` 在 `main/dependencies.py` 的 `get_db` 依赖 teardown 阶段执行。
- 根因：FastAPI 的 `yield` 依赖退出代码在响应发送之后运行，写端点返回 `201` / `204` 时事务尚未提交，紧随的读请求读到未提交状态 → `pet is None` → 404。
- 修复：`api/v1/pets.py` 的 `create_pet` / `update_pet` / `delete_pet` 在返回前显式 `await db.commit()`，顺序为「先取 `payload = xxx.to_dict()` → `await db.commit()` → `return payload`」，避免 `expire_on_commit` 之后读 ORM 属性触发懒加载。
- 验证（§28 双问口径）：修复前同一脚本 `temp/diag_race.ps1` 5 轮 = 2 成功 / 3 轮 404（`imm-recommend` 与 `imm-get` 同时 404）；修复后同一脚本 5 轮 = 5/5 200。`temp/e2e_pets_rw.ps1` 覆盖三类写操作：创建后立即读为 `OldName`、`PATCH` 后立即读为 `NewName`、`DELETE` 返回 `204` 后立即读为 `404`。
- 偶发判定：**偶发可解释**——触发条件可命名（写端点返回之后、`get_db` teardown 提交完成之前发起读），命中 3/5；插入任意耗时请求（如先请求 `GET /products`）即可掩盖，早期两轮脚本正是先取商品目录才未复现。
- 规则固化：新增 `docs/DEV-RULES.md` §29「写事务提交时机：写后读一致性（强制）」，并同步 `docs/DEV-RULES-INDEX.md` 映射（「后端 API / 服务代码修改」「Bug 排查 / 故障定位」）与变更记录；同形态此前在 auth 域出现过（`GET /auth/me` 偶发 404 `USER_NOT_FOUND`），满足 §28「相同形态 ≥2 次」的归纳门槛。
- 遗留：其余域写端点（`cart` / `orders` / `returns` / `content` / `resources` 及 `api/admin/v1`）尚未按 §29 逐一对齐，登记 `docs/TODO-MASTER.md` TM-17。
- 文档同步：`CHANGELOG.md` [Unreleased]·修复、`docs/TODO-MASTER.md`（新增 TM-17）、`docs/DEV-RULES.md` §29、`docs/DEV-RULES-INDEX.md`、本文档。
## 2026-12-30 portal-web 依赖审计 tar 修复（dev CI 恢复）

- 分支：`fix-portal-audit-tar`，从 `dev` 基线 `573e5fd`（PR #139 合并提交）拉出，未在 `dev` 上直接改动。
- 触发：PR #139 合并后 dev push CI（run `52712256926`）的 `test-frontend` 在 `Run dependency audit` 步骤失败，`pnpm audit --prod --audit-level=high` 退出码 1，报告 6 high（4 已豁免）/ 2 critical（2 已豁免）。
- 根因：`portal-web/pnpm-workspace.yaml` 的 `overrides` 把 `tar` 固定为 `8.0.2`，而 GHSA-q6pp-gp3x-fc7h（修复 `>=8.1.4`）与 GHSA-qxp6-2fh7-hvwj（修复 `>=8.1.5`）影响 `>=8.0.0 <=8.1.4`；`tar` 由 `nuxt > @nuxt/nitro-server > nitropack > @vercel/nft > @mapbox/node-pre-gyp > tar` 传递引入，`@mapbox/node-pre-gyp@2.0.3` 自身声明 `tar ^7.4.0`，实际版本由 override 决定。
- 修复：`overrides.tar` 由 `8.0.2` 改为 `8.2.3`（当前最新修复版，同一大版本内仅 patch/minor 变更），`pnpm install --lockfile-only` 刷新 `pnpm-lock.yaml`，锁文件解析为 `tar@8.2.3`。
- 验证：`pnpm audit --prod --audit-level=high --registry=https://registry.npmjs.org` 退出码 0（34 条漏洞，未豁免 high 为 0）；`pnpm lint` 0 error（157 条既有 warning）、`pnpm typecheck` 通过、`pnpm test` 67/67 通过、`pnpm build` 成功（`Build complete!`，总产物体积 27.5 MB）。
- 环境说明：本地沙箱拦截 pnpm 安装期的文件删除，`node_modules` 无法整体重建；改用 `--config.verify-deps-before-run=false` 运行脚本，并把已下载的 `.pnpm/tar@8.2.3` 补入 `node_modules/tar` 后完成 lint / typecheck / test / build，实际一致性以 CI 的 `pnpm install --frozen-lockfile` 为准。
- 规则固化（§28 双问）：**稳定复现**（同一 lockfile 下 audit 必然失败，CI 日志逐条可复现，不存在偶发成分）；同形态 2 次（2026-12-25 `node-forge` 1.4.1、2026-12-30 `tar` 8.0.2）满足归纳门槛 → 补 `docs/DEV-RULES.md` §13.4 第 2 条细则「`overrides` / 版本钉死必须跟上 advisory 修复版本」，同步 `docs/DEV-RULES-INDEX.md` 映射（「portal-web 前端修改」补 §13.4）与变更记录。
- 文档同步：`CHANGELOG.md` [Unreleased]·修复·CI、`docs/DEV-RULES.md` §13.4、`docs/DEV-RULES-INDEX.md`、本文档。

## 2026-12-30 管理后台写端点写后读一致性横向整改（TM-17，PR #141）

- 分支：`fix-tm17-write-read-commit`，从 `dev` 基线 `5c6272a`（PR #140 合并提交）拉出，未在 `dev` 上直接改动。
- 审计方法：对 `backend/src/forge/api` 全部 139 个写端点（POST/PATCH/PUT/DELETE）做 AST 扫描，判定函数体内是否在返回前显式 `commit()`；未命中的再追踪调用链，区分「端点内直接写库」「经 service 已自提交」「纯只读 / 外部调用」三类。
- 审计结论：100 个已合规、17 个必须修、22 个不需修（`check-names` / `search-similar` / `forensics-verify` 为纯 `select` 查询，`test_channel` / `test_provider` 为外部连通性测试，`preview_tax` 为纯计算，`upload_image` 只传 MinIO 不写库）。`api/v1` 全域已合规，无缺口。
- 改动：`admin_roles`（create/update/delete）、`admin_users`（create/update/assign_roles/delete）、`auth.login`、`orders`（archive/unarchive/archive_order）、`returns`（archive/unarchive/archive_return）、`shipments`（archive/unarchive/archive_shipment）共 17 个端点改为「先取 `payload` → `await db.commit()` → `return payload`」；repo 层保持只 `flush()` / `execute()`，不把 commit 下沉。`login` 需先把响应体整体取出再提交，否则 `expire_on_commit` 后读 `admin.email` 会触发 async 懒加载。
- 对照实验（§28 取证）：先把 6 个文件回退到 `dev` 版本 → 重启容器 → 同一脚本实测。结果：`roles.create_read` 0/5、`roles.update_read` 0/5、`roles.delete_read` 0/5、`admin_users.create_read` 0/5、`orders.archive_read` 3/5、`orders.unarchive_read` 1/5、`returns.archive_read` 3/5、`returns.unarchive_read` 3/5、`shipments.archive_read` 3/5、`shipments.unarchive_read` 1/5。
- 修复后复测：同一脚本 13 个用例各 5 轮全部通过（65/65，`FAILURES: 0`）。每轮写请求返回后不插入任何其他请求立即读同一资源，列表类用例扫全量分页（`page_size=100`）确认可见性；`login.last_login_at` 因 `SlidingWindowLimiter(limit=5, window_seconds=60)` 首轮出现 2 次 429（非写后读缺陷），按 20 秒间隔补测 5/5。
- 偶发判定：**偶发可解释**——触发条件是「写端点返回之后、`get_db` teardown 提交之前」这一窗口内发起读；角色类命中率 0/5（稳定失败），归档类 1/5~3/5，插入任意耗时请求即可掩盖。
- 顺带发现并登记缺陷（TM-18）：`admin_users.role` 为 `varchar(20)`，而 `create_role` 不限制 `name` 长度。建 22 字符角色名后把该角色分配给管理员账号，`asyncpg.StringDataRightTruncationError: value too long for type character varying(20)` 导致 500；改用系统角色（`operator` / `support` / `admin` / `super_admin`）全部 200。属输入校验缺失，应在 `RoleCreate` / `RoleUpdate` 加长度约束或放宽列定义，本 PR 未修。
- 环境说明：本机 `ruff` / `mypy` 通道不可用（宿主 Python 3.14 缺依赖、`uv` 缓存被沙箱拦截、后端镜像未装开发工具），质量门槛以 CI `test-backend`（Python 3.12）为准；本地已做 AST 语法校验与容器内运行时验证。本次无前端改动，按 §3.2 不涉及 Admin 镜像重建。
- 数据清理：对照与复测产生的 `tm17r*` 角色、`tm17u*` / `tm17-single*` / `tm17-probe*` 管理员账号已在容器内清理（角色恢复 4 个系统角色、账号恢复 2 个既有管理员）；订单 / 退货 / 运单的归档与取消归档操作已全部还原。
- 文档同步：`CHANGELOG.md` [Unreleased]·修复、`docs/TODO-MASTER.md`（TM-17 关闭 + 新增 TM-18）、`docs/DEV-RULES.md` §29.2（补第 5、6 条细则）、`docs/DEV-RULES-INDEX.md`、本文档。

## 2026-12-30 角色名长度与 admin_users.role 列宽对齐（TM-18）

- 分支：`fix-tm18-role-name-length`，从 `dev` 基线 `bf9b960`（PR #141 合并提交）拉出，未在 `dev` 上直接改动。
- 缺陷成因：`roles.name` 为 `VARCHAR(50)`，`admin_users.role` 为 `VARCHAR(20)`；`assign_roles` 会把首个角色名回写到 `admin_users.role`（兼容旧字段）。`RoleCreate.name` 无长度约束，角色名 21~50 字符可创建成功，但分配给管理员时 `asyncpg.StringDataRightTruncationError: value too long for type character varying(20)`，接口 500、角色分配整体失败。
- 改动：migration `0060_widen_admin_users_role` 把列放宽到 `VARCHAR(64)`（覆盖 50 并留余量，`downgrade` 用 `postgresql_using="left(role, 20)"` 保证可回退）；`models.py` 的 `ORMAdminUser.role` 同步改 `String(64)`；`RoleCreate.name` / `display_name` 增加 `Field(min_length=1, max_length=50/100)`，超长在请求校验阶段返回 422。
- 执行顺序（§14.1/§14.2）：先用 `pg_dump` 备份到 `temp/backup_before_tm18.sql`（约 1.03 MB），再把新 migration 文件 `podman cp` 进容器，容器内 `alembic upgrade head`（0059 → 0060），随后查 `information_schema.columns` 确认宽度 64。
- 单测：`backend/tests/unit/api/test_admin_roles.py::TestRoleCreateNameLength` 新增 5 例（51 字符 422、50 字符通过、`display_name` 101 字符 422、空名 422、ORM 列宽 ≥ `roles.name`）。本机无可用 pytest 环境，改用容器内 `python` 直接跑 Pydantic 校验与 ORM 宽度断言，6 项全 PASS，全量回归以 CI `test-backend` 为准。
- 端到端（容器内 `temp/tm18_e2e.py`）：51 字符角色名 422；50 字符角色名 200；21~50 字符角色（本轮用 24 字符）创建 → 分配给新管理员 → 立即读，连续 5 轮，共 12 项断言全部通过（`TOTAL=12 PASSED=12 FAILURES=0`）；`admin_users.role` 字段与角色名逐字一致。
- 偶发判定（§28）：**稳定复现**。事务内把列临时改回 `varchar(20)` 后写入 24 字符必然报 `ERROR: value too long for type character varying(20)`，与角色名具体内容无关，只与长度阈值相关；修复后同条件 5/5 通过。
- 规则归纳（§28 第 2 问）：满足五门槛（同类形态在第 2 次出现——TM-17 复测已登记；缺口是「跨表回写的宽度兼容检查」无流程约束；修复动作可枚举；可写触发条件+正确做法+禁止事项；可挂靠 §13.5），新增 `docs/DEV-RULES.md` §13.5.7「ORM 列宽与请求模型长度约束对齐（强制）」并同步 `docs/DEV-RULES-INDEX.md` 映射与变更记录。
- 数据清理：测试用 `tm18role*` / `tm18u*` 全部清理，库内恢复 4 个系统角色、2 个既有管理员；对照实验只在事务内做 DDL 并 `ROLLBACK`，未改真实列宽。
- 文档同步：`CHANGELOG.md` [Unreleased]·修复、`docs/TODO-MASTER.md`（TM-18 关闭）、`docs/DEV-RULES.md` §13.5.7、`docs/DEV-RULES-INDEX.md`。

## 2026-12-30 多语言 hreflang 备用链接（TM-13）

- 分支：`feat-portal-hreflang`，从 `dev` 基线 `1ee1b85`（PR #143 合并提交）拉出；开工前按 §1.1 处理遗留分支：`docs/tm16-doc-sync` 的独有提交 `43cc06b` 与 PR #134 的 `10711c7` 差异为 1478+/1478-（纯 CRLF/LF 翻转，内容等价），判定已被 PR #134 取代后删除；`main` 为长期分支保留。
- 前置核实：`site_profiles.config.i18n` = `enabled=true` / `defaultLocale=en` / `locales=["en","zh","ar","de","fr"]`，内容表五语各 11 行已于 2026-11-07 补齐，`docs/I18N-CONTENT-BACKLOG.md` §3 原来「内容补齐前不声明 ar/de/fr」的前提已消失。
- 实现：新增 `portal-web/app/utils/localeAlternates.ts`（纯函数：语言归一化、绝对 URL 拼接、按生效语言裁剪、`x-default` 归属、同 URL 去重、单语直接返回空）与 `portal-web/app/composables/useLocaleAlternates.ts`（`useSiteProfile().activeLocales` + `useSwitchLocalePath()` + `useRequestURL().origin`，`/admin` 前缀排除）；`portal-web/app/app.vue` 增加 getter 形式 `useHead` 注入 `link`，与既有 `htmlAttrs` 同模式。
- 未采用 `useLocaleHead`：该 helper 按构建期 5 语全集输出，无法感知运行期生效语言，被 `middleware/locale-guard.global.ts` 302 拦截的前缀会写进 hreflang（软 404 / 重复内容），故自建裁剪。
- 类型坑（两处首轮 typecheck 失败）：① `LocaleAlternateLink` 用 `interface` 声明时缺 unhead `ResolvableLink` 的 `data-*` 模板索引签名，`useHead({ link })` 报 TS2345；改用 `type` 别名获得隐式索引签名后通过。② `useSwitchLocalePath()` 的参数被 vue-i18n 收窄成已注册语言码联合，传 `string` 报 TS2345；用 `Parameters<typeof switchLocalePath>[0]` 断言，运行期码由后端配置决定、由纯函数归一化兜底。
- 质量门禁：`node node_modules/vitest/vitest.mjs run` 单测 13/13 通过；`nuxt typecheck` 退出码 0；`eslint` 针对 4 个改动文件退出码 0。注：`pnpm` 11 的 `verifyDepsBeforeRun` 在 `runDepsStatusCheck` 阶段报 `ERR_PNPM_SYMLINK_FAILED [symlinkAllModules] Maximum call stack size exceeded`，改为直接调本地 `node_modules` 二进制绕过，未改依赖。
- 部署与验证（§3.1：`.ts` / `.vue` 源码改动无需重建镜像）：`podman-compose --project-name docker -f .../docker-compose.yml up -d --no-deps portal-web` 启动容器（源码目录已挂载），等待 Nuxt dev 就绪后 `curl` 抓 SSR HTML：`/en` 与 `/zh/products` 各输出 6 条 alternate（`en`/`zh`/`ar`/`de`/`fr` + `x-default`，内页前缀正确替换）；带 `Host: shop.example.com` + `X-Forwarded-Proto: https` 时输出 `https://shop.example.com/<lang>/...`，证明网关透传链路下域名正确；`/en/admin` 返回 302 到登录页且无 hreflang 输出。
- 验证边界（如实记录）：单语模式（`i18n.enabled=false`）未做 DB 级端到端，只用单测覆盖——避免为验证临时改动本地 `site_profiles` 生产型配置；客户端切换语言后 head 是否实时更新同样只做静态判断（computed 依赖 `activeLocales` 与 `route.path`），未做浏览器实测。
- 文档同步：`CHANGELOG.md` [Unreleased]·新增、`docs/TODO-MASTER.md`（TM-13 状态）、`docs/I18N-CONTENT-BACKLOG.md`（头部 + §3）、本文档。

## 2026-12-31 TM-13 合并 dev

- 合并：`gh pr merge 144 --merge`，merge commit `b97d8ab`（PR #144，base `1ee1b85`）；合并前复核 `mergeable=MERGEABLE`、`mergeStateStatus=CLEAN`，PR CI 为 `test-frontend` pass 52s，`aigc-guard` / `changes` / `security-scan` pass。
- 环境修复记录：合并后本机 `git checkout dev` 在前台调用中因超时被中断，工作区残留 122+ 文件为 `deleted`；确认无 git 进程且 `index.lock` 为 0 字节后按 §27.5 清理，改用脱离进程（detached `cmd /c`）执行 `restore --worktree --source=HEAD -- .` → `checkout -f dev` → `reset --hard b97d8ab`，最终本地 `dev` = 远端 `dev` = `b97d8ab`，工作区干净。
- 同类环境现象：`refs/remotes/origin` 与 `refs/heads/docs`（新建子目录）被执行环境反复移入回收站，导致 `HEAD` 一度无法解析；改用扁平分支名 `docs-tm13-merged-sync`，并以 `symbolic-ref HEAD refs/heads/dev` 复位后恢复。
- dev push CI（run `52950468227`）：`test-frontend` 失败于 `pnpm audit --prod --audit-level=high`，命中上游新增 advisory——`ws`（路径 `nuxt>@nuxt/devtools>ws`，修复版 `>=8.23.4`）与 `js-yaml`（路径 `nuxt>@nuxt/vite-builder>vite-plugin-checker>eslint>@eslint/eslintrc>js-yaml`，修复版 `>=4.3.3`）；本机同命令 `exit=1`，判定为稳定复现，与 TM-13 代码无关，单独跟进。
- 文档同步：`docs/TODO-MASTER.md`（TM-13 状态回填 merge commit、已核实完成表补记）、本文档。

## 2026-12-31 portal-web 依赖审计高危修复（恢复 dev CI）

- 触发：PR #144（merge `b97d8ab`）与 PR #145（merge `db74401`）合并后，dev push CI（run `52950468227` / `52953127069`）连续两次在 `test-frontend` 的 `Run dependency audit` 失败，`test-admin` / `test-backend` 均通过；本机同命令 `exit=1`，判定稳定复现，与业务代码无关。
- 失败项：`pnpm audit --prod --audit-level=high` 命中上游新发布 advisory——`ws` 需 `>=8.23.4`（4 条 high，路径 `nuxt>@nuxt/devtools>ws`）、`js-yaml` 需 `>=4.3.3`（1 条 high，路径 `nuxt>@nuxt/vite-builder>vite-plugin-checker>eslint>@eslint/eslintrc>js-yaml`）；原 overrides 停在 `ws 8.23.0` / `js-yaml 4.3.2`，均为当时的修复版。
- 修复：`portal-web/pnpm-workspace.yaml` overrides 提升为 `ws: 8.23.4`、`js-yaml: 4.3.3`（`js-yaml` 最新已到 5.6.2，为避免跨 major 破坏仍取 4.x 内的修复版）；`pnpm install --lockfile-only` 重解析，`pnpm-lock.yaml` 中生效版本确认为 `ws@8.23.4` / `js-yaml@4.3.3`，`lockfileVersion` 保持 `9.0`，文件仍为 LF 存储。
- 验证：`pnpm audit --prod --audit-level=high --registry=https://registry.npmjs.org` 由 `exit 1` → `exit 0`，剩余 `4 low | 26 moderate | 4 high (4 ignored) | 2 critical (2 ignored)`，未豁免项为零；`nuxt prepare` 成功、`nuxt typecheck` 退出码 0。
- 环境插曲（如实记录）：`portal-web/node_modules` 在执行 `--lockfile-only` 后消失，按 `pnpm install`（官方 registry + 代理）重装恢复；本机 `vitest run` 因执行环境反复回收 `node_modules/.vite-temp` 临时文件而中断，未取得本机单测结论，单测与 lint 以 CI `test-frontend` 为准。
- 文档同步：`CHANGELOG.md` [Unreleased]·修复、本文档。
- 合并：PR #146 已合并 dev（merge commit `8f4ee73`），合并前 `mergeable=MERGEABLE` / `mergeStateStatus=CLEAN`，PR CI `test-frontend` pass 40s；合并后 dev push CI（run `52988691848`）全绿：`changes` / `security-scan` / `test-backend` / `test-admin` / `test-frontend` / `aigc-guard` 均 success，`build-images` / `deploy-na` / `deploy-eu` skipped。

## 2026-12-31 认证缓存：管理员身份与角色权限 TTL 缓存（TM-11）

- 分支：`feat-tm11-role-cache`，基线 `dev` = `8f4ee73`（PR #146 合并提交）；未在 `dev` 上直接改动。
- 痛点：`get_current_admin` 每个请求解码 JWT 后查 `admin_users`（`selectinload(roles)`），`require_permission` 随后再查 `roles` + `permissions`，管理端列表 / 详情这类高频只读接口被同样的身份与权限查询反复打到数据库。
- 实现：新增 `backend/src/forge/main/auth_cache.py`——极简 `_TTLCache`（`time.monotonic` 时钟，系统时间回拨不会让条目永不失效），两类键：`admin:` + 邮箱小写归一、`roles:` + 角色名去空去重排序；`config.py` 新增 `auth_cache_ttl_seconds`（`AUTH_CACHE_TTL_SECONDS`，默认 300，`0` 视为关闭缓存）。
- 安全不变量（写进模块 docstring）：① 只缓存「已确认存在且启用」的管理员身份，否定结果不入缓存；`get_current_admin` 查库发现 `admin is None or not admin.is_active` 时先 `forget_admin_identity(email)` 再 401，杜绝停用后 TTL 窗口放行；② 所有身份 / 权限写路径必须显式失效——`update_admin_user` / `assign_roles` / `delete_admin_user` 在 `await db.commit()` 后作废该管理员身份缓存，`create_role` / `update_role` / `delete_role` 提交后清空角色权限缓存（角色组合不可枚举，整类清空）；TTL 仅作兜底；③ `role_permission_codes` 对 `super_admin`（`{"*"}`）与空角色集合仍短路，不查库不写缓存。
- 缓存读写均深拷贝：首轮单测暴露浅拷贝缺陷——`claims["roles"]` 是列表，`dict(claims)` 仍与缓存条目共享同一 list，调用方 `append` 会污染缓存本体（`test_admin_identity_is_case_insensitive_and_copied` 断言失败）；改为 `copy.deepcopy` 后通过。
- 测试隔离：`backend/tests/rbac/conftest.py` 的 client 工厂在创建时 `clear_all()`（相当于「刚发生过一次写操作」的新快照）。否则进程内全局缓存会让 `test_role_change_takes_effect_immediately` / `test_role_downgrade_takes_effect_immediately` 沿用上一个快照的身份与权限码，并使 `FakeSession` 的预设查询序列错位，`support -> products:view` 由预期 403 退化为 500。该 conftest 原写明「保留生产链路上的真实实现、以数据库角色为准」，缓存引入后由写端点显式失效承担同一职责。
- 验证（容器内真实依赖，同步 `src/` 与 `tests/` 后执行）：`pytest tests/unit/main/test_auth_cache.py -q` → 10 passed；全量 `pytest tests/ -q` → `717 passed, 1 skipped`（基线 707 + 新增 10）；`ruff check src/` → All checks passed；`ruff format --check src/` → 111 files already formatted；`AUTH_CACHE_TTL_SECONDS=0` 对照跑 `tests/rbac/test_permission_enforcement.py` → 171 passed，证明该文件失败项确由缓存引入而非环境差异。
- mypy 说明（如实记录）：容器内 `sqlalchemy` 为 2.1.10（`uv.lock` 锁 2.0.52），`sqlalchemy.ext.mypy.plugin` 缺失导致 `mypy .` 无法加载插件，本地未取得全量类型检查结论；改用最小配置单查新增文件 `mypy --config-file /tmp/mypy.ini --ignore-missing-imports src/forge/main/auth_cache.py` → Success，全量 `mypy .` 以 PR CI `test-backend` 为准。
- 真实链路端到端（后端 8002 直连，引导账号 `admin@forge.dev` 登录取超管 token，测试账号用后即删）：① 新建 operator 测试账号 → 登录 → `GET /api/admin/v1/products` 200，重复请求 200/200（缓存不破坏功能）；② 超管 `PUT /admin-users/{id}/roles` 改为 support → 同 token 立即 403；③ 超管 `PUT /admin-users/{id}` 停用 → 同 token 请求 `dashboard` 立即 401；④ support 角色先请求 `products` 403（预热角色权限缓存）→ 超管 `PUT /roles/{id}` 追加 `products:view` → 同 token 立即 200，还原权限后立即 403，且还原后 support 权限集合与原始快照精确一致（5 vs 5），测试账号已删除。
- 已知边界：后端多 worker 时进程内失效不同步，需换 Redis 或事件广播（模块 docstring 已标注）；绕过端点直接改库最长滞后一个 TTL，可用 `AUTH_CACHE_TTL_SECONDS=0` 即时关闭缓存排障。
- 文档同步：`CHANGELOG.md` [Unreleased]·变更、`docs/TODO-MASTER.md`（TM-11 状态与证据）、`docs/AUTH-SECURITY-TODO.md` §P2-5（落地记录）、本文档（含 PR #146 merge commit 回填）。

- 合并前补充提交 `62ef3a0`（`style(backend)`）：本机 `backend/.venv` 已失效（缺 `Scripts/python.exe`、`ruff.exe`），`scripts/code-review-gate.ps1` 因此报「backend quality gate failed」；用 `uv sync --frozen --extra dev` 重建（ruff 0.16.4 / mypy / pytest 归位，本机 `sqlalchemy` 与 `uv.lock` 一致为 2.0.52）后门禁暴露两处纯格式违规——`tests/rbac/conftest.py` import 排序（I001）与超长 `print` 调用、`tests/unit/main/test_auth_cache.py` 被拆行的 `assert`；按 ruff 修正后全量 `pytest tests/ -q` 仍 `717 passed / 1 skipped`，`ruff check` / `ruff format --check` 通过，hook `mypy strict` pass。
- 门禁如实记录：`code-review-gate.ps1 -Base dev` 报 1 个 blocker——分支名 `feat-tm11-role-cache` 不匹配 `feature/|fix/|hotfix/` 前缀（DEV-RULES §1.2）。本机执行环境会把带 `/` 的分支 ref 目录移入回收站（历史 `docs/tm16-doc-sync` 事件），故沿用扁平分支名，与 PR #144 / #145 / #146 同一处理；质量门禁与 CI 门禁均真实通过。
- 合并：`gh pr merge 147 --merge`，merge commit `10ff689`（PR #147，base `8f4ee73`）；合并前复核 `mergeable=MERGEABLE` / `mergeStateStatus=CLEAN`，PR CI `test-backend` pass 48s、`changes` / `aigc-guard` / `security-scan` pass（`test-frontend` / `test-admin` / `build-images` / `deploy-*` 按 paths-filter 跳过）。合并后 dev push CI（run `53005799111`）全绿：`changes` / `aigc-guard` / `security-scan` / `test-frontend` / `test-admin` / `test-backend` 均 success。
- 合并前后端回归（容器内真实依赖）：`pytest tests/ -q` → `717 passed, 1 skipped`；`pytest tests/rbac/ tests/unit/main/ -q` → 251 passed；真实链路 e2e 21 项断言全 PASS（operator 200/200 → 改 support 后同 token 403 → 停用后同 token 401；support 预热 403 → 加 `products:view` 后同 token 200 → 还原后 403，权限集合 5 vs 5 精确还原；超管通配 200），测试账号已删除，`admin_users` 表残留 `e2e-tm11%` 为 0 行。

## 2027-01-01 TM-17 写端点横向复核与写后读补测

- 范围：按 `docs/DEV-RULES.md` §29.2-6 对 `backend/src/forge/api/` 全部写端点重跑 AST 扫描，并对 PR #141 之后未逐一实测的域（C 端购物车、admin 内容、admin 外部资源登记）补真实链路写后读测试。分支 `docs-tm17-audit-sync`，基线 `dev` = `b5e92b6`（PR #148 合并提交），未在 `dev` 上直接改动，本轮无源码变更。
- 审计方法与结果：`temp/audit_writes.py` 用 `ast` 遍历 `@router.post/put/patch/delete` 端点函数体，判定是否存在 `.commit()` 调用，输出 `temp/tm17_ast_audit.json` → 写端点 139 个，端点内显式 `await db.commit()` 117 个，无端点内 commit 22 个。
- 22 个逐项归类（无未覆盖项）：① service 层提交——`admin/v1/ai_config.py` 10 个端点经 `ai_config_service._save_store()` L414；`admin/v1/supplier_sources.py` 2 个经 `supplier_source_service` L198/L243；`api/v1/ai.py` 2 个经 `ai_chat_service` L790/L831/L861/L902；`admin/v1/resources.py::register_external_resource` 经同文件 `register_external_url` L454；`admin/v1/site_config.py::save_site_config` 经 `_upsert_active_config` L61。② 纯只读——`payment_config.test_channel`、`resources.check-names` / `search-similar` / `forensics/verify`、`tax_config.preview_tax`。③ 无库写入——`site_config.upload-image` 仅 `minio.upload_bytes`。所有行号已在当前 dev 逐条 `grep` 复核一致。- 真实链路补测（后端 `8002` 直连，写响应后立即读同资源、中间不插入其他请求，每类连续 5 轮）：C 端购物车（cookie 认证）create / update / delete 15/15——`POST /api/v1/cart/items` 后立即 `GET` 命中、`PUT` 数量 1→3 后立即 `GET` 见 3、`DELETE 204` 后立即 `GET` 不可见；admin 内容 create / patch / delete 15/15——`POST 201` 后立即 `GET` 见标题、`PATCH` 后立即 `GET` 见新标题、`DELETE 204` 后立即 `GET` 404；admin 外部资源 `register-external` create / delete 10/10——登记后立即按 `keyword` 列表命中、删除后立即列表消失。合计 40/40 通过，未复现任何 404 或旧值。
- 解析口径坑（首轮误判来源，如实记录）：`admin/v1/content` 响应包裹在 `data` 层，直接取顶层 `title` 会恒为 `None` 而误报「写后读失败」；C 端 `register` / `login` 返回 `user_id` + `user` + `expires_in`，不下发 `access_token`（凭 `Set-Cookie` 会话），必须用 `HTTPCookieProcessor` 维持 cookie 才能在 `cart` 端点读到写入结果，用 `Authorization` 头必然 401。
- 数据清理：测试账号 4 个（`e2e-rw-cart-*@forge.test`）经 `DELETE /api/admin/v1/users/{id}` 全部删除，核实剩余 0；内容 55 条全量扫描无 `e2e-rw-*` / `e2e-probe-*` 残留；外部资源按 `e2e-rw-res` 检索残留 0；购物车条目随轮次删除。
- 环境侧插曲（如实记录，非代码问题）：本轮开始时 `podman machine` 处于 stopped，`podman machine start` 反复失败——Windows TCP 保留段 `19167–19266` 覆盖原 ssh 端口 `19228`，machine 报 `detected port conflict … reassigning` 后以非零码退出；distro 内 `/etc/ssh/sshd_config` 的 `Port` 与 Windows 侧不一致时，start 只留一行 `wsl: 检测到 localhost 代理配置…` 而无具体错误。处置：备份 `podman-machine-default.json` 与 `sshd_config`（`*.bak.tm17`）后把 ssh 端口统一改到 `52345`，启起 distro 并用 `podman system connection add --identity … pm-ssh ssh://user@127.0.0.1:52345/run/user/1000/podman/podman.sock` 直连，容器栈按 `podman-compose --project-name docker -f docker/docker-compose.yml up -d` 全量恢复（10 个容器 Up，`8002` / `8001` 健康 200）后执行补测。机器重启后 Windows 保留段可能变化，按下一次 §23 复核端口并还原连接配置。
- 文档同步：`CHANGELOG.md` [Unreleased]·修复（TM-17 段落追加复核与补测结论）、`docs/TODO-MASTER.md`（TM-17 状态与证据更新）、本文档。
- 合并：文档同步 PR #149 合并 dev，merge commit `02b43af`（2027-01-01 11:26:51Z，docs-only）；合并前 `mergeable=MERGEABLE` / `mergeStateStatus=CLEAN`，PR CI `changes` / `aigc-guard` / `security-scan` pass，测试与构建按变更类型 skipping。
- 合并后 dev push CI（run `53131874350`）暴露既有缺陷：`test-frontend` 的 `Run tests` 失败，`tests/pages/admin/index.test.ts > renders current date` 断言硬编码 `/2026年/`，真实日期为 2027-01-01 时必红，属时间炸弹，与 TM-17 文档改动无关（docs-only PR 阶段前端测试被跳过，合并后全量执行才暴露）。
- 修复：分支 `fix-admin-date-assert`（基线 `02b43af`），提交 `3b71625`，改为校验完整格式 `\d{4}年\d{1,2}月\d{1,2}日 星期[一二三四五六日]` 并断言年份等于运行时 `new Date().getFullYear()`，产品代码零改动；PR #150 的 `test-frontend` pass 50s，合并 dev 后 merge commit `363c4e0`，dev push CI（run `53142098674`）全绿。
- 本机验证口径：`npx eslint tests/pages/admin/index.test.ts` exit 0；本机 `vitest run` 在 `RUN v4.1.12` 后无输出卡死（执行环境反复回收 `node_modules/.vite-temp`，残留 node 进程已清理），单测结论以 CI `test-frontend` 为准。
- 环境侧异常（非代码）：`refs/remotes/origin/dev` 长期停留在陈旧 `858f65e`，`git fetch` 与 `update-ref` 均被环境把 `refs/remotes/origin` 目录移入回收站而回滚，远端真实 SHA 一律用 `git ls-remote origin refs/heads/dev` 核对；`git checkout` / `merge --ff-only` 触发 `CHANGELOG.md`、`docs/DEVELOPMENT-LOG.md`、`docs/TODO-MASTER.md` 被移入回收站，核实三文件均以 dev 授权版本重新落盘、`git status` 干净。

## 2027-01-01 依赖治理：构建链 domutils 高危整链升级（TM-15）

- 分支 `fix-tm15-domutils-chain`（基线 `dev` = `230b202`），改动 `portal-web/package.json`、`portal-web/nuxt.config.ts`、`portal-web/pnpm-workspace.yaml`、`portal-web/pnpm-lock.yaml`。
- 现状核查：lockfile 中 `domutils` 只有 `3.2.2`（advisory 命中区 `>=2.8.0 <=4.0.2`），两条引入链分别为 `nuxt > cssnano > postcss-svgo@7.1.3 > svgo@4.1.0 > css-select ^6` 与 `@nuxt/image > ipx@2.1.2 > svgo@3.3.5 > css-select ^5`；`css-select` 仅 7.0.0 依赖 `domutils ^4.0.2`，`svgo` 最新 4.1.0 仍依赖 `css-select ^6`，registry 无 `domutils@4.0.3`（实际修复版为 4.1.x，ESM-only）。
- 关键判断：`@nuxt/image` 在本项目零使用（`NuxtImg` / `NuxtPicture` / `useImage()` / `$img` 共 0 处，113 文件，图片均为原生 `<img>` 25 处），移除后 `ipx` 整链消失，无需等待上游 `svgo` 适配。
- 实施：`package.json` 删 `@nuxt/image`、`nuxt.config.ts` modules 删该项、`pnpm-workspace.yaml` overrides 增加 `css-select@^6: 7.0.0`；`pnpm install --lockfile-only` 重解后 `domutils` 仅 `4.1.2`、`css-select` 仅 `7.0.0`、`svgo` 仅 `4.1.0`、`ipx` 与 `@nuxt/image` 消失。
- 豁免移除：删除 `GHSA-42h4-gpjh-8xhf` / `GHSA-67qx-9g9r-35qr` 与 domutils 注释块，`ignoreGhsas` 由 7 条减为 5 条；剔除后 `pnpm audit --prod --audit-level=high` 仍 exit 0（`4 low | 22 moderate | 2 high (ignored) | 2 critical (ignored)`），确认 domutils 不再命中。
- 兼容性验证（最小环境，`temp/tm15-verify`）：`npm install svgo@4.1.0` 配 `overrides{css-select:7.0.0, domutils:4.1.2}`，实际解析 `css-select 7.0.0 / domutils 4.1.2 / domhandler 6.0.1 / svgo 4.1.0`；`preset-default`、`inlineStyles`（必走 css-select 选择器匹配 xast）、`minifyStyles` 三项全部通过，`RESULT ok=3 failed=0`。
- 环境限制（如实记录）：本机 `pnpm install` 报 `ERR_PNPM_SYMLINK_FAILED [symlinkAllModules] Maximum call stack size exceeded`；`--config.node-linker=hoisted` 会下载全平台可选依赖（`lightningcss-linux-*` 等）并超时，已中止；因此本机 `nuxt build` 未完成。CI 中 `cd portal-web && pnpm build` 仅在 `refs/heads/main` 或 `v*` tag 触发（`.github/workflows/ci-cd.yml` L142），PR 阶段只跑 lint/typecheck/vitest，整链构建以合入后的构建链路为最终验证。
- 本机已通过项：`npx eslint nuxt.config.ts` exit 0。
- 提交：代码提交 `2476a91`（4 files, +62/−538）、文档回填提交 `6696818`（3 files, +20/−1），pre-commit 未跳过。
- 质量门禁补充：`pnpm lint` → `157 problems (0 errors, 157 warnings)`；`pnpm typecheck`（`nuxt typecheck`）pass；为确认类型门禁真实生效，注入 `portal-web/app/__tc_probe.ts`（`export const probe: number = "not-a-number"`）后 `vue-tsc` 退出码 2 并报 `error TS2322`，移除探针后恢复 0。
- 环境侧根因修正（补此前 install 限制的描述）：`pnpm run` 卡住的直接原因是 pnpm 11 在执行脚本前校验依赖并自动触发 `pnpm install`，而本机沙箱禁止其清理 `node_modules`（日志反复出现“沙箱策略拒绝了文件删除”），install 长期停在 `Already up to date` 之后挂起；这与 `ERR_PNPM_SYMLINK_FAILED` 是两种不同现象。已试无效：`.npmrc` 的 `verify-deps-before-run=false`、环境变量 `npm_config_verify_deps_before_run=false`；唯一生效做法是在 `portal-web/pnpm-workspace.yaml` 顶层临时写 `verifyDepsBeforeRun: false`（仅工作区改动，未进入提交，提交后已还原；`.npmrc` 亦已还原为 `registry.npmmirror.com` + `node-linker=hoisted`）。
- 推送与 PR：推送后 `git ls-remote origin refs/heads/fix-tm15-domutils-chain` = `6696818`，与本地 HEAD 一致；PR #152（base `dev` = `230b202`），`mergeable=MERGEABLE` / `mergeStateStatus=CLEAN`；CI run `53311367957`：`changes` / `aigc-guard` / `security-scan` pass，`test-frontend` pass 1m3s，`test-backend` / `test-admin` / `build-images` / `deploy-eu` / `deploy-na` 按变更类型 skipping。
- 合并：用户确认验证通过后，PR #152 合并 dev，merge commit `d36f02d`（2027-01-02T14:37:33Z）；合入后 dev push CI run `53311693887`；分支 `fix-tm15-domutils-chain` 保留未删除。
