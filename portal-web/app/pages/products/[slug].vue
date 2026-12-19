<!-- Forge -- Product Detail Page -->
<template>
  <div>
    <!-- Breadcrumb -->
    <nav class="max-w-6xl mx-auto text-sm text-neutral-500 dark:text-neutral-400 mb-6">
      <NuxtLink :to="localePath('/')" class="hover:text-accent-600">{{ $t('common.home') }}</NuxtLink>
      <span class="mx-2">/</span>
      <NuxtLink :to="localePath('/products')" class="hover:text-accent-600">{{ $t('common.products') }}</NuxtLink>
      <span class="mx-2">/</span>
      <span class="text-neutral-900 dark:text-neutral-100 truncate">{{ displayName }}</span>
    </nav>

    <!-- Loading -->
    <div v-if="productStore.loading" class="text-center py-20">
      <div class="animate-spin w-8 h-8 border-4 border-accent-200 border-t-accent-600 rounded-full mx-auto" />
      <p class="mt-4 text-neutral-500 dark:text-neutral-400 dark:text-neutral-400">{{ $t('products.loadingProduct') }}</p>
    </div>

    <!-- Error -->
    <div v-else-if="!product" class="text-center py-20">
      <p class="text-neutral-500 dark:text-neutral-400 dark:text-neutral-400 text-lg">{{ $t('products.notFound') }}</p>
      <NuxtLink :to="localePath('/products')" class="mt-4 text-accent-600 hover:underline inline-block">{{ $t('products.backToProducts') }}</NuxtLink>
    </div>

    <!-- Product Detail -->
    <div v-else class="max-w-6xl mx-auto">
      <div class="grid md:grid-cols-2 gap-8 lg:gap-12">
        <!-- Image Gallery -->
        <div>
          <!-- Main Image -->
          <div
            class="bg-neutral-100 dark:bg-stone-800 rounded-xl overflow-hidden aspect-square cursor-zoom-in"
            @click="openLightbox(0)"
          >
            <img
              v-if="activeImage"
              :src="activeImage"
              :alt="activeImageAlt"
              class="w-full h-full object-contain"
            >
            <span v-else class="text-neutral-400 dark:text-neutral-400">{{ $t('products.noImage') }}</span>
          </div>

          <!-- Thumbnails -->
          <div v-if="(product.images && product.images.length > 1)" class="flex gap-2 mt-3">
            <button
              v-for="(img, idx) in product.images"
              :key="idx"
              class="w-16 h-16 rounded-lg border-2 overflow-hidden transition flex-shrink-0"
              :class="activeImage === img ? 'border-accent-500' : 'border-neutral-200 dark:border-neutral-700/60 hover:border-neutral-400'"
              @click="activeImage = img"
            >
              <img :src="img" :alt="imageAlt(img, idx)" class="w-full h-full object-contain bg-white" >
            </button>
          </div>
        </div>

        <!-- Product Info -->
        <div>
          <!-- AI Recommended Badge -->
          <span
            v-if="product.is_ai_generated || product.tags?.includes('ai-recommended')"
            class="inline-block bg-secondary-500 text-white text-xs font-medium px-3 py-1 rounded-full mb-3"
          >
            {{ $t('products.aiRecommended') }}
          </span>

          <h1 class="text-3xl font-bold text-neutral-900 dark:text-neutral-100">{{ displayName }}</h1>

          <!-- SKU -->
          <p v-if="product.sku" class="text-sm text-neutral-400 dark:text-neutral-400 mt-1">SKU: {{ product.sku }}</p>

          <!-- Rating -->
          <div class="flex items-center gap-2 mt-3">
            <span class="text-secondary-400 text-lg">
              {{ '★'.repeat(Math.floor(product.rating || 0)) }}
            </span>
            <span class="text-neutral-300 text-lg">
              {{ '☆'.repeat(5 - Math.floor(product.rating || 0)) }}
            </span>
            <span class="text-sm text-neutral-500 dark:text-neutral-400 dark:text-neutral-400">({{ product.review_count || 0 }} {{ $t('products.reviews') }})</span>
          </div>

          <!-- Price -->
          <div class="mt-4 flex items-baseline gap-3">
            <span class="text-3xl font-bold text-accent-600">
              {{ formatPrice(product.price) }}
            </span>
            <span v-if="product.original_price && product.original_price > product.price" class="text-lg text-neutral-400 dark:text-neutral-400 line-through">
              {{ formatPrice(product.original_price) }}
            </span>
          </div>

          <!-- Inventory Status -->
          <div class="flex items-center gap-2 mt-3">
            <span
              class="w-2.5 h-2.5 rounded-full"
              :class="inventoryClass"
            />
            <span class="text-sm font-medium">{{ inventoryLabel }}</span>
          </div>


          <!-- Variants -->
          <div v-if="product.variants && product.variants.length > 0" class="mt-5">
            <p class="text-sm font-medium text-neutral-700 dark:text-neutral-300 mb-2">{{ $t('products.options') }}:</p>
            <div class="flex flex-wrap gap-2">
              <button
                v-for="v in product.variants"
                :key="v.id"
                class="px-4 py-2 border rounded-lg text-sm transition"
                :class="selectedVariant === v.id
                  ? 'bg-accent-600 text-white border-accent-600'
                  : 'bg-white dark:bg-stone-900 text-neutral-700 dark:text-neutral-300 border-neutral-200 dark:border-neutral-700/60 hover:border-neutral-400'"
                @click="selectedVariant = v.id"
              >
                {{ variantDisplayName(v) }}
              </button>
            </div>
          </div>

          <!-- Quantity & Add to Cart -->
          <div class="mt-6 flex items-center gap-4">
            <div class="flex items-center border rounded-lg">
              <button
                class="px-3 py-2 text-neutral-500 dark:text-neutral-400 dark:text-neutral-400 hover:text-neutral-700 dark:hover:text-neutral-300 disabled:opacity-30"
                :disabled="quantity <= 1"
                @click="quantity--"
              >
                -
              </button>
              <span class="px-4 py-2 font-medium text-neutral-900 dark:text-neutral-100 select-none">{{ quantity }}</span>
              <button
                class="px-3 py-2 text-neutral-500 dark:text-neutral-400 dark:text-neutral-400 hover:text-neutral-700 dark:hover:text-neutral-300"
                :disabled="!isInStock"
                @click="quantity++"
              >
                +
              </button>
            </div>
            <button
              class="flex-1 px-6 py-2.5 bg-accent-600 text-white rounded-lg font-medium hover:bg-accent-500 transition disabled:opacity-50 disabled:cursor-not-allowed"
              :disabled="!isInStock || adding"
              @click="addToCart"
            >
              {{ $t('products.addToCart') }}
            </button>
          </div>

          <!-- Trust Badges（按店铺设置 store.trust_badges 开关控制） -->
          <div v-if="showTrustBadges" class="mt-6 grid grid-cols-3 gap-2 text-center">
            <div v-if="trustBadgeFreeShipping" class="flex flex-col items-center gap-1 rounded-lg border border-neutral-200 dark:border-neutral-700/60 bg-white dark:bg-stone-900 px-2 py-2.5">
              <svg class="w-5 h-5 text-accent-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8">
                <path stroke-linecap="round" stroke-linejoin="round" d="M8 7h8m-8 0a2 2 0 1 1-4 0 2 2 0 0 1 4 0zm8 0a2 2 0 1 0 4 0 2 2 0 0 0-4 0zm-8 3v6m8-6v6m-10 0h12a2 2 0 0 0 2-2v-3a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v3a2 2 0 0 0 2 2z" />
              </svg>
              <span class="text-xs font-medium text-neutral-700 dark:text-neutral-300">{{ freeShippingText }}</span>
            </div>
            <div v-if="trustBadgeReturns" class="flex flex-col items-center gap-1 rounded-lg border border-neutral-200 dark:border-neutral-700/60 bg-white dark:bg-stone-900 px-2 py-2.5">
              <svg class="w-5 h-5 text-accent-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8">
                <path stroke-linecap="round" stroke-linejoin="round" d="M4 4v6h6M20 20v-6h-6M4 16a8 8 0 0 0 14.1 2.5M20 8A8 8 0 0 0 5.9 5.5" />
              </svg>
              <span class="text-xs font-medium text-neutral-700 dark:text-neutral-300">{{ returnsText }}</span>
            </div>
            <div v-if="trustBadgeSecure" class="flex flex-col items-center gap-1 rounded-lg border border-neutral-200 dark:border-neutral-700/60 bg-white dark:bg-stone-900 px-2 py-2.5">
              <svg class="w-5 h-5 text-accent-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8">
                <path stroke-linecap="round" stroke-linejoin="round" d="M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zm7-3a7 7 0 1 1-14 0 7 7 0 0 1 14 0z" />
              </svg>
              <span class="text-xs font-medium text-neutral-700 dark:text-neutral-300">{{ $t('products.trustSecure') }}</span>
            </div>
          </div>

          <!-- Shopping Info（店铺设置 store.shopping_info，垂直列表：运费/送达/退货/进口费/付款方式） -->
          <ul v-if="showShoppingInfo" class="mt-6 space-y-3 text-sm">
            <li v-if="shippingLine" class="flex items-start gap-2.5">
              <svg class="w-5 h-5 text-primary-600 mt-0.5 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8">
                <path stroke-linecap="round" stroke-linejoin="round" d="M8 7h8m-8 0a2 2 0 1 1-4 0 2 2 0 0 1 4 0zm8 0a2 2 0 1 0 4 0 2 2 0 0 0-4 0zm-8 3v6m8-6v6m-10 0h12a2 2 0 0 0 2-2v-3a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v3a2 2 0 0 0 2 2z" />
              </svg>
              <div>
                <p class="text-gray-500">{{ $t('products.shippingFee') }}</p>
                <p class="text-gray-900 font-medium">{{ shippingLine }}</p>
              </div>
            </li>
            <li v-if="deliveryLine" class="flex items-start gap-2.5">
              <svg class="w-5 h-5 text-primary-600 mt-0.5 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8">
                <path stroke-linecap="round" stroke-linejoin="round" d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2m0 0h4a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-9a2 2 0 0 1 2-2h4z" />
              </svg>
              <div>
                <p class="text-gray-500">{{ $t('products.deliveryEstimate') }}</p>
                <p class="text-gray-900 font-medium">{{ deliveryLine }}</p>
              </div>
            </li>
            <li v-if="returnsLine" class="flex items-start gap-2.5">
              <svg class="w-5 h-5 text-primary-600 mt-0.5 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8">
                <path stroke-linecap="round" stroke-linejoin="round" d="M4 4v6h6M20 20v-6h-6M4 16a8 8 0 0 0 14.1 2.5M20 8A8 8 0 0 0 5.9 5.5" />
              </svg>
              <div>
                <p class="text-gray-500">{{ $t('products.returnPolicy') }}</p>
                <p class="text-gray-900 font-medium">{{ returnsLine }}</p>
              </div>
            </li>
            <li v-if="importFeeLine" class="flex items-start gap-2.5">
              <svg class="w-5 h-5 text-primary-600 mt-0.5 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8">
                <path stroke-linecap="round" stroke-linejoin="round" d="M12 3l1.9 5.7a2 2 0 0 0 1.3 1.3L21 12l-5.8 1.9a2 2 0 0 0-1.3 1.3L12 21l-1.9-5.8a2 2 0 0 0-1.3-1.3L3 12l5.8-1.9a2 2 0 0 0 1.3-1.3L12 3z" />
              </svg>
              <div>
                <p class="text-gray-500">{{ $t('products.importFee') }}</p>
                <p class="text-gray-900 font-medium">{{ importFeeLine }}</p>
              </div>
            </li>
            <li v-if="paymentLine" class="flex items-start gap-2.5">
              <svg class="w-5 h-5 text-primary-600 mt-0.5 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8">
                <path stroke-linecap="round" stroke-linejoin="round" d="M3 10h18M3 6h18a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1zm3 8h5" />
              </svg>
              <div>
                <p class="text-gray-500">{{ $t('products.paymentMethods') }}</p>
                <p class="text-gray-900 font-medium">{{ paymentLine }}</p>
              </div>
            </li>
          </ul>

          <!-- Pet Suitability Tags -->
          <div v-if="product.breed_groups && product.breed_groups.length > 0" class="mt-5">
            <p class="text-sm font-medium text-neutral-700 dark:text-neutral-300 mb-2">{{ $t('products.suitableFor') }}:</p>
            <div class="flex flex-wrap gap-2">
              <span
                v-for="bg in product.breed_groups"
                :key="bg"
                class="px-3 py-1 bg-accent-50 text-accent-700 text-xs rounded-full border border-accent-200"
              >
                {{ bg }}
              </span>
            </div>
          </div>

          <!-- Specifications (Collapsible) -->
          <details v-if="productSpecs.length > 0" class="mt-6 group">
            <summary class="text-sm font-medium text-neutral-700 dark:text-neutral-300 cursor-pointer list-none flex items-center gap-1">
              {{ $t('products.specifications') }}
              <span class="transition-transform group-open:rotate-90">&#9654;</span>
            </summary>
            <table class="mt-3 w-full text-sm border-collapse">
              <tbody>
                <tr v-for="spec in productSpecs" :key="spec.label" class="border-b border-neutral-100">
                  <td class="py-2 pe-4 text-neutral-500 dark:text-neutral-400 dark:text-neutral-400 font-medium">{{ $t(`products.spec.${spec.label.toLowerCase()}`) }}</td>
                  <td class="py-2 text-neutral-900 dark:text-neutral-100">{{ spec.value }}</td>
                </tr>
              </tbody>
            </table>
          </details>
        </div>
      </div>

      <!-- Structured Detail Blocks（商品介绍等文案由详情块承载，避免与 description 重复渲染） -->
      <section v-if="detailBlocks.length" class="mt-16">
        <h2 class="text-2xl font-bold text-neutral-900 dark:text-neutral-100 mb-6">{{ $t('products.detailsTitle') }}</h2>
        <DetailBlocks :blocks="detailBlocks" />
      </section>

      <!-- Customer Reviews -->
      <section class="mt-16">
        <h2 class="text-2xl font-bold text-neutral-900 dark:text-neutral-100 mb-6">{{ $t('reviews.productTitle') }}</h2>
        <div v-if="reviewsLoading" class="text-sm text-neutral-500 dark:text-neutral-400 dark:text-neutral-400 py-4">{{ $t('common.loading') }}</div>
        <template v-else-if="productReviews.length > 0">
          <div v-if="reviewSummary" class="flex items-center gap-4 bg-neutral-50 dark:bg-stone-950 border border-neutral-200 dark:border-neutral-700/60 rounded-lg p-4 mb-6">
            <div class="text-center">
              <div class="text-3xl font-bold text-neutral-900 dark:text-neutral-100">{{ reviewSummary.average_rating }}</div>
              <div class="text-yellow-400 text-sm mt-1">
                <span v-for="s in 5" :key="s" :class="s <= Math.round(reviewSummary.average_rating) ? '' : 'opacity-30'">★</span>
              </div>
            </div>
            <div class="text-sm text-neutral-600 dark:text-neutral-400 dark:text-neutral-400">
              <p>{{ $t('reviews.avgLabel') }} · {{ $t('reviews.totalLabel', { count: reviewSummary.review_count }) }}</p>
              <div class="mt-2 space-y-1">
                <div
                  v-for="star in [5, 4, 3, 2, 1]"
                  :key="star"
                  class="flex items-center gap-2"
                >
                  <span class="w-8 text-neutral-500 dark:text-neutral-400 dark:text-neutral-400">{{ star }}★</span>
                  <div class="flex-1 h-2 bg-neutral-200 dark:bg-stone-800 rounded overflow-hidden">
                    <div
                      class="h-full bg-yellow-400"
                      :style="{ width: (reviewSummary.review_count ? (reviewSummary.distribution?.[star] || 0) / reviewSummary.review_count * 100 : 0) + '%' }"
                    />
                  </div>
                  <span class="w-6 text-xs text-neutral-400 dark:text-neutral-400 text-end">{{ reviewSummary.distribution?.[star] || 0 }}</span>
                </div>
              </div>
            </div>
          </div>
          <ul class="space-y-4">
            <li
              v-for="rv in productReviews"
              :key="rv.id"
              class="border border-neutral-200 dark:border-neutral-700/60 rounded-lg p-4"
            >
              <div class="flex items-center justify-between mb-2">
                <div class="text-yellow-400 text-sm">
                  <span v-for="s in 5" :key="s" :class="s <= rv.rating ? '' : 'opacity-30'">★</span>
                </div>
                <span class="text-xs text-neutral-400 dark:text-neutral-400">{{ formatReviewDate(rv.created_at) }}</span>
              </div>
              <p v-if="rv.title" class="font-medium text-neutral-900 dark:text-neutral-100">{{ rv.title }}</p>
              <p v-if="rv.content" class="text-sm text-neutral-600 dark:text-neutral-400 dark:text-neutral-400 mt-1">{{ rv.content }}</p>
            </li>
          </ul>
        </template>
        <div v-else class="border border-dashed border-neutral-300 dark:border-neutral-700 rounded-lg p-8 text-center text-sm text-neutral-500 dark:text-neutral-400 dark:text-neutral-400">
          {{ $t('reviews.empty') }}
        </div>
      </section>

      <!-- Related Products -->
      <section v-if="relatedProducts.length > 0" class="mt-16">
        <h2 class="text-2xl font-bold text-neutral-900 dark:text-neutral-100 mb-6">{{ $t('products.relatedTitle') }}</h2>
        <div class="flex gap-6 overflow-x-auto pb-4 scrollbar-hide">
          <div
            v-for="rp in relatedProducts"
            :key="rp.id"
            class="min-w-[240px] max-w-[240px] flex-shrink-0"
          >
            <ProductCard :product="rp" />
          </div>
        </div>
      </section>
    </div>

    <!-- Lightbox -->
    <div
      v-if="lightboxOpen"
      class="fixed inset-0 z-50 bg-black/90 flex items-center justify-center"
      @click.self="closeLightbox"
    >
      <button
        class="absolute top-4 end-4 text-white/90 hover:text-white text-3xl leading-none p-2"
        aria-label="Close"
        @click="closeLightbox"
      >
        &times;
      </button>
      <button
        v-if="lightboxImages.length > 1"
        class="absolute start-4 rtl:rotate-180 text-white/90 hover:text-white text-4xl leading-none p-2"
        aria-label="Previous"
        @click="prevLightbox"
      >
        &#8249;
      </button>
      <img
        v-if="lightboxImages.length"
        :src="lightboxImages[lightboxIndex]"
        :alt="imageAlt(lightboxImages[lightboxIndex], lightboxIndex)"
        class="max-w-[90vw] max-h-[90vh] object-contain rounded-lg"
      >
      <button
        v-if="lightboxImages.length > 1"
        class="absolute end-4 rtl:rotate-180 text-white/90 hover:text-white text-4xl leading-none p-2"
        aria-label="Next"
        @click="nextLightbox"
      >
        &#8250;
      </button>
      <span v-if="lightboxImages.length > 1" class="absolute bottom-4 text-white/80 text-sm">
        {{ lightboxIndex + 1 }} / {{ lightboxImages.length }}
      </span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { useProductStore } from '~/stores/product'
import { useCartStore } from '~/stores/cart'
import { useAuthStore } from '~/stores/auth'
import { useCurrency } from '~/composables/useCurrency'
import { useApi } from '~/composables/useApi'
import { useToast } from '~/composables/useToast'
import ProductCard from '~/components/products/ProductCard.vue'
import DetailBlocks from '~/components/products/DetailBlocks.vue'
import { clampSeoDescription, clampSeoTitle } from '~/utils/seo'

const localePath = useLocalePath()

const route = useRoute()
const productStore = useProductStore()
const cartStore = useCartStore()
const { fetchProductReviews } = useApi()
const { t, locale } = useI18n()
const { formatPrice } = useCurrency()
const { toast } = useToast()
const authStore = useAuthStore()

const product = computed(() => productStore.currentProduct)

// SSR 预取：商品详情在服务端加载，保证首屏 HTML 含商品名/标题/正文（SEO 与分享卡片）
await useAsyncData(
  () => `product-detail-${route.params.slug}`,
  async () => {
    if (!route.params.slug) return null
    await productStore.loadProduct(String(route.params.slug))
    return productStore.currentProduct
  },
  { watch: [() => route.params.slug] }
)

const activeImage = ref('')
const quantity = ref(1)
const adding = ref(false)
const selectedVariant = ref<string | null>(null)
const relatedProducts = ref<any[]>([])
const productReviews = ref<any[]>([])
const reviewsLoading = ref(false)
const reviewSummary = ref<any>(null)
const lightboxOpen = ref(false)
const lightboxIndex = ref(0)
const lightboxImages = computed(() => product.value?.images || [])

// 语言映射：C 端 locale(zh/en/ar/de/fr) → 后端翻译 key（zh-cn/es/de 等）
const backendLocaleKey = computed(() => {
  const l = locale.value
  if (l === 'zh') return 'zh-cn'
  return l
})

function localizedText(translations: Record<string, string> | undefined, fallback: string): string {
  if (!translations) return fallback || ''
  const key = backendLocaleKey.value
  if (translations[key]) return translations[key]
  if (translations[locale.value]) return translations[locale.value]
  if (translations.en) return translations.en
  return fallback || ''
}

function variantDisplayName(v: any): string {
  return localizedText(v?.name_translations, v?.name || '')
}

// SEO 多语言：seo_translations[locale] 逐级回退，未填则返回 undefined 走基准语言
function localizedSeo(seoKey: 'title' | 'description' | 'keywords'): string | string[] | undefined {
  const p = product.value
  const t = p?.seo_translations || {}
  const entry = t[backendLocaleKey.value] || t[locale.value] || t.en || {}
  const v = entry[seoKey]
  if (v === undefined || v === null || v === '') return undefined
  return v
}

const displayName = computed(() =>
  localizedText(product.value?.name_translations, product.value?.name || '')
)

const displayDescription = computed(() =>
  localizedText(product.value?.description_translations, product.value?.description || '')
)

const detailBlocks = computed(() => {
  const p = product.value
  if (!p) return []
  // 详情块多语言：优先当前 locale 的整组块，逐级回退到 en / 基准块（Shopify 字段级模型）
  const translations = p.detail_blocks_translations || {}
  const key = backendLocaleKey.value
  if (translations[key]?.length) return translations[key]
  if (translations[locale.value]?.length) return translations[locale.value]
  if (translations.en?.length) return translations.en
  return p.detail_blocks || []
})

// 图片 alt：当前语种翻译 → 基准 alt → 商品名（SEO/无障碍）
function imageAlt(img: string, idx: number): string {
  const detail = product.value?.image_details?.find((d) => d.url === img)
  const tr = detail?.alt_translations || {}
  return (
    tr[backendLocaleKey.value] ||
    tr[locale.value] ||
    tr.en ||
    detail?.alt ||
    `${displayName.value} - ${idx + 1}`
  )
}

const activeImageAlt = computed(() => {
  if (!product.value || !activeImage.value) return displayName.value
  return imageAlt(activeImage.value, 0)
})

// 信任标识：按店铺设置 store.trust_badges 的 enabled 开关控制展示
const trustBadges = computed(() => product.value?.trust_badges)
const showTrustBadges = computed(
  () =>
    !!trustBadges.value?.free_shipping?.enabled ||
    !!trustBadges.value?.returns?.enabled ||
    !!trustBadges.value?.secure_checkout?.enabled
)
const trustBadgeFreeShipping = computed(() => !!trustBadges.value?.free_shipping?.enabled)
const trustBadgeReturns = computed(() => !!trustBadges.value?.returns?.enabled)
const trustBadgeSecure = computed(() => !!trustBadges.value?.secure_checkout?.enabled)
const freeShippingText = computed(() => {
  const fs = trustBadges.value?.free_shipping
  if (!fs?.enabled) return ''
  const price = Number(product.value?.price ?? 0)
  const threshold = Number(fs.threshold ?? 0)
  if (threshold > 0 && price >= threshold) {
    return t('products.trustFreeShipping')
  }
  if (threshold > 0) {
    return t('products.trustFreeShippingOver', { threshold })
  }
  if (fs.fee != null && fs.fee > 0) {
    return t('products.shippingFlatRate', { amount: formatPrice(fs.fee) })
  }
  return t('products.trustFreeShipping')
})
const returnsText = computed(() => {
  const r = trustBadges.value?.returns
  if (!r?.enabled) return ''
  return r.days ? t('products.trustReturnsDays', { days: r.days }) : t('products.trustReturns')
})

// 购物信息：按店铺设置 store.shopping_info 各 enabled 开关控制展示
const shoppingInfo = computed(() => product.value?.shopping_info)

// 付款方式标签随支付通道联动（/orders/payment-channels），店铺设置只控制是否展示
const { methodLabels } = await usePaymentMethods()

const shippingLine = computed(() => {
  const fs = trustBadges.value?.free_shipping
  if (!fs?.enabled) return ''
  if (fs.threshold != null && fs.threshold > 0) {
    return t('products.shippingFreeOver', { amount: formatPrice(fs.threshold) })
  }
  if (fs.fee != null && fs.fee > 0) {
    return t('products.shippingFlatRate', { amount: formatPrice(fs.fee) })
  }
  return ''
})

const deliveryLine = computed(() => {
  const d = shoppingInfo.value?.delivery
  if (!d?.enabled) return ''
  if (d.estimated_dates?.from && d.estimated_dates?.to) {
    return t('products.deliveryRange', { from: d.estimated_dates.from, to: d.estimated_dates.to })
  }
  const minDays = (d.handling_days || 0) + (d.transit_min_days || 0)
  const maxDays = (d.handling_days || 0) + (d.transit_max_days || 0)
  if (maxDays > 0) {
    return minDays === maxDays
      ? t('products.deliveryDays', { count: minDays })
      : t('products.deliveryDaysRange', { min: minDays, max: maxDays })
  }
  return ''
})

const returnsLine = computed(() => {
  const r = trustBadges.value?.returns
  if (!r?.enabled) return ''
  const base = r.days ? t('products.returnsDays', { days: r.days }) : t('products.returnsAllowed')
  return r.buyer_pays_shipping ? `${base} · ${t('products.buyerPaysReturnShipping')}` : base
})

const importFeeLine = computed(() => {
  const f = shoppingInfo.value?.import_fee
  if (!f?.enabled) return ''
  const amount = f.amount != null && f.amount > 0 ? formatPrice(f.amount) : ''
  if (f.label) return amount ? `${f.label} ${amount}` : f.label
  return amount ? t('products.importFeeAmount', { amount }) : t('products.importFeeIncluded')
})

const paymentLine = computed(() => {
  // 店铺设置只管「是否展示」；具体标签由支付通道联动决定，不读手选清单
  if (!shoppingInfo.value?.payment_methods?.enabled) return ''
  return methodLabels.value.join(', ')
})

const showShoppingInfo = computed(
  () => !!shippingLine.value || !!deliveryLine.value || !!returnsLine.value || !!importFeeLine.value || !!paymentLine.value
)

function openLightbox(idx: number) {
  if (!lightboxImages.value.length) return
  lightboxIndex.value = idx
  lightboxOpen.value = true
}

function closeLightbox() {
  lightboxOpen.value = false
}

function prevLightbox() {
  const len = lightboxImages.value.length
  if (!len) return
  lightboxIndex.value = (lightboxIndex.value - 1 + len) % len
}

function nextLightbox() {
  const len = lightboxImages.value.length
  if (!len) return
  lightboxIndex.value = (lightboxIndex.value + 1) % len
}

// SEO：seo_translations[locale] 优先，回退基准 seo_*；标题/描述按搜索结果建议长度收敛
useSeoMeta({
  title: () => {
    const raw = (localizedSeo('title') as string | undefined) || product.value?.seo_title || displayName.value
    return clampSeoTitle(raw) || raw
  },
  description: () => {
    const raw = (localizedSeo('description') as string | undefined) || product.value?.seo_description || displayDescription.value
    return clampSeoDescription(raw) || raw
  },
  keywords: () => {
    const kws = (localizedSeo('keywords') as string[] | undefined) || product.value?.seo_keywords || undefined
    if (!kws) return undefined
    return Array.isArray(kws) ? kws.join(', ') : kws
  },
  ogTitle: () => displayName.value,
  ogDescription: () => displayDescription.value,
  ogImage: () => product.value?.main_image || product.value?.images?.[0] || undefined,
})

useHead(() => {
  const p = product.value
  if (!p) return {}
  return {
    script: [
      {
        type: 'application/ld+json',
        innerHTML: JSON.stringify({
          '@context': 'https://schema.org',
          '@type': 'Product',
          name: displayName.value,
          sku: p.sku,
          description: displayDescription.value,
          image: p.main_image ? [p.main_image] : (p.images || []),
          offers: {
            '@type': 'Offer',
            price: p.price,
            priceCurrency: 'USD',
            availability: (p.inventory ?? 0) > 0 ? 'https://schema.org/InStock' : 'https://schema.org/OutOfStock',
          },
          ...(p.rating ? { aggregateRating: { '@type': 'AggregateRating', ratingValue: p.rating, reviewCount: p.review_count || 0 } } : {}),
        }),
      },
    ],
  }
})

function formatReviewDate(value: string | null) {
  if (!value) return ''
  return new Date(value).toLocaleDateString()
}

const isInStock = computed(() => {
  const inv = product.value?.inventory
  return inv == null || inv > 0
})

const inventoryClass = computed(() => {
  const inv = product.value?.inventory
  if (inv == null) return 'bg-neutral-300'
  if (inv <= 0) return 'bg-red-500'
  if (inv <= 5) return 'bg-yellow-500'
  return 'bg-green-500'
})

const inventoryLabel = computed(() => {
  const inv = product.value?.inventory
  if (inv == null) return t('products.inStock')
  if (inv <= 0) return t('products.outOfStock')
  if (inv <= 5) return `${t('products.lowStock')} - ${t('products.onlyLeft', { count: inv })}`
  return t('products.inStock')
})

const productSpecs = computed(() => {
  const p = product.value
  if (!p) return []
  const specs: { label: string; value: string }[] = []
  if (p.weight) specs.push({ label: 'weight', value: p.weight })
  if (p.dimensions) specs.push({ label: 'dimensions', value: p.dimensions })
  if (p.material) specs.push({ label: 'material', value: p.material })
  if (p.ingredients) specs.push({ label: 'ingredients', value: p.ingredients })
  return specs
})

async function addToCart() {
  const p = product.value
  if (!p || adding.value) return
  adding.value = true
  try {
    await cartStore.addItem({
      product: {
        id: String(p.id),
        name: p.name,
        price: Number(p.price) || 0,
        image: p.images?.[0] || '',
      },
      quantity: quantity.value,
    })
    toast.success(t('products.addedToCart', { name: p.name }))
    quantity.value = 1
  } catch {
    // 未登录：明确提示并引导登录；其余失败给可重试提示，不再静默无响应
    if (!authStore.isAuthenticated) {
      toast.error(t('products.loginRequired'))
      navigateTo(localePath(`/login?redirect=${encodeURIComponent(route.fullPath)}`))
      return
    }
    toast.error(t('products.addToCartFailed'))
  } finally {
    adding.value = false
  }
}

watchEffect(() => {
  const images = product.value?.images
  if (images?.length) {
    const main = product.value?.main_image
    activeImage.value = main && images.includes(main) ? main : images[0]
  }
})

onMounted(async () => {
  // 商品详情已在 setup 阶段 SSR 预取（useAsyncData），这里只处理挂载后的事项
  // 数字 ID 老链接自动重定向到 slug URL（SEO / 链接统一）
  const rawSlug = route.params.slug as string
  if (rawSlug && /^\d+$/.test(rawSlug) && product.value?.slug && String(product.value.slug) !== rawSlug) {
    await navigateTo(localePath(`/products/${product.value.slug}`), { replace: true })
    return
  }
  if (product.value) {
    reviewsLoading.value = true
    try {
      const res = await fetchProductReviews(product.value.id)
      productReviews.value = res?.items || []
      reviewSummary.value = res?.summary || null
    } catch {
      productReviews.value = []
      reviewSummary.value = null
    } finally {
      reviewsLoading.value = false
    }
  }
  if (productStore.products.length === 0) {
    await productStore.loadProducts({ page_size: 4 } as any)
  }
  relatedProducts.value = productStore.products.filter(
    (p) => String(p.id) !== String(product.value?.id)
  ).slice(0, 4)
})

onMounted(() => {
  window.addEventListener('keydown', onLightboxKeydown)
})

onUnmounted(() => {
  window.removeEventListener('keydown', onLightboxKeydown)
})

function onLightboxKeydown(e: KeyboardEvent) {
  if (!lightboxOpen.value) return
  if (e.key === 'Escape') {
    closeLightbox()
  } else if (e.key === 'ArrowLeft') {
    prevLightbox()
  } else if (e.key === 'ArrowRight') {
    nextLightbox()
  }
}
</script>