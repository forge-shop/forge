/**
 * 多语言页面 hreflang 备用链接构造（TM-13）。
 *
 * 只对站点**生效**语言输出：`site_profiles.config.i18n` 未启用的语言前缀会被
 * `middleware/locale-guard.global.ts` 302 回默认语言，把这类前缀写进 hreflang
 * 等于给搜索引擎制造软 404，属 SEO 负收益，因此必须按生效语言集合裁剪。
 *
 * 本文件只做纯函数计算（语言归一化、绝对 URL 拼接、x-default 归属），
 * 数据来源与路由路径由 `composables/useLocaleAlternates.ts` 注入，便于单测。
 */

/**
 * `<link rel="alternate" hreflang=".." href="..">` 的载荷。
 *
 * 用 type alias（而非 interface）声明：unhead 的 `ResolvableLink` 带
 * `[key: \`data-${string}\`]` 模板索引签名，只有对象字面量类型才有隐式索引签名，
 * interface 会因缺少该索引签名而无法直接传给 `useHead({ link })`。
 */
export type LocaleAlternateLink = {
  rel: 'alternate'
  hreflang: string
  href: string
}

export interface BuildLocaleAlternatesOptions {
  /** 站点生效语言集合（顺序无关，内部会归一化去重） */
  active: readonly string[] | null | undefined
  /** 站点默认语言，用于 x-default 归属 */
  defaultLocale: string | null | undefined
  /** 站点绝对地址前缀（协议 + 域名，可带结尾斜杠） */
  origin: string
  /** 给定语言码返回该语言下的当前页路径，返回空表示该语言无对应页面 */
  pathFor: (code: string) => string | null | undefined
}

/** 归一化语言码：小写、去空白、去重、剔除空值 */
export function normalizeLocaleCodes(input: readonly string[] | null | undefined): string[] {
  const out: string[] = []
  for (const raw of input ?? []) {
    const code = String(raw ?? '').trim().toLowerCase()
    if (code && !out.includes(code)) out.push(code)
  }
  return out
}

/**
 * 拼接绝对 URL。
 *
 * origin 去掉结尾斜杠后与 path 拼接；path 缺失或为根时补 `/`，
 * 缺失前导斜杠时自动补齐（`switchLocalePath` 在部分场景返回不带斜杠的路径）。
 */
export function toAbsoluteUrl(origin: string, path: string): string {
  const base = String(origin ?? '').trim().replace(/\/+$/, '')
  const raw = String(path ?? '').trim()
  if (!raw) return `${base}/`
  const normalized = raw.startsWith('/') ? raw : `/${raw}`
  return `${base}${normalized}`
}

/**
 * 构造 hreflang 备用链接列表。
 *
 * 规则：
 * 1. 单语站点（生效语言 < 2）不输出——没有"备用语言"可声明；
 * 2. 每个生效语言生成一条 `hreflang=<code>`；`pathFor` 返回空则跳过该语言；
 * 3. 多语言解析到同一 URL 时只保留第一条，避免重复声明；
 * 4. 追加 `x-default`，指向默认语言页面（默认语言不在生效集合时不输出）。
 */
export function buildLocaleAlternates(options: BuildLocaleAlternatesOptions): LocaleAlternateLink[] {
  const active = normalizeLocaleCodes(options.active)
  const origin = String(options.origin ?? '').trim()
  if (!origin) return []
  if (active.length < 2) return []

  const defaultLocale = String(options.defaultLocale ?? '').trim().toLowerCase()
  const links: LocaleAlternateLink[] = []
  const seen = new Set<string>()

  for (const code of active) {
    const path = options.pathFor(code)
    if (!path) continue
    const href = toAbsoluteUrl(origin, path)
    if (seen.has(href)) continue
    seen.add(href)
    links.push({ rel: 'alternate', hreflang: code, href })
  }

  const defaultLink = links.find((item) => item.hreflang === defaultLocale)
  if (defaultLink) {
    links.push({ rel: 'alternate', hreflang: 'x-default', href: defaultLink.href })
  }

  return links
}
