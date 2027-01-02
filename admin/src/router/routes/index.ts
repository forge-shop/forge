import type { ElegantRoute, ElegantConstRoute } from '@elegant-router/types';
import { generatedRoutes } from '../elegant/routes';
import { layouts, views } from '../elegant/imports';
import { transformElegantRoutesToVueRoutes } from '../elegant/transform';

const customRoutes = [
  // ============ 1. Dashboard ============
  {
    name: 'dashboard',
    path: '/dashboard',
    component: 'layout.base$view.dashboard',
    meta: {
      title: 'Dashboard',
      i18nKey: 'route.dashboard',
      icon: 'mdi:monitor-dashboard',
      order: 1,
      roles: ['super_admin', 'admin', 'operator', 'support']
    }
  },

  // ============ 2. Merchandise ============
  {
    name: 'merchandise',
    path: '/merchandise',
    meta: {
      title: 'Merchandise',
      i18nKey: 'route.merchandise',
      icon: 'mdi:store',
      order: 2,
      roles: ['super_admin', 'admin', 'operator']
    },
    redirect: '/products',
    children: [
      {
        name: 'products',
        path: '/products',
        component: 'layout.base$view.products',
        meta: {
          title: 'Products',
          i18nKey: 'route.products',
          icon: 'mdi:package-variant',
          order: 1,
          roles: ['super_admin', 'admin', 'operator']
        }
      },
      {
        name: 'products-new',
        path: '/products/new',
        component: 'layout.base$view.products-new',
        meta: {
          title: 'New Product',
          i18nKey: 'route.products-new',
          hideInMenu: true,
          activeMenu: 'products',
          roles: ['super_admin', 'admin', 'operator']
        }
      },
      {
        name: 'products-detail',
        path: '/products/:id',
        component: 'layout.base$view.products-detail',
        meta: {
          title: 'Edit Product',
          i18nKey: 'route.products-detail',
          hideInMenu: true,
          activeMenu: 'products',
          roles: ['super_admin', 'admin', 'operator']
        }
      },
      {
        name: 'categories',
        path: '/categories',
        component: 'layout.base$view.categories',
        meta: {
          title: 'Categories',
          i18nKey: 'route.categories',
          icon: 'mdi:file-tree',
          order: 2,
          roles: ['super_admin', 'admin', 'operator']
        }
      },
      {
        name: 'brands',
        path: '/brands',
        component: 'layout.base$view.brands',
        meta: {
          title: 'Brands',
          i18nKey: 'route.brands',
          icon: 'mdi:label-multiple',
          order: 3,
          roles: ['super_admin', 'admin', 'operator']
        }
      },
      {
        name: 'product-types',
        path: '/product-types',
        component: 'layout.base$view.product-types',
        meta: {
          title: 'Product Types',
          i18nKey: 'route.product-types',
          icon: 'mdi:shape-outline',
          order: 4,
          roles: ['super_admin', 'admin', 'operator']
        }
      },
      {
        name: 'suppliers',
        path: '/suppliers',
        component: 'layout.base$view.suppliers',
        meta: {
          title: 'Suppliers',
          i18nKey: 'route.suppliers',
          icon: 'mdi:truck-delivery',
          order: 5,
          roles: ['super_admin', 'admin']
        }
      },
      {
        name: 'pricing',
        path: '/pricing',
        component: 'layout.base$view.pricing',
        meta: {
          title: 'Pricing',
          i18nKey: 'route.pricing',
          icon: 'mdi:cash-multiple',
          order: 6,
          roles: ['super_admin', 'admin']
        }
      }
    ]
  },

  // ============ 3. Sales ============
  {
    name: 'sales',
    path: '/sales',
    meta: {
      title: 'Sales',
      i18nKey: 'route.sales',
      icon: 'mdi:shopping',
      order: 3,
      roles: ['super_admin', 'admin', 'operator', 'support']
    },
    redirect: '/orders',
    children: [
      {
        name: 'orders',
        path: '/orders',
        component: 'layout.base$view.orders',
        meta: {
          title: 'Orders',
          i18nKey: 'route.orders',
          icon: 'mdi:cart',
          order: 1,
          roles: ['super_admin', 'admin', 'operator', 'support']
        }
      },
      {
        name: 'orders-detail',
        path: '/orders/:id',
        component: 'layout.base$view.orders-detail',
        meta: {
          title: 'Order Detail',
          i18nKey: 'route.orders-detail',
          hideInMenu: true,
          activeMenu: 'orders',
          roles: ['super_admin', 'admin', 'operator', 'support']
        }
      },
      {
        name: 'shipping-providers',
        path: '/shipping-providers',
        component: 'layout.base$view.shipping-providers',
        meta: {
          title: 'Shipping Providers',
          i18nKey: 'route.shipping-providers',
          icon: 'mdi:truck-delivery-outline',
          order: 3,
          roles: ['super_admin', 'admin', 'operator']
        }
      },
      {
        name: 'shipments',
        path: '/shipments',
        component: 'layout.base$view.shipments',
        meta: {
          title: 'Shipments',
          i18nKey: 'route.shipments',
          icon: 'mdi:package-variant-closed',
          order: 2,
          roles: ['super_admin', 'admin', 'operator']
        }
      },
      {
        name: 'returns',
        path: '/returns',
        component: 'layout.base$view.returns',
        meta: {
          title: 'Returns',
          i18nKey: 'route.returns',
          icon: 'mdi:package-variant-remove',
          order: 3,
          roles: ['super_admin', 'admin', 'operator', 'support']
        }
      }
    ]
  },

  // ============ 4. Customers ============
  {
    name: 'customers',
    path: '/customers',
    component: 'layout.base$view.users',
    meta: {
      title: 'Customers',
      i18nKey: 'route.customers',
      icon: 'mdi:account-group',
      order: 4,
      roles: ['super_admin', 'admin']
    }
  },

  // ============ 5. AI Probe ============
  {
    name: 'ai-probe',
    path: '/ai-probe',
    component: 'layout.base$view.ai-probe',
    meta: {
      title: 'AI Probe',
      i18nKey: 'route.ai-probe',
      icon: 'mdi:robot',
      order: 5,
      roles: ['super_admin', 'admin', 'support']
    }
  },

  // ============ 6. Resources ============
  {
    name: 'resources',
    path: '/resources',
    component: 'layout.base$view.resources',
    meta: {
      title: 'Resources',
      i18nKey: 'route.resources',
      icon: 'mdi:folder-multiple-image',
      order: 6,
      roles: ['super_admin', 'admin', 'operator']
    }
  },

  // ============ 7. Site ============
  {
    name: 'site',
    path: '/site',
    meta: {
      title: 'Site',
      i18nKey: 'route.site',
      icon: 'mdi:web',
      order: 7,
      roles: ['super_admin', 'admin', 'operator']
    },
    redirect: '/site/config',
    children: [
      {
        name: 'site-config',
        path: '/site/config',
        component: 'layout.base$view.site-config',
        meta: {
          title: 'Site Config',
          i18nKey: 'route.site-config',
          icon: 'mdi:cog-outline',
          order: 1,
          roles: ['super_admin', 'admin', 'operator']
        }
      },
      {
        name: 'payment-config',
        path: '/payment-config',
        component: 'layout.base$view.payment-config',
        meta: {
          title: 'Payment Channels',
          i18nKey: 'route.payment-config',
          icon: 'mdi:credit-card-settings-outline',
          order: 2,
          roles: ['super_admin', 'admin']
        }
      },
      {
        name: 'tax-config',
        path: '/tax-config',
        component: 'layout.base$view.tax-config',
        meta: {
          title: 'Tax Config',
          i18nKey: 'route.tax-config',
          icon: 'mdi:percent-outline',
          order: 3,
          roles: ['super_admin', 'admin']
        }
      }
    ]
  },

  // ============ 9. System ============
  {
    name: 'system',
    path: '/system',
    meta: {
      title: 'System',
      i18nKey: 'route.system',
      icon: 'mdi:cog',
      order: 9,
      roles: ['super_admin', 'admin']
    },
    redirect: '/admin-users',
    children: [
      {
        name: 'admin-users',
        path: '/admin-users',
        component: 'layout.base$view.admin-users',
        meta: {
          title: 'Admin Users',
          i18nKey: 'route.admin-users',
          icon: 'mdi:account-cog',
          order: 1,
          roles: ['super_admin', 'admin']
        }
      },
      {
        name: 'roles',
        path: '/roles',
        component: 'layout.base$view.roles',
        meta: {
          title: 'Roles',
          i18nKey: 'route.roles',
          icon: 'mdi:shield-key',
          order: 2,
          roles: ['super_admin', 'admin']
        }
      },
      {
        name: 'settings',
        path: '/settings',
        component: 'layout.base$view.settings',
        meta: {
          title: 'Settings',
          i18nKey: 'route.settings',
          icon: 'mdi:cog',
          order: 3,
          roles: ['super_admin', 'admin']
        }
      },
      {
        name: 'ai-config',
        path: '/ai-config',
        component: 'layout.base$view.ai-config',
        meta: {
          title: 'Model Management',
          i18nKey: 'route.ai-config',
          icon: 'mdi:brain',
          order: 4,
          roles: ['super_admin', 'admin']
        }
      }
    ]
  },

  // ============ 8. CMS Content ============
  {
    name: 'content',
    path: '/content',
    meta: {
      title: 'Content',
      i18nKey: 'route.content',
      icon: 'mdi:file-document-outline',
      order: 8,
      roles: ['super_admin', 'admin']
    },
    redirect: '/content/list',
    children: [
      {
        name: 'content-list',
        path: '/content/list',
        component: 'layout.base$view.content',
        meta: {
          title: 'Content List',
          i18nKey: 'route.content-list',
          icon: 'mdi:file-document-outline',
          order: 1,
          roles: ['super_admin', 'admin']
        }
      },
      {
        name: 'content-edit',
        path: '/content/edit',
        component: 'layout.base$view.content-edit',
        meta: {
          title: 'Edit Content',
          i18nKey: 'route.content-edit',
          hideInMenu: true,
          activeMenu: 'content-list',
          roles: ['super_admin', 'admin']
        }
      }
    ]
  }
];

export function createStaticRoutes() {
  const constantRoutes: ElegantRoute[] = [];
  const authRoutes: ElegantRoute[] = [];

  // Filter out generated routes that are already defined in customRoutes
  // to prevent flat auto-generated routes from overriding the nested menu structure
  // Auto-generated routes to ignore (custom routes already define them differently)
  const ignoreGeneratedRouteNames = new Set(['users', 'site-config']);
  const customRouteNames = new Set(
    customRoutes.flatMap((r: any) => {
      const names = [r.name];
      if (r.children) {
        r.children.forEach((c: any) => names.push(c.name));
      }
      return names;
    })
  );
  const filteredGeneratedRoutes = generatedRoutes.filter(
    (r: any) => !customRouteNames.has(r.name) && !ignoreGeneratedRouteNames.has(r.name)
  );

  [...customRoutes, ...filteredGeneratedRoutes].forEach((item: any) => {
    if (item.meta?.constant) {
      constantRoutes.push(item);
    } else {
      authRoutes.push(item);
    }
  });

  return {
    constantRoutes,
    authRoutes
  };
}

export function getAuthVueRoutes(routes: ElegantConstRoute[]) {
  return transformElegantRoutesToVueRoutes(routes, layouts, views);
}
