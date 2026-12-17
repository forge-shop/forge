"""Shared default site profile config & helpers.

Both Admin (/api/admin/v1/site/config) and Public (/api/v1/site-profile)
endpoints MUST use the same defaults so C-end and Admin Editor see exactly
the same structure from the same DB row.

Key principle (backward-compatible with existing stored profile.config):
  * DEFAULT_CONFIG keys are ALWAYS camelCase (matches existing stored data).
  * Legacy aliases (snake_case / nav / diy_page_slug) are normalised ON WRITE
    via :func:`merge_for_save` so we never double-store conflicting keys.
  * :func:`merge_for_response` fills in any missing keys for clients.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any


def deep_merge(base: dict[str, object], override: dict[str, object]) -> dict[str, object]:
    """Recursively merge ``override`` into ``base`` (mutation-free)."""
    result = deepcopy(base)
    for key, value in (override or {}).items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = deep_merge(result[key], value)  # type: ignore[arg-type]
        else:
            result[key] = deepcopy(value)
    return result


# ---------------------------------------------------------------------------
# Canonical defaults (camelCase throughout, matching frontends + stored data)
# ---------------------------------------------------------------------------
DEFAULT_CONFIG: dict[str, Any] = {
    "brand": {
        "name": "Forge",
        "tagline": "",
        "nameColor": "auto",
        "logo": {"type": "text", "data": ""},
    },
    "theme": {
        "preset": "forge",
        "primaryColor": "#1C1917",
        "primaryLight": "#292524",
        "primaryDark": "#0C0A09",
        "secondaryColor": "#A16207",
        "accentColor": "#A16207",
        "fontHeading": "Cormorant",
        "fontBody": "Montserrat",
        # 富文本正文排版（CMS 内容页 / 商品详情 / DIY 富文本共用 .prose-forge 变量）
        # 留空 = 走主站默认（17px / 1.75 / 68ch），填值则覆盖：允许带单位，如 "18px" / "1.8" / "72ch"
        "contentStyle": {
            "fontSize": "",
            "lineHeight": "",
            "measure": "",
        },
    },
    "navigation": [
        {"key": "home", "to": "/", "labelKey": "nav.home", "label": "首页", "visible": True, "order": 0},
        {
            "key": "products",
            "to": "/products",
            "labelKey": "nav.products",
            "label": "商品",
            "visible": True,
            "order": 1,
        },
        {"key": "pets", "to": "/pets", "labelKey": "nav.pets", "label": "我的宠物", "visible": True, "order": 2},
        {"key": "orders", "to": "/orders", "labelKey": "nav.orders", "label": "订单", "visible": True, "order": 3},
        {"key": "chat", "to": "/chat", "labelKey": "nav.chat", "label": "AI客服", "visible": True, "order": 4},
    ],
    "categories": [
        {
            "slug": "cat-food",
            "nameKey": "cat.food",
            "name": "宠物食品",
            "icon": "🍖",
            "image": "",
            "visible": True,
            "order": 0,
        },
        {
            "slug": "toys",
            "nameKey": "cat.toys",
            "name": "玩具",
            "icon": "🎾",
            "image": "",
            "visible": True,
            "order": 1,
        },
        {
            "slug": "health-wellness",
            "nameKey": "cat.healthWellness",
            "name": "健康护理",
            "icon": "💊",
            "image": "",
            "visible": True,
            "order": 2,
        },
        {
            "slug": "accessories",
            "nameKey": "cat.accessories",
            "name": "配件",
            "icon": "🎀",
            "image": "",
            "visible": True,
            "order": 3,
        },
    ],
    "footer": {
        "copyright": "© 2026 Forge. 版权所有。",
        "newsletter": True,
        "social": [
            {"platform": "facebook", "enabled": False, "url": ""},
            {"platform": "x", "enabled": False, "url": ""},
            {"platform": "instagram", "enabled": False, "url": ""},
            {"platform": "youtube", "enabled": False, "url": ""},
            {"platform": "tiktok", "enabled": False, "url": ""},
            {"platform": "linkedin", "enabled": False, "url": ""},
            {"platform": "pinterest", "enabled": False, "url": ""},
        ],
        "columns": ["shop", "support", "about", "legal"],
        "linkGroups": [
            {
                "key": "shop",
                "titleKey": "footer.shop",
                "title": "购物",
                "visible": True,
                "order": 0,
                "links": [
                    {
                        "labelKey": "footer.petFood",
                        "label": "宠物食品",
                        "to": "/products?category=cat-food",
                        "visible": True,
                    },
                    {"labelKey": "footer.toys", "label": "玩具", "to": "/products?category=toys", "visible": True},
                    {
                        "labelKey": "footer.healthWellness",
                        "label": "健康护理",
                        "to": "/products?category=health-wellness",
                        "visible": True,
                    },
                    {
                        "labelKey": "footer.accessories",
                        "label": "配件",
                        "to": "/products?category=accessories",
                        "visible": True,
                    },
                ],
            },
            {
                "key": "support",
                "titleKey": "footer.support",
                "title": "帮助",
                "visible": True,
                "order": 1,
                "links": [
                    {"labelKey": "footer.faqs", "label": "常见问题", "to": "/faqs", "visible": True},
                    {"labelKey": "footer.shippingInfo", "label": "配送说明", "to": "/shipping", "visible": True},
                    {"labelKey": "footer.returns", "label": "退换政策", "to": "/returns", "visible": True},
                    {"labelKey": "footer.contactUs", "label": "联系我们", "to": "/contact", "visible": True},
                ],
            },
            {
                "key": "about",
                "titleKey": "footer.about",
                "title": "关于",
                "visible": True,
                "order": 2,
                "links": [
                    {"labelKey": "footer.ourStory", "label": "我们的故事", "to": "/story", "visible": True},
                    {
                        "labelKey": "footer.sustainability",
                        "label": "可持续发展",
                        "to": "/sustainability",
                        "visible": True,
                    },
                    {"labelKey": "footer.blog", "label": "博客", "to": "/blog", "visible": True},
                    {"labelKey": "footer.careers", "label": "加入我们", "to": "/careers", "visible": True},
                ],
            },
            {
                "key": "legal",
                "titleKey": "footer.legal",
                "title": "法律",
                "visible": True,
                "order": 3,
                "links": [
                    {"labelKey": "footer.privacyPolicy", "label": "隐私政策", "to": "/privacy", "visible": True},
                    {"labelKey": "footer.termsOfService", "label": "服务条款", "to": "/terms", "visible": True},
                    {"labelKey": "footer.cookies", "label": "Cookie政策", "to": "/cookies", "visible": True},
                ],
            },
        ],
    },
    "seo": {
        "titleTemplate": "%s | Forge",
        "homeTitle": "Forge - 专业宠物用品商店",
        "description": "",
        "metaKeywords": "",
        "metaDescription": "",
    },
    "i18n": {
        # 多语言总闸：false 时站点只保留 defaultLocale 一种生效语言（其余语言的内容/路由一律不可达）
        "enabled": True,
        "defaultLocale": "en",
        "locales": ["en", "zh", "ar", "de", "fr"],
        "translations": {
            "en": {},
            "zh": {},
            "ar": {},
            "de": {},
            "fr": {},
        },
    },
    "featureFlags": {
        "show_pets_page": True,
        "show_ai_chat": True,
        "show_categories_section": True,
        "show_featured_products": True,
        "show_tailored_pets": True,
        "show_ai_teaser": True,
        "show_newsletter": True,
        "enable_reviews": True,
        "enable_wishlist": False,
        "enable_live_chat": True,
        # 注：发货门禁（订单须先审核通过才能发货）已内置为后端硬校验，不再提供站点开关
        "liveChat": True,
        "reviews": True,
        "wishlist": False,
        "cookie_prefix": "forge",
    },
    "products": {
        "default_sort": "default",
    },
    "watermark": {
        "enabled": True,
        "logoUrl": "",
        "logoResourceId": "",
        "position": "bottom-right",
        "opacity": 0.35,
        "maxAreaRatio": 0.05,
    },
    # 店铺级信任标识（迁移自 admin app_settings trust_badges）
    "trustBadges": {
        "freeShipping": {"enabled": True, "threshold": 50},
        "returns": {"enabled": True, "days": 30},
        "secureCheckout": {"enabled": True},
    },
    # 购物信息（组3 经营规则）：预计送达/进口费/付款方式，C 端详情页消费
    "shoppingInfo": {
        "delivery": {"enabled": True, "handlingDays": 2, "transitMinDays": 5, "transitMaxDays": 10},
        "importFee": {"enabled": False, "amount": None, "label": ""},
        # methods 已退役：前台付款方式标签由支付通道（/orders/payment-channels）联动决定
        "paymentMethods": {"enabled": True},
    },
    # 法务信息（组1 店铺基础）：对外法务事实的唯一数据源。
    # CMS 法务页正文使用 {{COMPANY_LEGAL_NAME}} 等占位符，渲染时由此块注入
    # （见 forge.application.services.legal_placeholder_service）。
    # 默认全空 = 尚未配置；空值占位符会让对应内容页视为未就绪（不对外展示）。
    "legal": {
        "companyLegalName": "",
        "registeredAddress": "",
        "privacyEmail": "",
        "jurisdiction": "",
        "lastUpdated": "",
        "vatId": "",
        "rcsNumber": "",
        # 按语言覆盖（可选）：{locale: {字段: 值}}，留空字段回退上面的全局值。
        # 用于占位符处于语法内嵌位置、直填全局值会语病的字段（典型 {{JURISDICTION}}：
        # de 需 “der Volksrepublik China”、fr 需 “la République populaire de Chine”）。
        "byLocale": {},
    },
    # 商品审核开关（迁移自 admin app_settings product_audit_enabled，默认关闭）
    "productAudit": {
        "enabled": False,
    },
    # 订单设置（迁移自 admin app_settings order_settings）
    "orderSettings": {
        "autoReview": False,
        "maxItemsPerOrder": 10,
        "orderPrefix": "PAI",
        "expiryHours": 24,
    },
    "currencies": ["USD"],
    "regions": [],
    "sections": [
        {"type": "hero", "visible": True, "order": 0, "config": {}},
        {"type": "categories", "visible": True, "order": 1, "config": {}},
        {"type": "featured_products", "visible": True, "order": 2, "config": {}},
        {"type": "ai_teaser", "visible": True, "order": 3, "config": {}},
    ],
    "homeHero": {
        "useCarousel": False,
        "hero": {
            "titleKey": "hero.title",
            "title": "Smart Shopping for Your Pet",
            "subtitleKey": "hero.subtitle",
            "subtitle": "AI-powered product recommendations tailored to your pet's breed, age, and health needs.",
            "cta1LabelKey": "hero.cta1Label",
            "cta1Label": "Shop Now",
            "cta1To": "/products",
            "cta2LabelKey": "hero.cta2Label",
            "cta2Label": "Add Your Pet",
            "cta2To": "/pets",
            "backgroundImage": "",
        },
        "carousel": {"images": [], "autoplay": True, "interval": 4000},
    },
    "diyPageSlug": "",
}


def _normalize_aliases(payload: dict[str, object]) -> dict[str, object]:
    """Rewrite known legacy aliases into canonical camelCase keys (in-place).

    Only touches keys that exist; always returns the *same* dict reference
    so callers can chain.
    """
    if not isinstance(payload, dict):
        return payload

    # feature_flags (snake) -> featureFlags (camel)
    if "feature_flags" in payload:
        if "featureFlags" not in payload:
            payload["featureFlags"] = payload.pop("feature_flags")
        else:
            # Merge snake into camel (camel wins conflicts) then drop snake
            payload["featureFlags"] = {**payload.pop("feature_flags"), **payload["featureFlags"]}  # type: ignore[dict-item]
    # features (old alias from early forms) -> featureFlags
    if "features" in payload:
        flags = payload.pop("features") or {}
        existing = payload.setdefault("featureFlags", {}) or {}
        payload["featureFlags"] = {**existing, **flags}  # type: ignore[dict-item]

    # nav (short) -> navigation (canonical)
    if "nav" in payload and "navigation" not in payload:
        payload["navigation"] = payload.pop("nav")

    # diy_page_slug (snake) -> diyPageSlug (camel)
    if "diy_page_slug" in payload and "diyPageSlug" not in payload:
        payload["diyPageSlug"] = payload.pop("diy_page_slug")

    # Ensure each nav entry has order/visible defaults (list index becomes order)
    nav = payload.get("navigation")
    if isinstance(nav, list):
        for i, item in enumerate(nav):
            if isinstance(item, dict):
                item.setdefault("order", i)
                item.setdefault("visible", True)
                item.setdefault("labelKey", f"nav.{item.get('key', '')}")
                item.setdefault("to", "/")

    # footer linkGroups: ensure order/visible defaults on group + inner links
    footer = payload.get("footer") or {}
    if isinstance(footer, dict):
        groups = footer.get("linkGroups")
        if isinstance(groups, list):
            for gi, g in enumerate(groups):
                if isinstance(g, dict):
                    g.setdefault("order", gi)
                    g.setdefault("visible", True)
                    g.setdefault("titleKey", f"footer.{g.get('key', '')}")
                    links = g.get("links")
                    if isinstance(links, list):
                        for li, link in enumerate(links):
                            if isinstance(link, dict):
                                link.setdefault("order", li)
                                link.setdefault("visible", True)
                                link.setdefault("labelKey", "footer.link")
                                link.setdefault("to", "/")
        footer.setdefault("copyright", DEFAULT_CONFIG["footer"]["copyright"])
        footer.setdefault("newsletter", True)
        footer.setdefault("columns", list(DEFAULT_CONFIG["footer"]["columns"]))

    # categories nameKey: canonicalise to cat.* (admin editor + C-side i18n
    # rely on cat.*; legacy rows may carry footer.* or a bare slug).
    # NOTE: footer.petFood maps to cat.food (NOT cat.petFood) - the canonical
    # translation key for the pet-food category is cat.food.
    cat_key_map = {"petFood": "food"}
    cats = payload.get("categories")
    if isinstance(cats, list):
        for ci, c in enumerate(cats):
            if isinstance(c, dict):
                c.setdefault("order", ci)
                c.setdefault("visible", True)
                nk = c.get("nameKey")
                if isinstance(nk, str):
                    nk = nk.strip().lstrip(".")
                    if nk.startswith("cat."):
                        c["nameKey"] = nk
                    elif nk.startswith("footer."):
                        suffix = nk[len("footer.") :]
                        c["nameKey"] = f"cat.{cat_key_map.get(suffix, suffix)}"
                    elif nk:
                        c["nameKey"] = f"cat.{nk}"

    # homeHero.hero legacy i18n keys: home.* -> hero.* (canonical)
    home_hero = payload.get("homeHero") or {}
    hero_cfg = home_hero.get("hero")  # type: ignore[attr-defined]
    if isinstance(hero_cfg, dict):
        hero_legacy_key_map = {
            "home.heroTitle": "hero.title",
            "home.heroDesc": "hero.subtitle",
            "home.shopNow": "hero.cta1Label",
            "home.addPet": "hero.cta2Label",
        }
        for f in ("titleKey", "subtitleKey", "cta1LabelKey", "cta2LabelKey"):
            v = hero_cfg.get(f)
            if isinstance(v, str) and v:
                v = v.strip()
                if v in hero_legacy_key_map:
                    hero_cfg[f] = hero_legacy_key_map[v]
                elif v.startswith("home.") and not v.startswith("hero."):
                    hero_cfg[f] = f"hero.{v[len('home.') :]}"

    return payload


def _fix_mojibake(value: str) -> str:
    """Iteratively undo UTF-8 bytes that were misread as Latin-1.

    Mojibake like "å® ç‰©" arises when UTF-8 bytes are decoded as
    Latin-1 (each byte becomes one char) and then re-encoded as UTF-8.
    We reverse it: encode to Latin-1 bytes then decode as UTF-8, repeated
    until a fixed point. Normal UTF-8 text (CJK / Arabic / accented Latin)
    cannot be encoded to Latin-1, so it is never touched.
    """
    import unicodedata

    candidate = value
    for _ in range(8):
        try:
            fixed = candidate.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            break
        if fixed == candidate:
            break
        # Reject when the "repaired" text contains control chars (C0/C1):
        # a strong signal the round-trip was accidental, not real mojibake.
        if any(unicodedata.category(ch) == "Cc" for ch in fixed):
            break
        candidate = fixed
    return candidate


def sanitize_config_mojibake(value: Any) -> Any:
    """Recursively repair UTF-8-as-Latin-1 mojibake inside config strings.

    Applied on every save so corrupted text never enters the DB again,
    regardless of which client wrote it.
    """
    if isinstance(value, str):
        return _fix_mojibake(value)
    if isinstance(value, dict):
        return {k: sanitize_config_mojibake(v) for k, v in value.items()}
    if isinstance(value, list):
        return [sanitize_config_mojibake(v) for v in value]
    return value


def merge_for_save(user_payload_config: dict[str, object]) -> dict[str, object]:
    """Given Admin PUT payload.config, produce final dict to persist in DB.

    1. Normalise legacy aliases (snake_case -> camelCase)
    2. Repair any UTF-8-as-Latin-1 mojibake so garbage never persists
    3. Deep-merge into canonical DEFAULT_CONFIG
    4. Return final camelCase dict to store as profile.config JSONB
    """
    normalized = _normalize_aliases(dict(user_payload_config or {}))
    normalized = sanitize_config_mojibake(normalized)
    return deep_merge(DEFAULT_CONFIG, normalized)


def _strip_legacy_keys(merged: dict[str, object]) -> dict[str, object]:
    """Remove keys that no longer have a canonical home (pure cleanup).

    ``orderSettings.defaultCurrency`` was removed in the 3-group refactor
    (it duplicated ``currencies[0]`` and had no backend consumer). Old rows
    may still carry it, so strip it from every response.
    """
    order = merged.get("orderSettings")
    if isinstance(order, dict):
        order.pop("defaultCurrency", None)
    return merged


def merge_for_response(stored_config: dict[str, object] | None) -> dict[str, object]:
    """Given raw DB JSON (profile.config), produce frontend-safe response.

    Guarantees every canonical key exists with a sensible default.
    """
    merged = deep_merge(DEFAULT_CONFIG, stored_config or {})
    return _strip_legacy_keys(_normalize_aliases(merged))


# ---------------------------------------------------------------------------
# Signed-URL hygiene for site config (P3)
# ---------------------------------------------------------------------------
# Upload responses carry exp/sig query so the editor can preview immediately,
# but storing them would bake an expiring signature into the DB. We therefore
# strip signatures on save and re-sign on read so stored values never expire.
_PROTECTED_PREFIXES = ("/minio/", "/uploads/")


def _strip_signature_url(value: str) -> str:
    from urllib.parse import urlsplit

    return urlsplit(value).path


def strip_signature_urls(value: Any) -> Any:
    """Recursively drop exp/sig query from protected media URLs (save side)."""
    if isinstance(value, str):
        return _strip_signature_url(value) if value.startswith(_PROTECTED_PREFIXES) else value
    if isinstance(value, dict):
        return {k: strip_signature_urls(v) for k, v in value.items()}
    if isinstance(value, list):
        return [strip_signature_urls(v) for v in value]
    return value


def sign_config_urls(value: Any) -> Any:
    """Recursively append fresh exp/sig to protected media URLs (read side)."""
    if isinstance(value, str):
        if value.startswith(_PROTECTED_PREFIXES):
            from forge.infrastructure.services.url_signer import sign_url

            return sign_url(value)
        return value
    if isinstance(value, dict):
        return {k: sign_config_urls(v) for k, v in value.items()}
    if isinstance(value, list):
        return [sign_config_urls(v) for v in value]
    return value
