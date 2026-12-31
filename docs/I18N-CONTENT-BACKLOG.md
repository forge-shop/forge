# 站点内容多语言补录待办（ar / de / fr）

> 状态：**内容已全部录入（2026-12-19 核实）**；§3 `hreflang` 已于 2026-12-30 实现（TM-13），本清单转为历史记录。最后核对：2026-12-30。
>
> **2026-12-19 状态核实**：`podman exec forge-postgres psql -U postgres -d forge` 实测 `content` 表 `en/zh/ar/de/fr` **各 11 行（合计 55 行）**，`max(updated_at)=2026-11-07 16:37:32`，即 §2 的 33 条 ar/de/fr 内容已全部写库，不再走英文回退。原"待业务侧录入"结论已过期。`hreflang` 已于 2026-12-30 实现（见 §3）。

## 1. 现状事实（2026-11-06 核对）

站点语言唯一数据源：`site_profiles.config.i18n.locales = ["en","zh","ar","de","fr"]`，`defaultLocale = "en"`（DEV-RULES §12）。

CMS `content` 表实测行数：

| locale | 行数 | 说明 |
|--------|------|------|
| en | 11 | 全部 `published`，正文齐全 |
| zh | 11 | 全部 `published`，正文齐全 |
| ar | 11 | **2026-12-19 核实已补齐**，不再走回退 |
| de | 11 | **2026-12-19 核实已补齐**，不再走回退 |
| fr | 11 | **2026-12-19 核实已补齐**，不再走回退 |

**回退链路已验证生效**（不是 404）：

```
GET /api/v1/content/faqs?locale=ar  →  200，data.locale = "en"（返回 en 行，id 与 en 一致）
GET /ar/faqs                          →  200，页面渲染 en 正文
GET /ar/__not-exist                   →  404，错误页 lang="ar" dir="rtl"
```

前端渲染时以响应体 `data.locale` 判定是否发生回退（`ContentPage.vue`），后端保证 `请求语言 → 站点默认 → en` 三级回退（`content_service`）。

## 2. 待补录清单（11 页 × 3 语言 = 33 条）

录入入口：Admin → 内容管理 → 选择页面 → 语言下拉选 `ar / de / fr` → 从英文原文翻译后保存并发布。

| # | slug | 英文标题 | ar | de | fr |
|---|------|----------|----|----|----|
| 1 | faqs | Frequently Asked Questions | ☐ | ☐ | ☐ |
| 2 | shipping | Shipping Information | ☐ | ☐ | ☐ |
| 3 | returns | Returns & Exchanges | ☐ | ☐ | ☐ |
| 4 | contact | Contact Us | ☐ | ☐ | ☐ |
| 5 | story | Our Story | ☐ | ☐ | ☐ |
| 6 | sustainability | Sustainability | ☐ | ☐ | ☐ |
| 7 | blog | The Forge Blog | ☐ | ☐ | ☐ |
| 8 | careers | Careers at Forge | ☐ | ☐ | ☐ |
| 9 | privacy | Privacy Policy | ☐ | ☐ | ☐ |
| 10 | terms | Terms of Service | ☐ | ☐ | ☐ |
| 11 | cookies | Cookie Policy | ☐ | ☐ | ☐ |

录入注意：

- `slug` 必须与英文严格一致（唯一约束 `uq_content_slug_locale`），只改 `locale`。
- `ar` 正文为 RTL：正文 HTML 不要硬编码 `dir="ltr"` / `text-align:left`，方向由 `<html dir="rtl">` 交给浏览器镜像。
- 法务类页面（privacy / terms / cookies）涉及真实法律主体信息，**禁止机翻后直接发布**，需法务确认。

## 3. SEO 待决策项

**已实现（2026-12-30，TM-13）**：内容已于 2026-11-07 全量补齐（五语各 11 行），"hreflang 指向英文内容"的重复内容前提消失，现按站点**生效**语言产出备用链接：

- `portal-web/app/utils/localeAlternates.ts`：纯函数 `normalizeLocaleCodes()` / `toAbsoluteUrl()` / `buildLocaleAlternates()`，按生效语言构造 `hreflang` 列表并追加 `x-default`（默认语言），单语站点不输出、同 URL 去重、语言路径缺失跳过
- `portal-web/app/composables/useLocaleAlternates.ts`：组合 `useSiteProfile().activeLocales`（`site_profiles.config.i18n` 派生）+ `useSwitchLocalePath()`（带语言前缀的当前页路径）+ `useRequestURL().origin`（网关透传 `Host` / `X-Forwarded-Proto`），`/admin` 前缀不输出
- `portal-web/app/app.vue`：以 getter 形式 `useHead` 注入，切换语言或跳转页面自动重算

**实现与原方案的偏差（原因）**：未使用 `useLocaleHead`。该 helper 按构建期 5 语全集输出，无法感知 `site_profiles.config.i18n` 的运行期生效语言，会把被 `portal-web/app/middleware/locale-guard.global.ts` 302 拦截的前缀写进 hreflang，形成软 404 / 重复内容；因此改为自建 composable 按生效语言裁剪。

**验证（2026-12-30）**：`/en`、`/zh/products` SSR 各输出 6 条（`en` / `zh` / `ar` / `de` / `fr` + `x-default`，内页前缀正确替换）；带 `Host: shop.example.com` + `X-Forwarded-Proto: https` 时输出 `https://shop.example.com/<lang>/...`；`/admin` 不输出（302 到登录页，源码层另有前缀排除）；单语（`i18n.enabled=false`）由单测 `portal-web/tests/utils/localeAlternates.test.ts` 覆盖为不输出，13 例全通过。

## 4. 补齐后的验证命令

```powershell
# 1) 行数应为 en/zh/ar/de/fr 各 11
podman exec forge-postgres psql -U postgres -d forge -c "SELECT locale, count(*) FROM content GROUP BY locale ORDER BY locale;"

# 2) API 不再回退（data.locale 应等于请求 locale）
foreach ($l in @('ar','de','fr')) { (& curl.exe -s "http://127.0.0.1:8080/api/v1/content/faqs?locale=$l") -join "" }

# 3) 页面渲染与方向
& curl.exe -s -H "Accept: text/html" "http://127.0.0.1:8080/ar/faqs" | Select-Object -First 1
```

## 5. 前置条件与纪律

- 内容改动走 Admin 表单或 migration，**不要在本地直连数据库写库**（DEV-RULES §4）；确需批量 SQL 时在容器内执行并先备份。
- 补录属于数据变更，提交前先在 C 端 `/ar`、`/de`、`/fr` 三处实测渲染，再同步 SEO 决策。
