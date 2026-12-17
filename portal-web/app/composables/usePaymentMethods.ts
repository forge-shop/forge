/**
 * 付款方式 composable — 单一真相源：后端 /orders/payment-channels
 *
 * 两个维度彻底解耦：
 * - 支付通道（channel）：真正收单的实现（stripe / paypal / mock）
 * - 付款方式（method）：顾客在界面上看到的选项，由各通道能力 display_methods 声明
 *
 * 因此：后台停用某个通道，它声明的付款方式随之消失；任何通道都不为别的通道伪造标签
 * （mock 展示为「测试支付」，不再冒充信用卡）；接口异常时不兜底、不静默假支付。
 */
import type { PaymentChannelInfo, PaymentMethodChannels } from './useApi'

/** 全球通用品牌名，无需按语言翻译；卡组织 / 测试支付走 i18n */
const BRAND_LABELS: Record<string, string> = {
  paypal: 'PayPal',
  apple_pay: 'Apple Pay',
  google_pay: 'Google Pay',
}

export interface PaymentMethodOption {
  /** 付款方式 key：落库 payment_method、提交支付时使用 */
  method: string
  /** 实际收单通道（后端 method_channels 给出的首选可用通道） */
  channel: string
  /** 该通道的支付流程：redirect / popup / mock … */
  flow: string
  /** 已本地化的展示文案 */
  label: string
}

export async function usePaymentMethods() {
  const { fetchPaymentChannels } = useApi()
  const { t } = useI18n()

  // SSR 首屏即带出付款方式行，避免 hydration 后布局跳变
  const { data, pending, error, refresh } = await useAsyncData<{
    channels: PaymentChannelInfo[]
    method_channels: PaymentMethodChannels
  }>('payment-channels', async () => {
    try {
      const res = await fetchPaymentChannels()
      return {
        // 未配置凭证的渠道视同不可用，避免前台展示必然失败的付款方式
        channels: (res?.channels || []).filter((c) => c.available),
        method_channels: res?.method_channels || {},
      }
    } catch {
      // 接口异常时不给任何兜底方式：宁可提示「暂不可用」，也不静默假支付
      return { channels: [], method_channels: {} }
    }
  })

  const channels = computed(() => data.value?.channels || [])
  const methodChannels = computed<PaymentMethodChannels>(() => data.value?.method_channels || {})

  const labelOf = (method: string): string => {
    if (method === 'card') return t('products.paymentCard')
    if (method === 'mock') return t('products.paymentMock')
    return BRAND_LABELS[method] || method
  }

  /** 付款方式选项（按后端渠道顺序聚合，去重保序） */
  const options = computed<PaymentMethodOption[]>(() => {
    const out: PaymentMethodOption[] = []
    const seen = new Set<string>()
    for (const ch of channels.value) {
      for (const method of ch.display_methods || []) {
        if (!method || seen.has(method)) continue
        seen.add(method)
        // 后端给出的首选可用通道优先；字段缺失时退回当前声明者
        const owner =
          (methodChannels.value[method] || []).find((name) => channels.value.some((c) => c.channel === name)) ||
          ch.channel
        const flow = channels.value.find((c) => c.channel === owner)?.flow || ch.flow
        out.push({ method, channel: owner, flow, label: labelOf(method) })
      }
    }
    return out
  })

  const methods = computed(() => options.value.map((o) => o.method))
  const methodLabels = computed(() => options.value.map((o) => o.label))
  /** 可用支付通道名（诊断/埋点用，渲染请用 options） */
  const channelNames = computed(() => channels.value.map((c) => c.channel))
  /** 站点当前没有任何可用付款方式（接口异常或后台全部停用） */
  const noPaymentMethod = computed(() => !pending.value && options.value.length === 0)

  return {
    channels,
    channelNames,
    options,
    methods,
    methodLabels,
    noPaymentMethod,
    pending,
    error,
    refresh,
  }
}
