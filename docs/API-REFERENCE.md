# API 接口参考文档

## 基础信息

- Base URL: `https://api.forge.com/api/v1`
- Format: JSON
- Auth: C 端默认 `httpOnly` Cookie（`forge_access` / `forge_refresh`）；同时兼容 `Authorization: Bearer <token>`（服务端优先取 Bearer），Admin 端仍为 Bearer
- Content-Type: application/json

---

## 1. 认证接口

### 1.1 用户注册
```
POST /auth/register
```

**Request Body**:
```json
{
  "email": "user@example.com",
  "password": "SecurePass123!",
  "name": "John Doe",
  "locale": "en",
  "region": "US"
}
```

**Response 201**:
```json
{
  "user_id": "uuid-here",
  "expires_in": 1800,
  "user": {
    "id": "uuid",
    "email": "user@example.com",
    "name": "John Doe",
    "role": "customer"
  }
}
```

**Response Headers**（令牌不再出现在响应体）:
```
Set-Cookie: forge_access=<jwt>; HttpOnly; Path=/; SameSite=lax; Max-Age=1800
Set-Cookie: forge_refresh=<jwt>; HttpOnly; Path=/api/v1/auth; SameSite=lax; Max-Age=604800
Set-Cookie: forge_session=1; Path=/; SameSite=lax; Max-Age=604800
```

### 1.2 用户登录
```
POST /auth/login
```

**Request Body**:
```json
{
  "email": "user@example.com",
  "password": "SecurePass123!"
}
```

**Response 200**:
```json
{
  "expires_in": 1800,
  "user": {
    "id": "uuid",
    "email": "user@example.com",
    "name": "John Doe",
    "role": "customer"
  }
}
```

**Response Headers**: 同 1.1，服务端通过 `Set-Cookie` 下发 `forge_access` / `forge_refresh` / `forge_session`；响应体不含令牌。

### 1.3 Token 刷新
```
POST /auth/refresh
Cookie: forge_refresh=<jwt>
```

**Request Body**（可选，兼容自提交令牌的客户端）:
```json
{
  "refresh_token": "eyJhbG..."
}
```

**Response 200**:
```json
{
  "expires_in": 1800
}
```

刷新即轮换：服务端按 `jti` 校验后作废旧 refresh 并下发新的一对 Cookie。旧 refresh 再次使用视为重放，返回 `401 UNAUTHORIZED` 并撤销该用户全部会话。

### 1.4 登出
```
POST /auth/logout
Cookie: forge_access=<jwt>   # 或 Authorization: Bearer <token>
```

**Response 200**:
```json
{
  "success": true
}
```

服务端撤销当前 refresh 会话、提交事务并清空三个 Cookie（`Max-Age=0`）；登出后凭旧 Cookie 访问受保护接口返回 `401 UNAUTHORIZED`。

---

## 2. 宠物档案接口

### 2.1 创建宠物档案
```
POST /pets
Authorization: Bearer <token>
```

**Request Body**:
```json
{
  "name": "Buddy",
  "breed": "GOLDEN_RETRIEVER",
  "birthday": "2023-06-15",
  "weight": 30.5,
  "gender": "MALE",
  "spayed_neutered": true,
  "health_notes": ["Hip dysplasia prone"],
  "allergies": ["chicken"]
}
```

**Response 201**:
```json
{
  "id": "uuid",
  "owner_id": "uuid",
  "name": "Buddy",
  "breed": "GOLDEN_RETRIEVER",
  "birthday": "2023-06-15",
  "weight": 30.5,
  "gender": "MALE",
  "spayed_neutered": true,
  "health_notes": ["Hip dysplasia prone"],
  "allergies": ["chicken"],
  "lifecycle": "ADULT",
  "created_at": "2025-01-01T00:00:00Z"
}
```

### 2.2 获取宠物列表
```
GET /pets
Authorization: Bearer <token>
```

**Query Params**:
- `limit`: 20 (default)
- `offset`: 0 (default)

**Response 200**:
```json
{
  "items": [...],
  "total": 3,
  "limit": 20,
  "offset": 0
}
```

### 2.3 获取单个宠物
```
GET /pets/{pet_id}
Authorization: Bearer <token>
```

### 2.4 更新宠物
```
PUT /pets/{pet_id}
Authorization: Bearer <token>
```

### 2.5 删除宠物
```
DELETE /pets/{pet_id}
Authorization: Bearer <token>
```

### 2.6 获取推荐商品 (基于宠物)
```
GET /pets/{pet_id}/recommendations
Authorization: Bearer <token>
```

**Query Params**:
| 参数 | 类型 | 说明 |
|---|---|---|
| `limit` | int | 返回条数，范围 `1`–`20`，默认 `8` |

**返回**
```json
{
  "items": [
    {
      "product_id": "…",
      "product_name": "…",
      "confidence": 0.75,
      "reason": "…",
      "id": "…",
      "name": "…",
      "price": "$149.95",
      "image": "https://…",
      "slug": "…"
    }
  ]
}
```

条目字段：`product_id` / `product_name` / `confidence` / `reason` 为前端契约字段，`id` / `name` / `price` / `image` / `slug` 为兼容旧字段（与 AI 对话推荐的 `recommendations` 条目同构，复用 `pick_recommendations`）。

**推荐口径**
- 只取上架商品（`status=active`），与 C 端商品列表口径一致；
- 查询词由宠物画像合成：`breed` / `breed_custom` / `lifecycle` / 物种 / `health_notes`；
- 物种严格一致：`species` 不符的商品不参与打分；无匹配时回落「同物种 + 热销」，不跨物种凑数；
- **过敏源硬排除**：在打分前按完整商品字段（名称 / 分类 / 标签 / 品种分组）过滤 `allergies`，命中即整条剔除；过滤后无商品则返回空数组（不回落热销，安全优先）；
- 宠物不存在或不属于当前用户返回 `404`；`limit` 越界返回 `422`。

---

## 3. 商品接口

### 3.1 商品列表
```
GET /products
```

**Query Params**:
| 参数 | 类型 | 说明 |
|------|------|------|
| `category` | string | FOOD, TOYS, HEALTH... |
| `breed_group` | string | DOG, CAT, BIRD... |
| `life_stage` | string | PUPPY_KITTEN, ADULT, SENIOR |
| `min_price` | number | 最低价格 |
| `max_price` | number | 最高价格 |
| `min_rating` | number | 最低评分 |
| `suitable_for_allergy` | string | 适合该过敏原的商品 |
| `search` | string | 全文搜索 |
| `sort` | string | price_asc, price_desc, rating, newest |
| `limit` | int | 默认 20，最大 100 |
| `offset` | int | 默认 0 |

**Response 200**:
```json
{
  "items": [
    {
      "id": "uuid",
      "sku": "DOG-FOOD-001",
      "slug": "premium-dog-food",
      "name": "Premium Dog Food",
      "description": "High-protein formula...",
      "price": 29.99,
      "currency": "USD",
      "category": "FOOD",
      "breed_groups": ["DOG"],
      "suitable_for": {
        "life_stages": ["ADULT", "SENIOR"],
        "conditions": ["hip_health"]
      },
      "rating": 4.5,
      "review_count": 128,
      "images": ["https://..."],
      "inventory": 500,
      "is_ai_generated": true,
      "tags": ["grain-free", "high-protein"]
    }
  ],
  "total": 156,
  "limit": 20,
  "offset": 0
}
```

### 3.2 商品详情
```
GET /products/{slug}
```

**Response 200**:
```json
{
  "id": "uuid",
  "sku": "DOG-FOOD-001",
  "slug": "premium-dog-food",
  "name": "Premium Dog Food",
  "description": "High-protein formula...",
  "ai_description": "AI-generated detailed description...",
  "price": 29.99,
  "original_price": 39.99,
  "discount_percent": 25,
  "currency": "USD",
  "category": "FOOD",
  "breed_groups": ["DOG"],
  "suitable_for": {
    "life_stages": ["ADULT", "SENIOR"],
    "conditions": ["hip_health"],
    "allergen_free": ["chicken", "wheat"]
  },
  "rating": 4.5,
  "review_count": 128,
  "images": ["https://...", "https://..."],
  "inventory": 500,
  "is_in_stock": true,
  "tags": ["grain-free", "high-protein"],
  "seo": {
    "title": "Premium Dog Food - Grain Free",
    "description": "Best grain-free dog food for adult dogs...",
    "keywords": ["dog food", "grain-free", "premium"]
  },
  "region_availability": ["US", "CA", "DE", "FR"],
  "related_products": ["uuid-1", "uuid-2"],
  "created_at": "2025-01-01T00:00:00Z"
}
```

### 3.3 智能推荐
```
GET /products/recommendations?pet_id={pet_id}&limit=10
```

**Response 200**:
```json
{
  "items": [...],
  "recommendation_reason": "Based on your Golden Retriever Buddy (Adult)",
  "algorithm": "pet_profile"
}
```

### 3.4 创建商品
```
POST /products
Authorization: Bearer <token>
```

**Request Body** (ProductCreateDTO):
```json
{
  "name": {
    "ar": "طوق جلد فاخر للكلاب",
    "de": "Premium Leder Hundehalsband",
    "en": "Premium Leather Dog Collar",
    "fr": "Collier en cuir premium pour chien"
  },
  "description": {
    "ar": "طوق جلد طبيعي متين...",
    "de": "Langlebiges echtes Lederhalsband...",
    "en": "Durable genuine leather collar...",
    "fr": "Collier en cuir véritable durable..."
  },
  "category_id": "COLLARS_LEASHES",
  "pet_types": ["DOG"],
  "price": 12.50,
  "currency": "USD",
  "images": [
    "https://cdn.example.com/products/collar-01.jpg",
    "https://cdn.example.com/products/collar-02.jpg"
  ],
  "supplier_id": "sup_gulf_pet_01",
  "supplier_sku": "GLF-CLR-001",
  "specifications": {
    "material": "Genuine Leather",
    "sizes": ["S", "M", "L"],
    "colors": ["Brown", "Black"]
  },
  "status": "draft"
}
```

**字段说明**:

| 字段 | 类型 | 必填 | 说明 |
|------|------|:---:|------|
| name | object | ✅ | 多语言标题 {ar, de, en, fr} |
| description | object | ✅ | 多语言描述 {ar, de, en, fr} |
| category_id | string | ✅ | 品类标识 |
| pet_types | string[] | ✅ | 适用宠物类型，如 ["DOG", "CAT"] |
| price | number | ✅ | 成本价 |
| currency | string | ❌ | 成本价币种，默认 USD |
| images | string[] | ❌ | 图片 URL 数组 |
| supplier_id | string | ✅ | 供应商 ID |
| supplier_sku | string | ✅ | 供应商侧 SKU |
| specifications | object | ❌ | 规格参数（尺寸、材质等） |
| status | string | ❌ | 默认 draft，可选 draft / active / inactive |

**Response 201**:
```json
{
  "id": "uuid",
  "sku": "DOG-COLLAR-001",
  "slug": "premium-leather-dog-collar",
  "name": {
    "ar": "طوق جلد فاخر للكلاب",
    "de": "Premium Leder Hundehalsband",
    "en": "Premium Leather Dog Collar",
    "fr": "Collier en cuir premium pour chien"
  },
  "description": {
    "ar": "طوق جلد طبيعي متين...",
    "de": "Langlebiges echtes Lederhalsband...",
    "en": "Durable genuine leather collar...",
    "fr": "Collier en cuir véritable durable..."
  },
  "category_id": "COLLARS_LEASHES",
  "pet_types": ["DOG"],
  "price": 12.50,
  "currency": "USD",
  "images": [
    "https://cdn.example.com/products/collar-01.jpg",
    "https://cdn.example.com/products/collar-02.jpg"
  ],
  "supplier_id": "sup_gulf_pet_01",
  "supplier_sku": "GLF-CLR-001",
  "specifications": {
    "material": "Genuine Leather",
    "sizes": ["S", "M", "L"],
    "colors": ["Brown", "Black"]
  },
  "status": "draft",
  "rating": 0,
  "review_count": 0,
  "created_at": "2025-06-24T10:30:00Z"
}
```

**Response 401**:
```json
{
  "detail": "Not authenticated"
}
```

---

### 3.5 更新商品
```
PATCH /products/{product_id}
Authorization: Bearer <token>
```

**Request Body** (ProductUpdateDTO — 所有字段可选):
```json
{
  "name": {
    "en": "Premium Leather Dog Collar - Updated"
  },
  "price": 14.00,
  "status": "active"
}
```

**字段说明**:

除 `product_id` 外，所有 3.4 中的字段均可选传，仅更新传入的字段。未传入的字段保持不变。

**Response 200**:
```json
{
  "id": "uuid",
  "sku": "DOG-COLLAR-001",
  "slug": "premium-leather-dog-collar",
  "name": {
    "ar": "طوق جلد فاخر للكلاب",
    "de": "Premium Leder Hundehalsband",
    "en": "Premium Leather Dog Collar - Updated",
    "fr": "Collier en cuir premium pour chien"
  },
  "description": {
    "ar": "طوق جلد طبيعي متين...",
    "de": "Langlebiges echtes Lederhalsband...",
    "en": "Durable genuine leather collar...",
    "fr": "Collier en cuir véritable durable..."
  },
  "category_id": "COLLARS_LEASHES",
  "pet_types": ["DOG"],
  "price": 14.00,
  "currency": "USD",
  "images": [
    "https://cdn.example.com/products/collar-01.jpg"
  ],
  "supplier_id": "sup_gulf_pet_01",
  "supplier_sku": "GLF-CLR-001",
  "specifications": {
    "material": "Genuine Leather",
    "sizes": ["S", "M", "L"],
    "colors": ["Brown", "Black"]
  },
  "status": "active",
  "rating": 4.2,
  "review_count": 35,
  "updated_at": "2025-06-24T11:00:00Z"
}
```

**Response 404**:
```json
{
  "detail": "Product not found"
}
```

---

## 4. 购物车接口

### 4.1 获取购物车
```
GET /cart
Authorization: Bearer <token>
```

**Response 200**:
```json
{
  "items": [
    {
      "product_id": "uuid",
      "name": "Premium Dog Food",
      "price": 29.99,
      "quantity": 2,
      "subtotal": 59.98,
      "image": "https://..."
    }
  ],
  "subtotal": 59.98,
  "tax": 4.80,
  "shipping": 0.00,
  "discount": 0.00,
  "total": 64.78,
  "currency": "USD"
}
```

### 4.2 添加商品到购物车
```
POST /cart/items
Authorization: Bearer <token>
```

**Request Body**:
```json
{
  "product_id": "uuid",
  "quantity": 1
}
```

### 4.3 更新购物车商品
```
PATCH /cart/items/{product_id}
Authorization: Bearer <token>
```

**Request Body**:
```json
{
  "quantity": 3
}
```

### 4.4 删除购物车商品
```
DELETE /cart/items/{product_id}
Authorization: Bearer <token>
```

### 4.5 清空购物车
```
DELETE /cart
Authorization: Bearer <token>
```

---

## 5. 订单接口

### 5.1 创建订单
```
POST /orders
Authorization: Bearer <token>
```

**Request Body**:
```json
{
  "shipping_address": {
    "name": "John Doe",
    "line1": "123 Main St",
    "line2": "Apt 4B",
    "city": "Los Angeles",
    "state": "CA",
    "postal_code": "90001",
    "country": "US",
    "phone": "+1234567890"
  },
  "coupon_code": "SAVE10",
  "payment_method": "stripe",
  "currency": "EUR"
}
```

**Response 201**:
```json
{
  "order_number": "PET-20250115-0001",
  "status": "PENDING",
  "items": [...],
  "subtotal": 59.98,
  "tax": 4.80,
  "shipping": 0.00,
  "discount": 6.00,
  "total": 58.78,
  "currency": "EUR",
  "base_currency": "USD",
  "exchange_rate": 0.92,
  "exchange_rate_source": "manual",
  "exchange_rate_at": "2025-01-15T10:00:00Z",
  "payment_intent_id": "pi_xxxxx",
  "created_at": "2025-01-15T10:00:00Z"
}
```

### 5.2 获取订单列表
```
GET /orders
Authorization: Bearer <token>
```

**Query Params**:
- `status`: PENDING, PAID, SHIPPED, DELIVERED, CANCELLED
- `limit`: 20
- `offset`: 0

### 5.3 获取订单详情
```
GET /orders/{order_number}
Authorization: Bearer <token>
```

### 5.4 取消订单
```
POST /orders/{order_number}/cancel
Authorization: Bearer <token>
```

**Request Body**:
```json
{
  "reason": "Changed my mind"
}
```

### 5.5 订单追踪
```
GET /orders/{order_number}/tracking
Authorization: Bearer <token>
```

**Response 200**:
```json
{
  "tracking_number": "1Z999AA10123456784",
  "carrier": "UPS",
  "status": "IN_TRANSIT",
  "estimated_delivery": "2025-01-20",
  "events": [
    {
      "status": "SHIPPED",
      "location": "Los Angeles, CA",
      "timestamp": "2025-01-16T08:00:00Z",
      "description": "Package picked up by carrier"
    },
    {
      "status": "IN_TRANSIT",
      "location": "Phoenix, AZ",
      "timestamp": "2025-01-17T14:00:00Z",
      "description": "In transit"
    }
  ]
}
```

---

## 6. AI 聊天接口

### 6.1 发送消息 (SSE 流式)
```
POST /ai/chat/stream
Authorization: Bearer <token>
```

**Request Body**:
```json
{
  "message": "My dog has itchy skin, what should I use?",
  "conversation_id": "uuid",  // optional, for continuing chat
  "pet_id": "uuid"            // optional, for personalized response
}
```

**Response**: `text/event-stream`

```
event: message_start
data: {"conversation_id": "uuid", "timestamp": "2025-01-15T10:00:00Z"}

event: chunk
data: {"content": "I", "recommendations": []}

event: chunk
data: {"content": "'d recommend", "recommendations": []}

event: chunk
data: {"content": " a hypoallergenic shampoo", "recommendations": [{"product_id": "uuid", "name": "..."}]}

event: message_end
data: {"content": "Full response text...", "recommendations": [...], "tokens_used": 150}
```

### 6.2 获取对话历史
```
GET /ai/conversations
Authorization: Bearer <token>
```

### 6.3 获取单次对话
```
GET /ai/conversations/{conversation_id}
Authorization: Bearer <token>
```

### 6.4 删除对话
```
DELETE /ai/conversations/{conversation_id}
Authorization: Bearer <token>
```

---

## 7. 区域接口

### 7.1 获取区域列表
```
GET /regions
```

**Response 200**:
```json
{
  "items": [
    {
      "code": "US",
      "name": "United States",
      "currency": "USD",
      "languages": ["en"],
      "tax_rate": 0.08,
      "tax_name": "Sales Tax",
      "payment_methods": ["stripe", "paypal", "apple_pay"],
      "shipping_methods": ["usps", "ups", "fedex"],
      "is_active": true
    },
    {
      "code": "DE",
      "name": "Deutschland",
      "currency": "EUR",
      "languages": ["de", "en"],
      "tax_rate": 0.19,
      "tax_name": "VAT",
      "payment_methods": ["stripe", "paypal", "klarna"],
      "shipping_methods": ["dhl", "dpd"],
      "is_active": true
    }
  ]
}
```

### 7.2 获取当前区域
```
GET /regions/current
```

**Response 200**:
```json
{
  "code": "US",
  "currency": "USD",
  "locale": "en-US",
  "tax_rate": 0.08,
  "payment_methods": ["stripe", "paypal"],
  "shipping_methods": ["usps", "ups"]
}
```

### 7.3 切换区域
```
POST /regions/switch
Authorization: Bearer <token>
```

**Request Body**:
```json
{
  "region_code": "DE"
}
```

---

## 8. Webhook (Stripe → Backend)

### 8.1 Stripe Webhook
```
POST /webhooks/stripe
Content-Type: application/json
X-Signature: <stripe-signature>
```

**Handled Events**:
- `checkout.session.completed` → 支付成功，更新订单状态
- `invoice.paid` → 订阅付款成功
- `charge.refunded` → 退款（退款金额与币种以订单快照 `order.currency` 为准，渠道层按该币种换算与校验；非法币种或渠道不支持的币种抛 `CURRENCY_UNSUPPORTED`，见 §10 与 `docs/payment-stripe-integration.md` §9，TM-14）

**幂等语义（TM-03）**：验签通过后按 `(channel, event_id)` 在 `payment_webhook_events` 原子认领，认领失败（重复投递 / 正在处理 / 已终态）直接返回 200 且 `duplicate=true`，不重复执行业务副作用；`failed` 状态允许渠道重投重试，`processing` 超过 5 分钟视为陈旧可被重新认领。

**响应体**:
```json
{
  "received": "true",
  "duplicate": "false"
}
```

- `duplicate=true`：该事件此前已处理或正在处理，本次未执行业务逻辑
- 验签失败或渠道未配置（如 `STRIPE_WEBHOOK_SECRET` 为空）返回 4xx/502，且不写入台账

---

## 9. 错误响应格式

所有错误统一格式:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Invalid input data",
    "details": [
      {
        "field": "email",
        "message": "Invalid email format"
      }
    ],
    "request_id": "req_xxxxx"
  }
}
```

### 错误码

| 错误码 | HTTP 状态 | 说明 |
|--------|----------|------|
| VALIDATION_ERROR | 400 | 参数校验失败 |
| UNAUTHORIZED | 401 | 未认证或 token 过期 |
| FORBIDDEN | 403 | 权限不足 |
| NOT_FOUND | 404 | 资源不存在 |
| DUPLICATE | 409 | 资源已存在 |
| RATE_LIMITED | 429 | 请求过于频繁 |
| PAYMENT_FAILED | 402 | 支付失败 |
| INTERNAL_ERROR | 500 | 服务器内部错误 |
| AI_SERVICE_UNAVAILABLE | 503 | AI 服务暂时不可用 |
| CURRENCY_UNSUPPORTED | 400 | 币种代码非法（需 ISO-4217 三位字母） |
| EXCHANGE_RATE_MISSING | 400 | 下单币种缺少汇率配置（严格结算路径拒绝下单） |
| CONFLICT | 409 | 资源冲突（如删除站点默认结算币种的汇率） |

## 10. 多币种与汇率接口

汇率口径：`rate` 语义为「1 个基准币种 = rate 个目标币种」，定价基准币种由后端配置（当前 `USD`）。订单在下单瞬间固化汇率快照，后续汇率变更不影响历史订单。

### 10.1 获取币种目录（C 端）
```
GET /api/v1/currencies?currency=EUR
```
无需鉴权。`currency` 可选，指定时返回该币种的汇率信息。

**Response 200**:
```json
{
  "baseCurrency": "USD",
  "defaultCurrency": "USD",
  "autoConvert": true,
  "currencies": [
    {"code": "USD", "decimals": 2, "isBase": true, "isDefault": true, "rate": 1.0, "source": "identity", "fetchedAt": null},
    {"code": "EUR", "decimals": 2, "isBase": false, "isDefault": false, "rate": 0.92, "source": "manual", "fetchedAt": "2025-01-15T10:00:00Z"}
  ]
}
```

### 10.2 获取购物车汇率汇总（C 端）
```
GET /api/v1/cart/items?currency=EUR
Authorization: Bearer <token>
```
按 `currency` 换算价格与金额；该币种缺少汇率时**只读回退**基准币种，并在响应中标记：

| 字段 | 说明 |
|------|------|
| `currency` | 实际展示币种（缺汇率时等于 `base_currency`） |
| `base_currency` | 定价基准币种 |
| `exchange_rate` | 实际使用汇率 |
| `exchange_rate_missing` | 请求币种是否因缺汇率被回退 |

### 10.3 查询汇率台账（Admin）
```
GET /api/admin/v1/currency-rates
Authorization: Bearer <token>
```
权限：`exchange_rate:view`

**Response 200**:
```json
{
  "config": {"baseCurrency": "USD", "defaultCurrency": "USD", "autoConvert": true},
  "rates": [
    {"baseCurrency": "USD", "quoteCurrency": "EUR", "rate": "0.9200000000", "source": "manual", "fetchedAt": "2025-01-15T10:00:00Z", "updatedAt": "2025-01-15T10:00:00Z"}
  ]
}
```

### 10.4 新增/更新汇率（Admin）
```
PUT /api/admin/v1/currency-rates/{quote_currency}
Authorization: Bearer <token>
```
权限：`exchange_rate:manage`

**Request Body**:
```json
{"rate": "0.92", "source": "manual"}
```
`rate` 必填（十进制字符串，>0），`source` 可选默认 `manual`。保存即时生效。

### 10.5 删除汇率（Admin）
```
DELETE /api/admin/v1/currency-rates/{quote_currency}
Authorization: Bearer <token>
```
权限：`exchange_rate:manage`。删除站点默认结算币种的汇率返回 409 `CONFLICT`。

### 10.6 更新币种设置（Admin）
```
PUT /api/admin/v1/currency-rates/settings
Authorization: Bearer <token>
```
权限：`exchange_rate:manage`

**Request Body**:
```json
{"defaultCurrency": "EUR", "autoConvert": false}
```
设置 `defaultCurrency` 前会校验该币种汇率可用；不可用则 400 `EXCHANGE_RATE_MISSING`。
## 11. Admin 后台认证与菜单权限接口

> Admin 端沿用 `Authorization: Bearer <token>`（Cookie 通道可回落），权限判定由 Casbin `require_permission` 完成；`super_admin` 命中通配权限。

### 11.1 后台登录
```
POST /api/admin/v1/auth/login
```
**Request Body**:
```json
{"email": "admin@forge.com", "password": "admin123"}
```

**Response 200**:
```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "admin": {
    "id": "<uuid>",
    "email": "admin@forge.com",
    "display_name": "Admin",
    "role": "super_admin",
    "roles": ["super_admin"]
  },
  "permissions": ["products:view", "products:create"]
}
```

错误：密码错误或账号不存在 401 `UNAUTHORIZED`；账号被禁用 403 `ACCOUNT_DISABLED`；触发限流 429 `RATE_LIMITED`。

### 11.2 当前管理员信息
```
GET /api/admin/v1/auth/me
Authorization: Bearer <token>
```
**Response 200**:
```json
{
  "id": "<uuid>",
  "email": "admin@forge.com",
  "display_name": "Admin",
  "role": "super_admin",
  "roles": ["support", "admin"],
  "permissions": ["orders:view", "admin_users:manage"]
}
```
权限集合为多角色并集，前端按钮显隐以该集合为准；令牌本身不携带权限，每次请求按库内角色重新解析，角色变更即时生效。

### 11.3 菜单路由（按角色过滤）
```
GET /api/admin/v1/route/getUserRoutes
Authorization: Bearer <token>
```
无 `Authorization` 且无有效 Cookie 时返回 401 `UNAUTHORIZED`。

**Response 200**:
```json
{
  "routes": [
    {"path": "/dashboard", "name": "Dashboard", "meta": {"title": "仪表盘"}},
    {"path": "/sales", "name": "Sales", "meta": {"title": "销售管理"}}
  ]
}
```

过滤规则：
- 节点 `meta.roles` 与当前管理员角色取交集，交集为空则该节点不下发；多角色账号按角色并集判定。
- 过滤在路由树副本上执行，原始 `AUTH_ROUTE_TREE` 不可变，避免跨请求菜单串味。
- 菜单仅决定可见入口，不构成授权边界：越权访问仍由目标接口的 `require_permission` 返回 403 `FORBIDDEN`。

## 12. 物流渠道与轨迹接口（TM-12）

物流走「渠道（provider）」抽象：上层只认归一状态 `canonical_status`，不感知具体服务商；新增或替换服务商只新增一个适配器文件并在后台配置渠道，运单/发货/C 端代码零改动。

### 12.1 渠道列表（Admin）

```
GET /api/admin/v1/shipping-providers
Authorization: Bearer <token>   # 需要 shipments:view
```

**Response 200**:
```json
{
  "items": [
    {
      "code": "track17",
      "name": "17TRACK",
      "kind": "aggregator",
      "enabled": false,
      "priority": 20,
      "credentials": {"api_key": "TESTKE***RIFY"},
      "config": {},
      "last_probe_at": null,
      "last_probe_ok": null,
      "quota_total": null,
      "quota_used": null,
      "quota_remain": null,
      "fields": [
        {"key": "api_key", "label": "API Key（17token）", "type": "secret", "required": true, "is_set": true, "masked": "TESTKE***RIFY", "value": ""}
      ],
      "capabilities": {"track": true, "register": true, "webhook": true, "label": false, "quota": true}
    }
  ],
  "implementations": [
    {"code": "manual", "name": "手动发货", "kind": "manual", "capabilities": {"track": false, "register": false, "webhook": false}},
    {"code": "track17", "name": "17TRACK", "kind": "aggregator", "capabilities": {"track": true, "register": true, "webhook": true}}
  ],
  "quota_warning_threshold": 20,
  "quota_stop_threshold": 5
}
```

约定：
- `credentials` 与 `fields[].masked` 只回脱敏值（`mask_secret`），明文永不出现在响应、日志与异常信息里。
- `implementations` 是代码里已注册的适配器清单，供后台「新增渠道」下拉使用；已在库的渠道不会重复出现。
- `fields` 由适配器 `spec.fields` 声明，前端据此动态渲染表单，后台无需为每个服务商写页面。

### 12.2 新建 / 修改渠道（Admin）

```
POST   /api/admin/v1/shipping-providers            # 需要 shipments:manage
PATCH  /api/admin/v1/shipping-providers/{code}
DELETE /api/admin/v1/shipping-providers/{code}     # 软禁用，不物理删除，保留历史运单溯源
```

**Request（PATCH）**:
```json
{"enabled": true, "priority": 20, "credentials": {"api_key": "<17token>"}, "config": {"tracking_url_template": "https://t.17track.net/zh-cn#nums={tracking_number}"}}
```

- `credentials` 传空或省略表示保留原密钥；入库前经 `crypto_service.encrypt_str` 加密。
- `config` 中值为 `null` / 空串的键会被移除，便于清空某项配置。
- 凭证落库形态：`{"api_key": "gAAAAAB..."}`（Fernet 密文）。

### 12.3 渠道探活（Admin）

```
POST /api/admin/v1/shipping-providers/{code}/probe
```

**Response 200**（凭证无效时的降级形态，不抛 500）：
```json
{"ok": false, "message": "17TRACK /getquota failed after 3 attempts: Client error '401 Unauthorized' ...", "quota_total": null, "quota_used": null, "quota_remain": null, "quota_warning": false}
```

`manual` 等零外部依赖渠道返回 `{"ok": true, "message": "manual provider requires no credentials"}`。探活会顺带刷新 `last_probe_*` 与 `quota_*` 快照；17TRACK 的 `/getquota` 不消耗额度。

### 12.4 运单轨迹刷新（Admin）

```
POST /api/admin/v1/shipments/{shipment_id}/track
Authorization: Bearer <token>   # 需要 shipments:view
{"refresh": false}
```

**Response 200**（渠道不可用 / 上游失败时降级）：
```json
{"shipment_id": "…", "degraded": true, "reason": "17TRACK /gettrackinfo failed after 3 attempts: Client error '401 Unauthorized' …"}
```

- 默认读服务商缓存快照（17TRACK `/gettrackinfo` 实测不扣额度）；`refresh=true` 才走实时接口（`/getRealTimeTrackInfo`，`cacheLevel=0` 扣 1 额度）。
- 状态单调：已 `delivered` 的运单不会被更早状态覆盖（`should_apply`），只有人工渠道可强制改写。

### 12.5 物流渠道回调（服务商 → 后端）

```
POST /api/shipping-webhooks/{provider_code}
sign: <sha256(raw_body + "/" + api_key)>
Content-Type: application/json
```

**Response 200**:
```json
{"code": 0, "accepted": 1, "events_inserted": 1}
```

- 验签必须基于原始请求体字节（`await request.body()`），重新序列化会破坏签名；错签名返回 403 `FORBIDDEN`。
- 幂等：事件以 `(provider_code, dedupe_key)` 唯一约束落 `shipment_events`，同一事件重投返回 `events_inserted: 0`；服务商重试策略累计可达上百次，因此幂等是硬要求。
- 未注册渠道 404，渠道存在但未建库 404；处理成功即为上游已受理，业务落库在返回前提交。

### 12.6 归一状态字典

`canonical_status` 取值（11 个）：`not_found` / `info_received` / `in_transit` / `expired` / `available_for_pickup` / `out_for_delivery` / `delivery_failure` / `delivered` / `exception` / `returned` / `unknown`。

17TRACK 默认映射（可在渠道 `config.status_map` 覆盖）：`NotFound→not_found`、`InfoReceived→info_received`、`InTransit→in_transit`、`Expired→expired`、`AvailableForPickup→available_for_pickup`、`OutForDelivery→out_for_delivery`、`DeliveryFailure→delivery_failure`、`Delivered→delivered`、`Exception→exception`、`Exception_Returned→returned`（包裹已退回发件人）、`Exception_Returning→exception`。
