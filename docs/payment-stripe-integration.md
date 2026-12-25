# Stripe 支付渠道接入说明（P0）

> 状态核实（2026-12-19）：以下 Stripe 渠道接入项已实现并已合入 `dev`（`backend/src/forge/application/services/payment_stripe.py`、`migrations/versions/0049_payment_channels.py`、`tests/unit/application/test_payment_stripe.py` 均在 `dev` 分支；原"待验证后 PR 合 dev"状态已过期），见证据 `git ls-tree -r dev --name-only | grep stripe`，本文档转为历史记录。仍有效的未完成项为 §7 "当前限制" 中的币种、税费、幂等三项，已登记到 `docs/TODO-MASTER.md`。
> 适用：backend（渠道适配器）+ portal-web（结账页 / 订单支付弹窗）
> 关联：多渠道支付抽象见 `payment_gateway.py`，PayPal 渠道见 `payment_channels.py`

## 1. 架构位置

```
backend/src/forge/application/services/
├── payment_gateway.py      # PaymentChannel 抽象基类 + PaymentRegistry + MockPaymentChannel
├── payment_channels.py     # PayPalChannel
└── payment_stripe.py       # StripeChannel（本次新增）
```

`StripeChannel` 实现 `PaymentChannel` 四能力：

| 能力 | 实现 | 说明 |
| --- | --- | --- |
| `create_session` | `POST /v1/checkout/sessions` | 托管收银台，返回 `redirect_url`（Stripe 侧 URL） |
| `capture` | `GET /v1/checkout/sessions/{id}` | 回跳后确认支付状态，`paid` 即成功 |
| `refund` | `POST /v1/refunds` | 按 `payment_intent` 退款，支持部分退款 |
| `handle_webhook` | 本地 HMAC-SHA256 验签 | `Stripe-Signature: t=..,v1=..`，5 分钟容差防重放 |

金额换算：Stripe 使用最小货币单位（分）。零小数币种（JPY/KRW 等）按 1:1 处理，其余 ×100，避免日元被放大 100 倍。

## 2. 环境变量

写入 `docker/.env`（不入库），由 `docker/docker-compose.yml` 注入 backend：

```dotenv
STRIPE_SECRET_KEY=            # sk_test_... / sk_live_...
STRIPE_WEBHOOK_SECRET=        # whsec_...（Stripe Dashboard -> Webhooks）
STRIPE_API_BASE=https://api.stripe.com
FORGE_PAYMENT_ENABLED_CHANNELS=stripe,paypal,mock
```

`backend/.env.example` 已同步字段名（值为空）。

## 3. 启用与隐藏规则

`GET /api/v1/orders/payment-channels` 返回站点启用的渠道及其可用性：

```json
{"channels":[
  {"channel":"stripe","flow":"redirect","supports_refund":true,"supported_currencies":["USD","EUR","GBP"],"available":false}
]}
```

- `available=false`：渠道已注册但**凭证缺失**（`configured` 属性为假），C 端不渲染该选项，避免用户选到必然失败的支付方式。
- 未列入 `FORGE_PAYMENT_ENABLED_CHANNELS` 的渠道不会出现在返回中。
- 前端（`checkout.vue`、`orders/[id].vue`）按该接口动态渲染支付方式，接口异常时回退到 mock 网关，保证结账流程不中断。

## 4. 支付链路

```
结账页选择渠道 -> POST /orders（payment_method）
  -> 订单详情页支付：POST /orders/{no}/payment-session {channel}
  -> 有 redirect_url/approve_url：浏览器跳转渠道收银台，完成后回跳 ?st=1 / ?pp=1
  -> 回跳页读取 sessionStorage 会话 -> POST /orders/{no}/payment-capture 确认
  -> webhook（可选，异步兜底）：POST /api/v1/webhooks/stripe
```

回跳参数与会话暂存 key 一一对应：

| 渠道 | 回跳参数 | sessionStorage key |
| --- | --- | --- |
| PayPal | `?pp=1` | `forge_pp_{orderId}` |
| Stripe | `?st=1` | `forge_st_{orderId}` |

## 5. Webhook 配置

Stripe Dashboard → Developers → Webhooks → 添加端点：

- URL：`https://<域名>/api/v1/webhooks/stripe`
- 事件：`checkout.session.completed`、`checkout.session.async_payment_succeeded`、`charge.refunded`
- 签名密钥写入 `STRIPE_WEBHOOK_SECRET`

验签在本地完成（不调用 Stripe 接口），未配置 secret 时接口返回 `PAYMENT_GATEWAY_ERROR / STRIPE_WEBHOOK_SECRET is not configured.`。

## 6. 验证方法

```powershell
# 渠道能力（应看到 stripe，且 available 与凭证是否配置一致）
Invoke-WebRequest http://127.0.0.1:8080/api/v1/orders/payment-channels -UseBasicParsing

# 容器内确认渠道注册状态
podman exec forge-backend python -c "from forge.application.services.payment_gateway import get_payment_registry; r=get_payment_registry(); print([(n, getattr(r.get(n),'configured',None)) for n in ('stripe','paypal','mock')])"

# 单测（17 例：会话/捕获/退款/验签/零小数币种）
cd D:\codeRepo\forge\backend; uv run pytest tests/unit/application/test_payment_stripe.py -q
```

## 7. 当前限制（后续 P0/P1 处理）

| 项 | 现状 | 计划 |
| --- | --- | --- |
| 凭证 | `docker/.env` 未填，渠道对 C 端隐藏 | 用户提供 sk/whsec 后填入并重启 backend；沙盒验证能力边界见 §8 |
| 币种 | 全链路仍按站点默认币种下单 | 多币种汇率落单（TM-04，需先定汇率来源与快照表） |
| 税费 | Stripe 会话未带 `tax_amount` / `automatic_tax` | 税费引擎（TM-02）接入后补；Stripe Tax sandbox 需单配 registration |
| 幂等 | **已实现事件级去重表（TM-03，migration `0056_payment_webhook_events`）** | 见 §8.1；优惠码核销后续复用同一台账范式 |

## 8. Webhook 幂等实现（TM-03）

### 8.1 设计

- 台账表 `payment_webhook_events`，唯一键 `(channel, event_id)`；字段：`status`（`processing` / `processed` / `failed`）、`attempts`、`payload_hash`、`order_id`、`received_at`、`processed_at`、`last_error`。
- 处理链路：验签 → `claim_event()` 原子认领并提交 → `_apply_event()` 执行业务 → `mark_processed()` / `mark_failed()`。
- 认领条件：新事件直接插入；`failed` 事件允许重投重试（`attempts+1`）；`processing` 超过 5 分钟视为陈旧可被重新认领（防进程崩溃卡死）；`processed` 与新鲜 `processing` 一律判定重复。
- 并发安全：依赖 PostgreSQL `INSERT … ON CONFLICT (channel, event_id) DO UPDATE … WHERE … RETURNING id`，参考行决定是否拿到认领权，多副本并发重投只有一个能通过。
- 无事件 ID 的渠道用请求体 SHA-256 兜底（`event_key()` → `sha256:<hash>`），并截断至 191 字符。

### 8.2 代码位置

- `backend/src/forge/application/services/payment_webhook_idempotency.py`：`claim_event` / `mark_processed` / `mark_failed` / `payload_fingerprint` / `event_key`
- `backend/src/forge/api/v1/webhooks.py`：路由编排（认领短路、异常落 `failed` 后重抛）
- `backend/src/forge/infrastructure/persistence/models.py`：`ORMPaymentWebhookEvent`
- `backend/migrations/versions/0056_payment_webhook_events.py`
- `backend/tests/unit/application/test_payment_webhook_idempotency.py`（10 例）

### 8.3 沙盒验证能力边界

| 事项 | 能否用 Stripe 沙盒验证 | 前提 |
| --- | --- | --- |
| TM-03 幂等 | 部分可以：代码级（单测）+ DB 级（真实 PostgreSQL 认领状态机）已验；真机 HTTP 重投递验证需要凭证 | `STRIPE_SECRET_KEY=sk_test_…`、`STRIPE_WEBHOOK_SECRET=whsec_…`（`stripe listen` 可生成）、`FORGE_PAYMENT_ENABLED_CHANNELS` 含 `stripe` |
| TM-02 税费 | 可以，但需额外配置 Stripe Tax sandbox registration（test mode ≠ Tax sandbox） | 同上凭证 + Tax sandbox registration |
| TM-04 多币种 | 部分可以：Stripe 多币种 Checkout / 汇率展示可在 sandbox 验证；但汇率来源、换算口径、快照落库属本地业务设计 | 需先定汇率 provider（如 ECB / 自建汇率表） |


## 9. 退款币种来源（TM-14）

- 协议：`PaymentChannel.refund(transaction_id, amount, currency, *, reason=None)`，`currency` 为**必填位置参数**（无默认值），调用方必须传入订单快照币种，不允许隐式回落 `USD`。
- 校验：`payment_gateway.normalize_refund_currency()` 统一做 ISO-4217 三字母大写归一，非法值抛 `CURRENCY_UNSUPPORTED`，且在发起任何渠道网络请求**之前**完成。
- Stripe：`_to_minor_units(amount, code)` 按订单币种换算（JPY 等零小数位币种按 1:1），并校验 `code ∈ capabilities.supported_currencies`，超范围直接拒绝；退款请求体仍只带 `payment_intent`，币种由原支付意图决定。
- PayPal：`POST /v2/payments/captures/{id}/refund` 请求体 `amount.currency_code` 由订单币种填充，不再写死 `USD`。
- 现状：API 层退款仍走人工确认 + `credit_memo_no`（D3 未决），`src` 内暂无 `refund(` 调用点；本次仅修正渠道层币种来源并锁定回归，接线时直接传订单 `currency` 即可。
- 回归：`backend/tests/unit/application/test_payment_refund_currency.py`（15 例）。
