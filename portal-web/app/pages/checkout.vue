<template>
  <div class="max-w-6xl mx-auto px-4 py-8">
    <h1 class="text-3xl font-bold text-neutral-900 dark:text-neutral-100 mb-8">{{ $t('checkout.title') }}</h1>

    <div class="grid lg:grid-cols-3 gap-8">
      <!-- Checkout Form -->
      <div class="lg:col-span-2 space-y-6">
        <!-- Shipping Address -->
        <div class="bg-white dark:bg-stone-900 rounded-xl shadow-sm border p-6">
          <h2 class="text-lg font-semibold text-neutral-900 dark:text-neutral-100 mb-4">{{ $t('checkout.shippingAddress') }}</h2>
          <div class="grid grid-cols-2 gap-4">
            <div>
              <label class="block text-sm font-medium text-neutral-700 dark:text-neutral-300 mb-1">{{ $t('checkout.firstName') }}</label>
              <input
                v-model="form.firstName"
                type="text"
                class="w-full px-3 py-2 border border-neutral-300 dark:border-neutral-700 rounded-md focus:outline-none focus:ring-accent-500 focus:border-accent-500"
              />
            </div>
            <div>
              <label class="block text-sm font-medium text-neutral-700 dark:text-neutral-300 mb-1">{{ $t('checkout.lastName') }}</label>
              <input
                v-model="form.lastName"
                type="text"
                class="w-full px-3 py-2 border border-neutral-300 dark:border-neutral-700 rounded-md focus:outline-none focus:ring-accent-500 focus:border-accent-500"
              />
            </div>
            <div class="col-span-2">
              <label class="block text-sm font-medium text-neutral-700 dark:text-neutral-300 mb-1">{{ $t('checkout.address') }}</label>
              <input
                v-model="form.address"
                type="text"
                class="w-full px-3 py-2 border border-neutral-300 dark:border-neutral-700 rounded-md focus:outline-none focus:ring-accent-500 focus:border-accent-500"
              />
            </div>
            <div>
              <label class="block text-sm font-medium text-neutral-700 dark:text-neutral-300 mb-1">{{ $t('checkout.city') }}</label>
              <input
                v-model="form.city"
                type="text"
                class="w-full px-3 py-2 border border-neutral-300 dark:border-neutral-700 rounded-md focus:outline-none focus:ring-accent-500 focus:border-accent-500"
              />
            </div>
            <div>
              <label class="block text-sm font-medium text-neutral-700 dark:text-neutral-300 mb-1">{{ $t('checkout.zipCode') }}</label>
              <input
                v-model="form.zipCode"
                type="text"
                class="w-full px-3 py-2 border border-neutral-300 dark:border-neutral-700 rounded-md focus:outline-none focus:ring-accent-500 focus:border-accent-500"
              />
            </div>
            <div class="col-span-2">
              <label class="block text-sm font-medium text-neutral-700 dark:text-neutral-300 mb-1">{{ $t('checkout.country') }}</label>
              <select
                v-model="form.country"
                class="w-full px-3 py-2 border border-neutral-300 dark:border-neutral-700 rounded-md focus:outline-none focus:ring-accent-500 focus:border-accent-500"
              >
                <option value="US">United States</option>
                <option value="GB">United Kingdom</option>
                <option value="DE">Germany</option>
                <option value="FR">France</option>
              </select>
            </div>
            <div class="col-span-2">
              <label class="block text-sm font-medium text-neutral-700 dark:text-neutral-300 mb-1">{{ $t('checkout.state') }}</label>
              <input
                v-model="form.state"
                type="text"
                placeholder="CA / BY / ..."
                class="w-full px-3 py-2 border border-neutral-300 dark:border-neutral-700 rounded-md focus:outline-none focus:ring-accent-500 focus:border-accent-500"
              />
            </div>
          </div>
        </div>

        <!-- Payment Method -->
        <div class="bg-white dark:bg-stone-900 rounded-xl shadow-sm border p-6">
          <h2 class="text-lg font-semibold text-neutral-900 dark:text-neutral-100 mb-4">{{ $t('checkout.payment') }}</h2>
          <div class="space-y-3">
            <label
              v-for="opt in payOptions"
              :key="opt.method"
              class="flex items-center gap-3 p-3 border rounded-lg cursor-pointer"
              :class="form.payment === opt.method ? 'border-accent-500 bg-accent-50' : 'border-neutral-200 dark:border-neutral-700/60'"
            >
              <input v-model="form.payment" type="radio" :value="opt.method" class="text-accent-600 focus:ring-accent-500" />
              <span class="text-sm font-medium text-neutral-900 dark:text-neutral-100">{{ opt.label }}</span>
            </label>
          </div>
          <p v-if="methodsPending" class="text-sm text-neutral-500 dark:text-neutral-400">{{ $t('common.loading') }}</p>
          <p v-else-if="noPaymentMethod" class="text-sm text-red-600">{{ $t('checkout.paymentUnavailable') }}</p>
          <p v-if="selectedOption?.flow === 'redirect'" class="mt-3 text-xs text-neutral-500 dark:text-neutral-400">{{ $t('checkout.redirectNote') }}</p>
          <p class="mt-4 text-xs text-neutral-500 dark:text-neutral-400 dark:text-neutral-400">{{ $t('checkout.payAfterOrderNote') }}</p>
        </div>
      </div>

      <!-- Order Summary -->
      <div class="bg-white dark:bg-stone-900 rounded-xl shadow-sm border p-6 h-fit sticky top-24">
        <h3 class="font-semibold text-neutral-900 dark:text-neutral-100 mb-4">{{ $t('checkout.orderSummary') }}</h3>
        <div class="space-y-3">
          <div
            v-for="item in cartStore.items"
            :key="item.product.id"
            class="flex justify-between text-sm"
          >
            <span class="text-neutral-600 dark:text-neutral-400 dark:text-neutral-400 truncate me-2">{{ item.product.name }} x{{ item.quantity }}</span>
            <span class="text-neutral-900 dark:text-neutral-100">{{ formatPrice(item.product.price * item.quantity) }}</span>
          </div>
        </div>
        <div class="border-t mt-4 pt-4 space-y-2 text-sm">
          <div class="flex justify-between text-neutral-600 dark:text-neutral-400 dark:text-neutral-400">
            <span>{{ $t('checkout.subtotal') }}</span>
            <span>{{ formatPrice(cartStore.subtotal) }}</span>
          </div>
          <div class="flex justify-between text-neutral-600 dark:text-neutral-400 dark:text-neutral-400">
            <span>{{ $t('checkout.shipping') }}</span>
            <span>{{ cartStore.shipping > 0 ? formatPrice(cartStore.shipping) : $t('checkout.free') }}</span>
          </div>
          <div v-if="cartStore.tax > 0" class="flex justify-between text-neutral-600 dark:text-neutral-400 dark:text-neutral-400">
            <span>{{ cartStore.taxLabel }}</span>
            <span>{{ formatPrice(cartStore.tax) }}</span>
          </div>
          <div class="flex justify-between font-semibold text-neutral-900 dark:text-neutral-100 pt-2 border-t">
            <span>{{ $t('checkout.total') }}</span>
            <span>{{ formatPrice(cartStore.total) }}</span>
          </div>
        </div>
        <button
          class="w-full mt-6 py-3 bg-accent-600 text-white rounded-lg hover:bg-accent-500 transition font-medium disabled:opacity-50"
          :disabled="submitting || !payOptions.length"
          @click="placeOrder"
        >
          {{ submitting ? $t('checkout.placingOrder') : $t('checkout.placeOrder') }}
        </button>
        <p v-if="error" class="mt-3 text-sm text-red-600 text-center">{{ error }}</p>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useCartStore } from '~/stores/cart'
import { useApi } from '~/composables/useApi'
import { useCurrency } from '~/composables/useCurrency'
import type { PaymentMethodOption } from '~/composables/usePaymentMethods'

definePageMeta({
  middleware: 'auth',
})

const cartStore = useCartStore()
const { formatPrice } = useCurrency()
const { createOrder } = useApi()
const { t } = useI18n()
const { toMessage } = useApiError()
const error = ref('')
const submitting = ref(false)
const router = useRouter()
const localePath = useLocalePath()

const form = reactive({
  firstName: '',
  lastName: '',
  address: '',
  city: '',
  zipCode: '',
  country: 'US',
  state: '',
  payment: '',
})

// 付款方式（后端 /orders/payment-channels 联动）：与商品页共用同一 composable，
// 未启用或未配置凭证的通道不会贡献任何付款方式
const { options: payOptions, noPaymentMethod, pending: methodsPending } = await usePaymentMethods()

type PayOption = PaymentMethodOption

// 选中项的支付流程（redirect 类通道下单后需到渠道页完成支付）
const selectedOption = computed(() => payOptions.value.find(o => o.method === form.payment))

// 默认选中首个可用付款方式，避免提交到已禁用通道
if (!payOptions.value.some(o => o.method === form.payment)) {
  form.payment = payOptions.value[0]?.method || ''
}
watch(payOptions, (opts) => {
  if (!opts.some(o => o.method === form.payment)) form.payment = opts[0]?.method || ''
})

onMounted(() => {
  cartStore.loadCart({ country: form.country, region: form.state })
})

// 辖区变化后重新报价：税费由后端按国家/州省命中税率表返回，前端不硬编码税率
let reloadTimer: ReturnType<typeof setTimeout> | null = null
watch(
  () => [form.country, form.state],
  () => {
    if (reloadTimer) clearTimeout(reloadTimer)
    reloadTimer = setTimeout(() => {
      cartStore.loadCart({ country: form.country, region: form.state })
    }, 300)
  },
)

async function placeOrder() {
  error.value = ''
  if (!cartStore.items.length) {
    error.value = t('cart.emptyTitle')
    return
  }
  // 没有任何可用付款方式时不允许下单：避免生成一笔必然无法支付的订单
  if (!form.payment) {
    error.value = t('checkout.paymentUnavailable')
    return
  }
  submitting.value = true
  try {
    const items = cartStore.items.map((item: any) => ({
      product_id: item.product.id,
      quantity: item.quantity,
    }))
    const order = await createOrder({
      items,
      payment_method: form.payment,
      shipping_address: {
        name: `${form.firstName} ${form.lastName}`.trim(),
        line1: form.address,
        line2: '',
        city: form.city,
        state: form.state,
        postal_code: form.zipCode,
        country: form.country,
        phone: '',
      },
    })
    cartStore.clearCart()
    router.push(localePath(`/orders/${order.order_number || order.id}`))
  } catch (err: any) {
    error.value = toMessage(err)
  } finally {
    submitting.value = false
  }
}
</script>
