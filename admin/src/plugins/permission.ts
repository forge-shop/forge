import type { App, Directive, DirectiveBinding } from 'vue';
import { computed, watch } from 'vue';
import { useAuthStore } from '@/store/modules/auth';

/**
 * Button-level permission helper (TM-10).
 *
 * Permission codes follow the backend contract `resource:action`
 * (see `backend/src/forge/main/rbac.py::_has_permission`).
 * `super_admin` is granted `'*'`, which matches every code.
 */
export type PermissionCode = string;

/** Internal state kept on the element between directive lifecycles. */
interface PermissionElementState {
  display?: string;
  hiddenByPermission?: boolean;
}

const stateMap = new WeakMap<HTMLElement, PermissionElementState>();

function normalizeRequired(required?: string | string[] | null): string[] {
  if (!required) return [];
  return (Array.isArray(required) ? required : [required])
    .map(item => (typeof item === 'string' ? item.trim() : ''))
    .filter(Boolean);
}

/**
 * Pure permission matcher — safe to use outside of components (e.g. unit tests).
 *
 * @param permissions permission codes owned by the current admin user (`'*'` means all)
 * @param required required code(s); empty/undefined means "no restriction"
 */
export function matchPermission(permissions: string[], required?: string | string[] | null): boolean {
  const requiredCodes = normalizeRequired(required);
  if (!requiredCodes.length) return true;
  if (permissions.includes('*')) return true;
  return requiredCodes.some(code => permissions.includes(code));
}

/**
 * Reactive permission helper for `v-if` / script logic, mirroring `v-permission`.
 *
 * Usage:
 *   const { can } = usePermission();
 *   const canManage = computed(() => can('users:manage'));
 */
export function usePermission() {
  const authStore = useAuthStore();
  const permissions = computed<string[]>(() => authStore.userInfo.permissions || []);
  const ready = computed(() => authStore.permissionsLoaded);

  function can(required?: string | string[] | null): boolean {
    // Permissions not fetched yet: stay optimistic, the API layer enforces RBAC anyway.
    if (!ready.value) return true;
    return matchPermission(permissions.value, required);
  }

  return { permissions, ready, can };
}

/**
 * Applies the permission decision to a single element.
 *
 * - permissions not loaded yet: hide the element (never leave a privileged button visible)
 * - loaded + allowed: restore the element
 * - loaded + denied: remove the element from the DOM
 */
function applyPermission(el: HTMLElement, required: string[], permissions: string[], loaded: boolean) {
  const state = stateMap.get(el) || {};
  stateMap.set(el, state);

  if (!loaded) {
    if (state.display === undefined) state.display = el.style.display;
    el.style.display = 'none';
    state.hiddenByPermission = true;
    return;
  }

  if (matchPermission(permissions, required)) {
    if (state.hiddenByPermission) {
      el.style.display = state.display ?? '';
      state.hiddenByPermission = false;
    }
    return;
  }

  el.parentNode?.removeChild(el);
}

function checkPermission(el: HTMLElement, binding: DirectiveBinding<string | string[]>) {
  const required = normalizeRequired(binding.value);
  if (!required.length) return;

  const authStore = useAuthStore();
  const loaded = authStore.permissionsLoaded;
  applyPermission(el, required, authStore.userInfo.permissions || [], loaded);

  // Permissions usually arrive right after login/refresh: re-evaluate once they are ready.
  if (!loaded) {
    const stop = watch(
      () => authStore.permissionsLoaded,
      ready => {
        applyPermission(el, required, authStore.userInfo.permissions || [], ready);
        if (ready) stop();
      }
    );
    // Guard against elements removed before permissions arrive (avoids leaking the watcher).
    watch(
      () => el.isConnected,
      connected => {
        if (!connected) stop();
      }
    );
  }
}

/**
 * v-permission directive — button-level permission control.
 *
 * Usage:
 *   <NButton v-permission="'products:edit'">Edit</NButton>
 *   <NButton v-permission="['products:edit', 'products:create']">Edit or Create</NButton>
 *
 * When the user lacks the required permission(s), the element is removed from the DOM.
 */
const vPermission: Directive<HTMLElement, string | string[]> = {
  mounted(el, binding) {
    checkPermission(el, binding);
  }
};

export function setupPermissionDirective(app: App) {
  app.directive('permission', vPermission);
}