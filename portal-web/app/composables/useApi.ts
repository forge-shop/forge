// Forge — API composable
import { useAuthStore } from "~/stores/auth";

/** 支付渠道能力（GET /orders/payment-channels） */
export interface PaymentChannelInfo {
  channel: string
  flow: string // redirect | popup | qr | client_token | mock
  supports_refund: boolean
  supported_currencies: string[]
  /** 该渠道向顾客展示的付款方式（card / paypal / apple_pay / google_pay / mock） */
  display_methods?: string[]
  available: boolean
}

/** 付款方式 -> 支持它的可用通道（顺序即后端渠道优先级） */
export type PaymentMethodChannels = Record<string, string[]>

export function useApi() {
  const API_BASE = useRuntimeConfig().public.apiBase;
  // SSR 阶段 apiBase 是相对路径（/api/v1），原生 $fetch 在 Node 端无法解析；
  // useRequestFetch 会把请求转投内部 Nitro 路由并透传 Cookie，保证服务端预取可用
  const requestFetch = (import.meta.server ? useRequestFetch() : $fetch) as typeof $fetch;

  // 凭据只走 httpOnly Cookie（forge_access），JS 不再持有也不发送 Authorization 头。
  // 浏览器同源请求默认带 Cookie，显式 credentials: "include" 兼容反代 / 跨端口场景。
  const CREDENTIALS = "include" as const;

  /** 游客标识：AI 会话按访客归并，登录后由后端认领到账号 */
  function getGuestHeaders(): Record<string, string> {
    const guestKey = useGuestKey();
    return guestKey ? { "X-Guest-Key": guestKey } : {};
  }

  async function authFetch<T = any>(url: string, opts: any = {}): Promise<T> {
    const buildOpts = (extra: Record<string, any> = {}) => {
      const headers = {
        ...(url.includes("/ai/") ? getGuestHeaders() : {}),
        ...(opts.headers || {}),
        ...(extra.headers || {}),
      };
      return { credentials: CREDENTIALS, ...opts, ...extra, headers };
    };

    try {
      return (await requestFetch(url, buildOpts())) as T;
    } catch (err: any) {
      const status = err?.response?.status;
      // access Cookie 过期（默认 30 分钟）时先用 refresh Cookie 轮换一次再重试，
      // 避免用户在长操作中途被踢回登录页。
      const authStore = useAuthStore();
      if (status === 401 && import.meta.client && authStore.isAuthenticated) {
        const refreshed = await authStore.refreshSession();
        if (refreshed) {
          return (await requestFetch(url, buildOpts())) as T;
        }
      }
      // 会话彻底失效：清本地标记并回登录页，避免流程卡死
      if (status === 401 || status === 403) {
        if (import.meta.client && authStore.isAuthenticated) {
          await authStore.logout();
          const g = globalThis as any;
          if (!g.__forgeAuthRedirecting) {
            g.__forgeAuthRedirecting = true;
            const route = useRoute();
            const localePath = useLocalePath();
            const redirectPath = encodeURIComponent(route.fullPath || '/');
            navigateTo(localePath(`/login?redirect=${redirectPath}`));
          }
        }
      }
      throw err;
    }
  }

  const fetchProducts = async (params?: Record<string, any>) => {
    const query = params ? "?" + new URLSearchParams(params).toString() : "";
    return authFetch(`${API_BASE}/products${query}`);
  };

  const fetchProduct = async (id: string) => {
    return authFetch(`${API_BASE}/products/${id}`);
  };

  const fetchPets = async () => {
    return authFetch(`${API_BASE}/pets/`);
  };

  const fetchPet = async (id: string) => {
    return authFetch(`${API_BASE}/pets/${id}`);
  };

  const createPet = async (data: any) => {
    return authFetch(`${API_BASE}/pets/`, {
      method: "POST",
      body: data,
    });
  };

  const fetchOrders = async (params?: Record<string, any>) => {
    const query = params ? "?" + new URLSearchParams(params).toString() : "";
    return authFetch(`${API_BASE}/orders${query}`);
  };

  const createOrder = async (data: any): Promise<any> => {
    return (await authFetch(`${API_BASE}/orders`, {
      method: "POST",
      body: data,
    })) as any;
  };

  const fetchRegions = async () => {
    return authFetch(`${API_BASE}/regions`);
  };

  const aiChat = async (data: { message: string; conversation_id?: string; pet_id?: string }) => {
    return authFetch(`${API_BASE}/ai/chat`, {
      method: "POST",
      body: data,
    });
  };

  // Product recommendations
  const fetchRecommendations = async (params?: Record<string, any>) => {
    const query = params ? "?" + new URLSearchParams(params).toString() : "";
    return authFetch(`${API_BASE}/products/recommendations${query}`);
  };

  // Pet recommendations
  const fetchPetRecommendations = async (petId: string) => {
    return authFetch(`${API_BASE}/pets/${petId}/recommendations`);
  };

  // CMS Content（按 slug 拉取已发布内容页；未发布/不存在时抛 404，由页面降级为 Coming soon）
  // locale 用于按语言获取独立内容（en/zh），缺省 en
  const fetchContent = async (slug: string, locale: string = 'en') => {
    return authFetch(`${API_BASE}/content/${slug}?locale=${encodeURIComponent(locale)}`);
  };

  const updatePet = async (id: string, data: any) => {
    return authFetch(`${API_BASE}/pets/${id}`, {
      method: "PATCH",
      body: data,
    });
  };

  const deletePet = async (id: string) => {
    return authFetch(`${API_BASE}/pets/${id}`, {
      method: "DELETE",
    });
  };

  // Order detail / cancel / pay / receipt / delete / tracking
  const fetchOrderDetail = async (orderNumber: string) => {
    return authFetch(`${API_BASE}/orders/${orderNumber}`);
  };

  const cancelOrder = async (orderNumber: string, reason?: string) => {
    return authFetch(`${API_BASE}/orders/${orderNumber}/cancel`, {
      method: "POST",
      body: { reason },
    });
  };

  const payOrder = async (orderNumber: string, data: { payment_method: string; card?: Record<string, string> }) => {
    return authFetch(`${API_BASE}/orders/${orderNumber}/pay`, {
      method: "POST",
      body: data,
    });
  };

  // 多渠道支付（P0）：站点启用的支付渠道（含可用性与 flow），供结账/支付弹窗渲染
  const fetchPaymentChannels = async (): Promise<{ channels: PaymentChannelInfo[]; method_channels?: PaymentMethodChannels }> => {
    return (await authFetch(`${API_BASE}/orders/payment-channels`)) as {
      channels: PaymentChannelInfo[];
      method_channels?: PaymentMethodChannels;
    };
  };

  // 多渠道支付（P0）：创建支付会话（mock/paypal/stripe 等渠道）
  // 多渠道支付（P0）：创建支付会话。channel 为收单通道，method 为顾客选择的付款方式（用于元数据）
  const createPaymentSession = async (
    orderNumber: string,
    data: { channel: string; method?: string; return_url?: string; cancel_url?: string },
  ) => {
    return authFetch(`${API_BASE}/orders/${orderNumber}/payment-session`, {
      method: "POST",
      body: data,
    });
  };

  // 多渠道支付（P0）：服务端捕获/确认支付
  const capturePayment = async (orderNumber: string, data: { session_id: string; card?: Record<string, string> }) => {
    return authFetch(`${API_BASE}/orders/${orderNumber}/payment-capture`, {
      method: "POST",
      body: data,
    });
  };

  const confirmReceipt = async (orderNumber: string) => {
    return authFetch(`${API_BASE}/orders/${orderNumber}/confirm-receipt`, {
      method: "POST",
    });
  };

  const updateShippingAddress = async (orderNumber: string, shippingAddress: Record<string, any>) => {
    return authFetch(`${API_BASE}/orders/${orderNumber}/shipping-address`, {
      method: "POST",
      body: { shipping_address: shippingAddress },
    });
  };

  const deleteOrder = async (orderNumber: string) => {
    return authFetch(`${API_BASE}/orders/${orderNumber}`, {
      method: "DELETE",
    });
  };

  // Product reviews
  const fetchMyReviews = async (params?: Record<string, any>) => {
    const query = params ? "?" + new URLSearchParams(params).toString() : "";
    return authFetch(`${API_BASE}/reviews/mine${query}`);
  };

  const submitReview = async (data: {
    order_number: string;
    order_item_id: string;
    rating: number;
    title?: string;
    content?: string;
    images?: string[];
  }) => {
    return authFetch(`${API_BASE}/reviews`, {
      method: "POST",
      body: data,
    });
  };

  const deleteMyReview = async (reviewId: string) => {
    return authFetch(`${API_BASE}/reviews/${reviewId}`, {
      method: "DELETE",
    });
  };

  const fetchProductReviews = async (productId: string | number, params?: Record<string, any>) => {
    const query = params ? "?" + new URLSearchParams(params).toString() : "";
    return authFetch(`${API_BASE}/products/${productId}/reviews${query}`);
  };

  const fetchTracking = async (orderNumber: string) => {
    return authFetch(`${API_BASE}/orders/${orderNumber}/tracking`);
  };

  // Shipments
  const fetchShipments = async (orderId: string): Promise<any[]> => {
    return (await authFetch(`${API_BASE}/orders/${orderId}/shipments`)) as any[];
  };

  // Conversations
  const fetchConversations = async () => {
    return authFetch(`${API_BASE}/ai/conversations`);
  };

  const fetchConversation = async (id: string) => {
    return authFetch(`${API_BASE}/ai/conversations/${id}`);
  };

  const deleteConversation = async (id: string) => {
    return authFetch(`${API_BASE}/ai/conversations/${id}`, {
      method: "DELETE",
    });
  };

  // Cart
  const fetchCart = async (params?: { country?: string; region?: string }): Promise<{
    items: Array<{
      id: string; user_id: string; product_id: string;
      name: string; price: number; quantity: number;
      image: string; subtotal: number;
    }>;
    item_count: number; subtotal: number; tax: number;
    tax_rate?: number; tax_name?: string; tax_label?: string;
    tax_jurisdiction?: string; tax_inclusive?: boolean;
    shipping_cost?: number; shipping: number; total: number;
  }> => {
    const qs = new URLSearchParams();
    if (params?.country) qs.set("country", params.country);
    if (params?.region) qs.set("region", params.region);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return authFetch(`${API_BASE}/cart/items${suffix}`) as any;
  };

  const addToCart = async (data: {
    product_id: string; name: string; price: number;
    quantity: number; image: string;
  }) => {
    return authFetch(`${API_BASE}/cart/items`, {
      method: "POST",
      body: data,
    });
  };

  const updateCartItem = async (itemId: string, quantity: number) => {
    return authFetch(`${API_BASE}/cart/items/${itemId}`, {
      method: "PUT",
      body: { quantity },
    });
  };

  const removeCartItem = async (itemId: string) => {
    return authFetch(`${API_BASE}/cart/items/${itemId}`, {
      method: "DELETE",
    });
  };

  const clearCart = async () => {
    return authFetch(`${API_BASE}/cart/items`, {
      method: "DELETE",
    });
  };

  // --- 售后服务（退货/退款 RMA） ---
  const fetchReturnEligibility = async (orderNumber: string) => {
    return authFetch(`${API_BASE}/returns/eligibility`, {
      query: { order_number: orderNumber },
    });
  };

  const createReturn = async (data: {
    order_number: string
    items: Array<{ order_item_id: string; quantity: number }>
    reason: string
    note?: string
    refund_method?: string
  }) => {
    return authFetch(`${API_BASE}/returns`, {
      method: "POST",
      body: data,
    });
  };

  const fetchMyReturns = async (params?: Record<string, any>) => {
    const query = params ? "?" + new URLSearchParams(params).toString() : "";
    return authFetch(`${API_BASE}/returns${query}`);
  };

  const cancelReturn = async (returnNumber: string, reason?: string) => {
    return authFetch(`${API_BASE}/returns/${returnNumber}/cancel`, {
      method: "POST",
      body: { reason },
    });
  };

  // 客户回填寄回物流单号（审核通过后），用于售后单内物流追踪
  const submitReturnShipment = async (
    returnNumber: string,
    data: { carrier: string; tracking_number: string },
  ) => {
    return authFetch(`${API_BASE}/returns/${returnNumber}/shipment`, {
      method: "POST",
      body: data,
    });
  };

  return {
    fetchProducts,
    fetchProduct,
    fetchPets,
    fetchPet,
    createPet,
    updatePet,
    deletePet,
    fetchOrders,
    createOrder,
    fetchOrderDetail,
    cancelOrder,
    payOrder,
    createPaymentSession,
    capturePayment,
    fetchPaymentChannels,
    confirmReceipt,
    updateShippingAddress,
    deleteOrder,
    fetchTracking,
    fetchShipments,
    fetchMyReviews,
    submitReview,
    deleteMyReview,
    fetchProductReviews,
    fetchRegions,
    aiChat,
    fetchRecommendations,
    fetchPetRecommendations,
    fetchContent,
    fetchConversations,
    fetchConversation,
    deleteConversation,
    fetchCart,
    addToCart,
    updateCartItem,
    removeCartItem,
    clearCart,
    fetchReturnEligibility,
    createReturn,
    fetchMyReturns,
    cancelReturn,
    submitReturnShipment,
  };
}
