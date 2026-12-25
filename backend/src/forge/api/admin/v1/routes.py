"""Admin 动态路由接口。

根据当前登录 admin 用户的角色，返回对应的菜单路由配置和首页路由名称。
"""

from typing import cast

from fastapi import APIRouter, Depends

from forge.main.dependencies import get_current_admin

router = APIRouter()

# ---------------------------------------------------------------------------
# 前端路由配置（与 admin/src/router/routes/index.ts 同步维护）
# 每个路由节点包含:
#   id         - 唯一标识
#   name       - 路由名称，必须与前端 LastLevelRouteKey 一致
#   path       - URL 路径
#   component  - 组件映射字符串（layout.base$view.xxx 或 layout.blank$view.xxx）
#   redirect   - 父路由的重定向目标
#   meta       - 元信息：title, i18nKey, icon, order, roles, hideInMenu 等
#   children   - 子路由列表
# ---------------------------------------------------------------------------

AUTH_ROUTE_TREE = [
    {
        "id": "dashboard",
        "name": "dashboard",
        "path": "/dashboard",
        "component": "layout.base$view.dashboard",
        "meta": {
            "title": "Dashboard",
            "i18nKey": "route.dashboard",
            "icon": "mdi:monitor-dashboard",
            "order": 1,
            "roles": ["super_admin", "admin", "operator", "support"],
        },
    },
    {
        "id": "resources",
        "name": "resources",
        "path": "/resources",
        "component": "layout.base$view.resources",
        "meta": {
            "title": "Resources",
            "i18nKey": "route.resources",
            "icon": "mdi:folder-multiple-image",
            "order": 2,
            "roles": ["super_admin", "admin", "operator"],
        },
    },
    {
        "id": "merchandise",
        "name": "merchandise",
        "path": "/merchandise",
        "redirect": "/products",
        "meta": {
            "title": "Merchandise",
            "i18nKey": "route.merchandise",
            "icon": "mdi:store",
            "order": 3,
            "roles": ["super_admin", "admin", "operator"],
        },
        "children": [
            {
                "id": "products",
                "name": "products",
                "path": "/products",
                "component": "layout.base$view.products",
                "meta": {
                    "title": "Products",
                    "i18nKey": "route.products",
                    "icon": "mdi:package-variant",
                    "order": 1,
                    "roles": ["super_admin", "admin", "operator"],
                },
            },
            {
                "id": "products-new",
                "name": "products-new",
                "path": "/products/new",
                "component": "layout.base$view.products-new",
                "meta": {
                    "title": "New Product",
                    "i18nKey": "route.products-new",
                    "hideInMenu": True,
                    "activeMenu": "products",
                    "roles": ["super_admin", "admin", "operator"],
                },
            },
            {
                "id": "products-detail",
                "name": "products-detail",
                "path": "/products/:id",
                "component": "layout.base$view.products-detail",
                "meta": {
                    "title": "Edit Product",
                    "i18nKey": "route.products-detail",
                    "hideInMenu": True,
                    "activeMenu": "products",
                    "roles": ["super_admin", "admin", "operator"],
                },
            },
            {
                "id": "suppliers",
                "name": "suppliers",
                "path": "/suppliers",
                "component": "layout.base$view.suppliers",
                "meta": {
                    "title": "Suppliers",
                    "i18nKey": "route.suppliers",
                    "icon": "mdi:truck-delivery",
                    "order": 2,
                    "roles": ["super_admin", "admin"],
                },
            },
            {
                "id": "pricing",
                "name": "pricing",
                "path": "/pricing",
                "component": "layout.base$view.pricing",
                "meta": {
                    "title": "Pricing",
                    "i18nKey": "route.pricing",
                    "icon": "mdi:cash-multiple",
                    "order": 3,
                    "roles": ["super_admin", "admin"],
                },
            },
        ],
    },
    {
        "id": "sales",
        "name": "sales",
        "path": "/sales",
        "redirect": "/orders",
        "meta": {
            "title": "Sales",
            "i18nKey": "route.sales",
            "icon": "mdi:shopping",
            "order": 4,
            "roles": ["super_admin", "admin", "operator", "support"],
        },
        "children": [
            {
                "id": "orders",
                "name": "orders",
                "path": "/orders",
                "component": "layout.base$view.orders",
                "meta": {
                    "title": "Orders",
                    "i18nKey": "route.orders",
                    "icon": "mdi:cart",
                    "order": 1,
                    "roles": ["super_admin", "admin", "operator", "support"],
                },
            },
            {
                "id": "orders-detail",
                "name": "orders-detail",
                "path": "/orders/:id",
                "component": "layout.base$view.orders-detail",
                "meta": {
                    "title": "Order Detail",
                    "i18nKey": "route.orders-detail",
                    "hideInMenu": True,
                    "activeMenu": "orders",
                    "roles": ["super_admin", "admin", "operator", "support"],
                },
            },
            {
                "id": "shipments",
                "name": "shipments",
                "path": "/shipments",
                "component": "layout.base$view.shipments",
                "meta": {
                    "title": "Shipments",
                    "i18nKey": "route.shipments",
                    "icon": "mdi:package-variant-closed",
                    "order": 2,
                    "roles": ["super_admin", "admin", "operator"],
                },
            },
        ],
    },
    {
        "id": "customers",
        "name": "customers",
        "path": "/customers",
        "component": "layout.base$view.users",
        "meta": {
            "title": "Customers",
            "i18nKey": "route.customers",
            "icon": "mdi:account-group",
            "order": 5,
            "roles": ["super_admin", "admin", "operator"],
        },
    },
    {
        "id": "ai-probe",
        "name": "ai-probe",
        "path": "/ai-probe",
        "component": "layout.base$view.ai-probe",
        "meta": {
            "title": "AI Probe",
            "i18nKey": "route.ai-probe",
            "icon": "mdi:robot",
            "order": 6,
            "roles": ["super_admin", "admin", "support"],
        },
    },
    {
        "id": "site",
        "name": "site",
        "path": "/site",
        "redirect": "/site/decoration",
        "meta": {
            "title": "站点",
            "i18nKey": "route.site",
            "icon": "mdi:web",
            "order": 7,
            "roles": ["super_admin", "admin", "operator"],
        },
        "children": [
            {
                "id": "site-decoration",
                "name": "site-decoration",
                "path": "/site/decoration",
                "component": "layout.base$view.diy",
                "meta": {
                    "title": "页面装修",
                    "i18nKey": "route.site-decoration",
                    "roles": ["super_admin", "admin", "operator"],
                },
            },
            {
                "id": "site-decoration-editor",
                "name": "site-decoration-editor",
                "path": "/site/decoration/editor/:id",
                "component": "layout.base$view.diy-editor",
                "meta": {
                    "title": "页面编辑器",
                    "i18nKey": "route.site-decoration-editor",
                    "hideInMenu": True,
                    "activeMenu": "site-decoration",
                    "roles": ["super_admin", "admin", "operator"],
                },
            },
            {
                "id": "payment-config",
                "name": "payment-config",
                "path": "/payment-config",
                "component": "layout.base$view.payment-config",
                "meta": {
                    "title": "Payment Channels",
                    "i18nKey": "route.payment-config",
                    "icon": "mdi:credit-card-settings-outline",
                    "order": 2,
                    "roles": ["super_admin", "admin"],
                },
            },
            {
                "id": "tax-config",
                "name": "tax-config",
                "path": "/tax-config",
                "component": "layout.base$view.tax-config",
                "meta": {
                    "title": "Tax Config",
                    "i18nKey": "route.tax-config",
                    "icon": "mdi:percent-outline",
                    "order": 3,
                    "roles": ["super_admin", "admin"],
                },
            },
        ],
    },
    {
        "id": "system",
        "name": "system",
        "path": "/system",
        "redirect": "/admin-users",
        "meta": {
            "title": "System",
            "i18nKey": "route.system",
            "icon": "mdi:cog",
            "order": 9,
            "roles": ["super_admin", "admin"],
        },
        "children": [
            {
                "id": "admin-users",
                "name": "admin-users",
                "path": "/admin-users",
                "component": "layout.base$view.admin-users",
                "meta": {
                    "title": "Admin Users",
                    "i18nKey": "route.admin-users",
                    "icon": "mdi:account-cog",
                    "order": 1,
                    "roles": ["super_admin", "admin"],
                },
            },
            {
                "id": "roles",
                "name": "roles",
                "path": "/roles",
                "component": "layout.base$view.roles",
                "meta": {
                    "title": "Roles",
                    "i18nKey": "route.roles",
                    "icon": "mdi:shield-key",
                    "order": 2,
                    "roles": ["super_admin", "admin"],
                },
            },
            {
                "id": "settings",
                "name": "settings",
                "path": "/settings",
                "component": "layout.base$view.settings",
                "meta": {
                    "title": "Settings",
                    "i18nKey": "route.settings",
                    "icon": "mdi:cog",
                    "order": 3,
                    "roles": ["super_admin", "admin"],
                },
            },
            {
                "id": "ai-config",
                "name": "ai-config",
                "path": "/ai-config",
                "component": "layout.base$view.ai-config",
                "meta": {
                    "title": "Model Management",
                    "i18nKey": "route.ai-config",
                    "icon": "mdi:brain",
                    "order": 4,
                    "roles": ["super_admin", "admin"],
                },
            },
        ],
    },
    {
        "id": "content",
        "name": "content",
        "path": "/content",
        "redirect": "/content/list",
        "meta": {
            "title": "Content",
            "i18nKey": "route.content",
            "icon": "mdi:file-document-edit",
            "order": 8,
            "roles": ["super_admin", "admin"],
        },
        "children": [
            {
                "id": "content-list",
                "name": "content-list",
                "path": "/content/list",
                "component": "layout.base$view.content",
                "meta": {
                    "title": "Content",
                    "i18nKey": "route.content",
                    "icon": "mdi:file-document-edit",
                    "order": 1,
                    "roles": ["super_admin", "admin"],
                },
            },
            {
                "id": "content-edit",
                "name": "content-edit",
                "path": "/content/edit",
                "component": "layout.base$view.content-edit",
                "meta": {
                    "title": "Edit Content",
                    "i18nKey": "route.content-edit",
                    "hideInMenu": True,
                    "activeMenu": "content-list",
                    "roles": ["super_admin", "admin"],
                },
            },
        ],
    },
]


def _filter_routes_by_roles(routes: list[dict[str, object]], user_roles: list[str]) -> list[dict[str, object]]:
    """按用户角色过滤路由树，递归移除无权限的节点。"""
    filtered = []
    for node in routes:
        node_roles = node.get("meta", {}).get("roles", [])  # type: ignore[attr-defined]
        if node_roles and not any(r in node_roles for r in user_roles):
            continue  # 该节点用户角色无权限，跳过

        # 必须深拷贝到 meta 层级：dict(node) 是浅拷贝，直接 del meta["roles"] 会改写模块级
        # AUTH_ROUTE_TREE，导致首个角色的请求把角色约束抹掉，后续角色拿到全量菜单。
        node_copy = dict(node)
        if "meta" in node_copy:
            meta_copy = dict(cast(dict[str, object], node_copy["meta"]))
            # 移除 meta.roles（仅后端使用，前端不需要）
            meta_copy.pop("roles", None)
            node_copy["meta"] = meta_copy
        if "children" in node_copy:
            node_copy["children"] = _filter_routes_by_roles(node_copy["children"], user_roles)  # type: ignore[arg-type]
            # 过滤后无子节点且自身无 component → 空的父菜单，移除
            if not node_copy["children"] and "component" not in node_copy:
                continue

        filtered.append(node_copy)
    return filtered


@router.get("/getUserRoutes", include_in_schema=False)
async def get_user_routes(admin: dict[str, object] = Depends(get_current_admin)) -> dict[str, object]:
    """返回当前 admin 用户有权访问的动态路由和首页路由名。

    - routes: 按用户 roles 过滤后的路由树
    - home: 固定返回 "dashboard"
    """
    # 多角色账号必须按角色并集下发菜单：权限判定（require_permission）用的是 roles 全量，
    # 只取 roles[0] 会让账号"接口放行但菜单无入口"，与后端权限矩阵不一致。
    roles_claim = admin.get("roles") or ([admin.get("role")] if admin.get("role") else [])
    user_roles = [str(role) for role in cast(list[object], roles_claim) if role]
    filtered = _filter_routes_by_roles(AUTH_ROUTE_TREE, user_roles)  # type: ignore[arg-type]
    return {
        "routes": filtered,
        "home": "dashboard",
    }
