/**
 * 当前页面的 hreflang 备用链接（TM-13）。
 *
 * 数据来源：
 * - 生效语言：`useSiteProfile().activeLocales`（= `site_profiles.config.i18n` 派生，与语言切换器同源）
 * - 各语言路径：`useSwitchLocalePath()`（@nuxtjs/i18n，`strategy: 'prefix'` 下一律带语言前缀）
 * - 绝对地址：`useRequestURL().origin`（网关透传 Host / X-Forwarded-Proto，SSR 与客户端一致）
 *
 * 语言集合与路由都声明为响应式依赖，切换语言或跳转页面时 head 自动更新。
 */
import { buildLocaleAlternates, type LocaleAlternateLink } from '~/utils/localeAlternates'
import { PORTAL_DEFAULT_LOCALE } from '~/utils/i18n-config'

/** 不参与 SEO 的路径前缀：管理后台页面不声明多语言备用链接 */
const SEO_EXCLUDED_PREFIXES = ['/admin']

export function useLocaleAlternates() {
  const { profile, activeLocales } = useSiteProfile()
  const switchLocalePath = useSwitchLocalePath()
  const requestURL = useRequestURL()
  const route = useRoute()

  /** switchLocalePath 的参数被 vue-i18n 类型收窄为已注册语言码联合，运行期码由后端配置决定，需断言 */
  type SwitchLocaleArg = Parameters<typeof switchLocalePath>[0]

  const localeAlternates = computed<LocaleAlternateLink[]>(() => {
    const currentPath = String(route?.path || '/').toLowerCase()
    const excluded = SEO_EXCLUDED_PREFIXES.some(
      prefix => currentPath === prefix || currentPath.startsWith(`${prefix}/`),
    )
    if (excluded) return []

    const defaultLocale = String(profile.value?.i18n?.defaultLocale || PORTAL_DEFAULT_LOCALE).toLowerCase()

    return buildLocaleAlternates({
      active: activeLocales.value,
      defaultLocale,
      origin: requestURL.origin,
      pathFor: (code) => {
        try {
          return switchLocalePath(code as SwitchLocaleArg) || null
        }
        catch {
          // 该语言下无对应路由（未翻译/已下线）时不声明，避免输出死链
          return null
        }
      },
    })
  })

  return { localeAlternates }
}
