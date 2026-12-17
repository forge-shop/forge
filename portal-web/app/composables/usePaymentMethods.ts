/**
 * 付款方式 composable — 单一真相源：后端 /orders/payment-channels
 *
 * 后台「支付通道」启用/禁用后，商品页「付款方式」与结账页支付选项即时联动：
 * - 只展示已启用且凭证可用的通道（末尾 available=true）
 * - 付款方式标签来自通道能力 display_methods，前端不再维护渠道→标签硬编码映射
 */
import type { PaymentChannelInfo } from './useApi'

/** 全球通用品牌名，无需按语言翻译；卡组织走 i18n（products.paymentCard） */
const BRAND_LABELS: Record<string, string> = {
  paypal: 'PayPal',
  apple_pay: 'Apple Pay',
  google_pay: 'Google Pay',
}

export async function usePaymentMethods() {
  const { fetchPaymentChannels } = useApi()
  const { t } = useI18n()

  // SSR 首屏即带出付款方式行，避免 hydration 后布局跳变
  const { data, pending, error, refresh } = await useAsyncData<PaymentChannelInfo[]>(
    'payment-channels',
    async () => {
      try {
        const res = await fetchPaymentChannels()
        // 未配置凭证的渠道视同不可用，避免前台展示必然失败的付款方式
        return (res?.channels || []).filter((c) => c.available)
      } catch {
        // 接口异常时降级为空：付款方式行整体隐藏，不影响浏览与下单主流程
        return []
      }
    },
  )

  const channels = computed(() => data.value || [])

  /** 去重保序的付款方式 key（按通道声明顺序聚合） */
  const methods = computed(() => {
    const seen = new Set<string>()
    for (const ch of channels.value) {
      for (const m of ch.display_methods || []) {
        if (m && !seen.has(m)) seen.add(m)
      }
    }
    return [...seen]
  })

  /** 可直接渲染的付款方式文案 */
  const methodLabels = computed(() =>
    methods.value.map((m) => (m === 'card' ? t('products.paymentCard') : BRAND_LABELS[m] || m))
  )

  /** 可用支付渠道名（结账页据此渲染支付选项） */
  const channelNames = computed(() => channels.value.map((c) => c.channel))

  return { channels, channelNames, methods, methodLabels, pending, error, refresh }
}
