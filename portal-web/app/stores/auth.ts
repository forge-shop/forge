// Forge — Auth Store
//
// 认证载体（TM-05 / TM-06）
// ------------------------------------------------------------------
// 原有实现把 access token 存在 `forge_token` Cookie 并由 JS 读写，等同 XSS 可直接
// 窃取会话。改造后：
//   - 真实凭据只存在于后端下发的 httpOnly Cookie（forge_access / forge_refresh），
//     前端 JS 读不到；
//   - 前端只保留 `forge_session` 这个**非敏感**标记（值恒为 "1"），用于 SSR / 客户端
//     快速判断「可能已登录」，真实身份仍以 /auth/me 结果为准；
//   - 所有请求通过 credentials: "include" 携带 Cookie，401 时先尝试 refresh 轮换后
//     重试一次，仍失败才清状态回登录页。
import { defineStore } from "pinia";
import { useCookie } from "#app";

interface AuthUser {
  id: number | string;
  email: string;
  name: string;
  role: string;
}

interface AuthResponse {
  user_id: number | string;
  user: AuthUser;
  /** access token 存活秒数，仅用于提示，不是凭据 */
  expires_in?: number;
}

interface MeResponse {
  user_id: number | string;
  email: string;
  name: string;
  role: string;
}

interface RefreshResponse {
  user_id?: number | string;
  email?: string;
  expires_in?: number;
}

export const useAuthStore = defineStore("auth", () => {
  const API_BASE = useRuntimeConfig().public.apiBase;
  const user = ref<AuthUser | null>(null);
  // 仅登录状态标记，不含任何凭据；必须对 JS 可读，SSR 首屏据此决定是否请求 /auth/me
  const sessionFlag = useCookie<string | null>("forge_session", {
    maxAge: 60 * 60 * 24 * 7,
    sameSite: "lax",
    secure: import.meta.env.PROD,
  });
  const loading = ref(false);

  const isAuthenticated = computed(() => !!sessionFlag.value);
  const isLoading = computed(() => loading.value);

  function applyUser(res: AuthResponse | MeResponse) {
    const payload = "user" in res ? res.user : res;
    user.value = {
      id: "user_id" in res ? res.user_id : (payload as AuthUser).id,
      email: payload.email,
      name: payload.name,
      role: payload.role ?? "",
    };
    sessionFlag.value = "1";
  }

  function clearSession() {
    sessionFlag.value = null;
    user.value = null;
  }

  async function login(email: string, password: string) {
    loading.value = true;
    try {
      const res = await $fetch<AuthResponse>(`${API_BASE}/auth/login`, {
        method: "POST",
        body: { email, password },
        credentials: "include",
      });
      applyUser(res);
    } finally {
      loading.value = false;
    }
  }

  async function register(data: {
    email: string;
    password: string;
    name: string;
  }) {
    loading.value = true;
    try {
      const res = await $fetch<AuthResponse>(`${API_BASE}/auth/register`, {
        method: "POST",
        body: data,
        credentials: "include",
      });
      applyUser(res);
      return { success: true };
    } finally {
      loading.value = false;
    }
  }

  /** 用 httpOnly refresh Cookie 换取新的 access Cookie；成功返回 true。 */
  async function refreshSession(): Promise<boolean> {
    try {
      await $fetch<RefreshResponse>(`${API_BASE}/auth/refresh`, {
        method: "POST",
        credentials: "include",
      });
      sessionFlag.value = "1";
      return true;
    } catch {
      return false;
    }
  }

  async function fetchUser() {
    if (!sessionFlag.value) return;
    loading.value = true;
    try {
      const res = await $fetch<MeResponse>(`${API_BASE}/auth/me`, {
        credentials: "include",
      });
      user.value = {
        id: res.user_id,
        email: res.email,
        name: res.name,
        role: res.role ?? "",
      };
      sessionFlag.value = "1";
    } catch (err: any) {
      // access 过期时先尝试轮换，再判定会话失效；网络错误不登出
      const status = err?.response?.status;
      if (status === 401 || status === 403) {
        const refreshed = await refreshSession();
        if (refreshed) {
          try {
            const retry = await $fetch<MeResponse>(`${API_BASE}/auth/me`, {
              credentials: "include",
            });
            user.value = {
              id: retry.user_id,
              email: retry.email,
              name: retry.name,
              role: retry.role ?? "",
            };
            return;
          } catch {
            /* 落到下方统一清理 */
          }
        }
        clearSession();
      }
    } finally {
      loading.value = false;
    }
  }

  async function logout() {
    try {
      await $fetch(`${API_BASE}/auth/logout`, {
        method: "POST",
        credentials: "include",
      });
    } catch {
      // 后端不可达时也要清本地标记，避免前端卡在「已登录」外观
    }
    clearSession();
  }

  return {
    user,
    sessionFlag,
    loading,
    isLoading,
    isAuthenticated,
    login,
    logout,
    register,
    refreshSession,
    fetchUser,
  };
});
