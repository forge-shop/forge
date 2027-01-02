"""Admin API v1 路由聚合器。

所有管理后台接口统一挂载在 /api/admin/v1 下，
与面向消费者的 /api/v1 隔离。

各子模块导入采用 try/except 容错，任一模块缺失不影响其余路由注册。
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter

logger = logging.getLogger(__name__)

admin_router = APIRouter(prefix="/api/admin/v1")


# --- Helper to safely include a submodule ---
def _safe_include(module_name: str, prefix: str = "", tags: list[str] | None = None) -> None:
    try:
        mod = __import__(f"forge.api.admin.v1.{module_name}", fromlist=[module_name])
        router = getattr(mod, "router", None)
        if router is None:
            logger.warning(f"Module '{module_name}' has no 'router' attribute, skipping")
            return
        kwargs: dict[str, Any] = {}
        if prefix:
            kwargs["prefix"] = prefix
        if tags:
            kwargs["tags"] = tags
        admin_router.include_router(router, **kwargs)
    except ImportError as e:
        logger.warning(f"Module '{module_name}' not available, skipping: {e}")


# --- Auth (independent from C-end) ---
_safe_include("auth", prefix="/auth", tags=["Admin - Auth"])
_safe_include("ai_ops", prefix="/ai-ops", tags=["Admin - AI Ops"])

# --- Dynamic Routes (role-based menu filtering) ---
_safe_include("routes", prefix="/route", tags=["Admin - Routes"])

# Dashboard
_safe_include("dashboard", prefix="/dashboard", tags=["Admin - Dashboard"])

# Products
_safe_include("products", prefix="/products", tags=["Admin - Products"])

# Product Catalog（分类树 / 品牌 / 商品类型规格模板）
_safe_include("catalog", prefix="/catalog", tags=["Admin - Product Catalog"])

# Orders
_safe_include("orders", prefix="/orders", tags=["Admin - Orders"])

# Returns / Refunds（售后 RMA）
_safe_include("returns", prefix="/returns", tags=["Admin - Returns"])

# Suppliers
_safe_include("suppliers", prefix="/suppliers", tags=["Admin - Suppliers"])

# Supplier Sources (P2-5 多供应商 MCP 货源管理)
_safe_include("supplier_sources", prefix="/supplier-sources", tags=["Admin - Supplier Sources"])

# Pricing
_safe_include("pricing", prefix="/pricing", tags=["Admin - Pricing"])

# Shipments
_safe_include("shipments", prefix="/shipments", tags=["Admin - Shipments"])
_safe_include("shipping_providers", prefix="/shipping-providers", tags=["Admin - Shipping Providers"])

# Chat Requests
_safe_include("chat_requests", prefix="/chat-requests", tags=["Admin - Probe"])

# AI Probe
_safe_include("ai_probe", prefix="/ai", tags=["Admin - Probe"])

# Model Management（多供应商模型配置与可用性测试）
_safe_include("ai_config", prefix="/ai-config", tags=["Admin - Model Management"])

# Payment Config（支付渠道启停 + 凭证，运行期生效）
_safe_include("payment_config", prefix="/payment-config", tags=["Admin - Payment Config"])

# Tax Config（税率表 + 价内含税 + 计税预览，运行期生效）
_safe_include("tax_config", prefix="/tax-config", tags=["Admin - Tax Config"])

# Currency Rates（多币种汇率台账 + 默认结算币种，运行期生效 · TM-04）
_safe_include("currency_rates", prefix="/currency-rates", tags=["Admin - Currency Rates"])

# Users
_safe_include("users", prefix="/users", tags=["Admin - Users"])

# Settings
_safe_include("settings", prefix="/settings", tags=["Admin - Settings"])

# Admin Users & Roles
_safe_include("admin_users", prefix="/admin-users", tags=["Admin - Admin Users"])
_safe_include("admin_roles", prefix="/roles", tags=["Admin - Roles"])

# Site Profiles
_safe_include("site_profile", prefix="/site-profiles", tags=["Admin - Site Profiles"])

# CMS Content（轻量 CMS 内容管理）
_safe_include("content", prefix="/content", tags=["Admin - CMS Content"])

# Convenience site endpoint (site_router on site_profile module)
try:
    import forge.api.admin.v1.site_profile as _sp

    if hasattr(_sp, "site_router"):
        admin_router.include_router(_sp.site_router, tags=["Admin - Site Profiles"])
except ImportError:
    pass

# Site decoration & config
_safe_include("site_config", prefix="/site", tags=["Admin - Site Config"])

# Resources (全站统一上传入口)
_safe_include("resources", prefix="/resources", tags=["Admin - Resources"])

# 对外 MCP Server API Key 管理（P3）
_safe_include("mcp_keys", prefix="/mcp", tags=["Admin - MCP"])
