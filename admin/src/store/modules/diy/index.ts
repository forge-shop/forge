import { reactive, ref } from 'vue';
import { defineStore } from 'pinia';
import { get as httpGet, put as httpPut } from '@/service/api/helper';

/** 站点配置分组（3 组：店铺基础 / 页面展示 / 经营规则） */
export const SITE_CONFIG_GROUPS = [
  { key: 'shop', label: '店铺基础' },
  { key: 'display', label: '页面展示' },
  { key: 'rules', label: '经营规则' }
] as const;

export type SiteConfigGroupKey = (typeof SITE_CONFIG_GROUPS)[number]['key'];

/** 站点配置项的 key 列表（3 组 17 项，每项必须带 icon） */
export const SITE_CONFIG_ITEMS = [
  { key: 'store', label: '店铺设置', icon: 'mdi:store', group: 'shop' },
  { key: 'legal', label: '法务信息', icon: 'mdi:gavel', group: 'shop' },
  { key: 'brand', label: '品牌', icon: 'mdi:tag-text', group: 'shop' },
  { key: 'currencies', label: '货币', icon: 'mdi:cash', group: 'shop' },
  { key: 'theme', label: '主题', icon: 'mdi:palette', group: 'display' },
  { key: 'navigation', label: '导航', icon: 'mdi:menu', group: 'display' },
  { key: 'categories', label: '分类', icon: 'mdi:shape', group: 'display' },
  { key: 'footer', label: '页脚链接', icon: 'mdi:page-layout-footer', group: 'display' },
  { key: 'homeHero', label: '首页区块', icon: 'mdi:view-carousel', group: 'display' },
  { key: 'seo', label: 'SEO', icon: 'mdi:magnify', group: 'display' },
  { key: 'i18n', label: '多语言翻译', icon: 'mdi:translate', group: 'display' },
  { key: 'watermark', label: '图片水印', icon: 'mdi:watermark', group: 'display' },
  { key: 'featureFlags', label: '功能开关', icon: 'mdi:toggle-switch', group: 'rules' },
  { key: 'products', label: '商品排序', icon: 'mdi:sort', group: 'rules' },
  { key: 'productRules', label: '商品规则', icon: 'mdi:clipboard-clock-outline', group: 'rules' },
  { key: 'orderSettings', label: '订单规则', icon: 'mdi:cart', group: 'rules' },
  { key: 'shoppingInfo', label: '购物信息', icon: 'mdi:shopping-outline', group: 'rules' }
] as const;

export type SiteConfigKey = (typeof SITE_CONFIG_ITEMS)[number]['key'];

const DEFAULT_SITE_CONFIG = {
  // 法务信息：对外法务事实唯一数据源，CMS 法务页用 {{COMPANY_LEGAL_NAME}} 等占位符注入
  legal: {
    companyLegalName: '',
    registeredAddress: '',
    privacyEmail: '',
    jurisdiction: '',
    lastUpdated: '',
    vatId: '',
    rcsNumber: '',
    // 按语言覆盖（可选）：{locale: {字段: 值}}，留空字段回退上面的全局值
    byLocale: {} as Record<string, Record<string, string>>
  },
  brand: { name: 'Forge', tagline: '', favicon: '', logo: { type: 'text', data: '' } },
  theme: {
    preset: 'forge' as string,
    primaryColor: '#18a058',
    primaryLight: '#36ad6a',
    primaryDark: '#0c7a43',
    secondaryColor: '#f0a020',
    accentColor: '#2080f0',
    fontHeading: 'Inter',
    fontBody: 'Inter',
    // 富文本正文排版（CMS / 商品详情 / DIY 共用），空字符串 = 走前端默认值
    contentStyle: {
      fontSize: '',
      lineHeight: '',
      measure: ''
    }
  },
  navigation: [
    { key: 'home', to: '/', labelKey: 'nav.home', label: '首页', visible: true, order: 0 },
    { key: 'products', to: '/products', labelKey: 'nav.products', label: '商品', visible: true, order: 1 },
    {
      key: 'pets',
      to: '/pets',
      labelKey: 'nav.pets',
      label: '我的宠物',
      visible: true,
      order: 2,
      featureFlag: 'show_pets_page'
    },
    { key: 'orders', to: '/orders', labelKey: 'nav.orders', label: '订单', visible: true, order: 3 },
    {
      key: 'chat',
      to: '/chat',
      labelKey: 'nav.chat',
      label: 'AI客服',
      visible: true,
      order: 4,
      featureFlag: 'show_ai_chat'
    }
  ] as {
    key: string;
    to: string;
    labelKey: string;
    label: string;
    visible: boolean;
    order: number;
    featureFlag?: string;
  }[],
  categories: [
    { slug: 'cat-food', nameKey: 'cat.food', name: '宠物食品', icon: '🍖', image: '', visible: true, order: 0 },
    { slug: 'toys', nameKey: 'cat.toys', name: '玩具', icon: '🎾', image: '', visible: true, order: 1 },
    {
      slug: 'health-wellness',
      nameKey: 'cat.healthWellness',
      name: '健康护理',
      icon: '💊',
      image: '',
      visible: true,
      order: 2
    },
    { slug: 'accessories', nameKey: 'cat.accessories', name: '配件', icon: '🎀', image: '', visible: true, order: 3 }
  ] as { slug: string; nameKey: string; name: string; icon: string; image: string; visible: boolean; order: number }[],
  footer: {
    copyright: '© 2026 Forge. 版权所有。',
    newsletter: true,
    social: [
      { platform: 'facebook', enabled: false, url: '' },
      { platform: 'x', enabled: false, url: '' },
      { platform: 'instagram', enabled: false, url: '' },
      { platform: 'youtube', enabled: false, url: '' },
      { platform: 'tiktok', enabled: false, url: '' },
      { platform: 'linkedin', enabled: false, url: '' }
    ] as { platform: string; enabled: boolean; url: string }[],
    linkGroups: [
      {
        key: 'shop',
        titleKey: 'footer.shop',
        title: '购物',
        visible: true,
        order: 0,
        links: [
          { labelKey: 'footer.petFood', label: '宠物食品', to: '/products?category=pet-food', visible: true },
          { labelKey: 'footer.toys', label: '玩具', to: '/products?category=toys', visible: true },
          {
            labelKey: 'footer.healthWellness',
            label: '健康护理',
            to: '/products?category=health-wellness',
            visible: true
          }
        ] as any[]
      },
      {
        key: 'support',
        titleKey: 'footer.support',
        title: '帮助',
        visible: true,
        order: 1,
        links: [
          { labelKey: 'footer.faqs', label: '常见问题', to: '/faqs', visible: true },
          { labelKey: 'footer.shippingInfo', label: '配送说明', to: '/shipping', visible: true }
        ] as any[]
      },
      {
        key: 'about',
        titleKey: 'footer.about',
        title: '关于',
        visible: true,
        order: 2,
        links: [
          { labelKey: 'footer.ourStory', label: '我们的故事', to: '/story', visible: true },
          { labelKey: 'footer.blog', label: '博客', to: '/blog', visible: true }
        ] as any[]
      },
      {
        key: 'legal',
        titleKey: 'footer.legal',
        title: '法律',
        visible: true,
        order: 3,
        links: [
          { labelKey: 'footer.privacyPolicy', label: '隐私政策', to: '/privacy', visible: true },
          { labelKey: 'footer.termsOfService', label: '服务条款', to: '/terms', visible: true }
        ] as any[]
      }
    ] as any[]
  },
  seo: { titleTemplate: '%s | Forge', homeTitle: 'Forge - 专业宠物用品商店', description: '', metaKeywords: '' },
  i18n: {
    // 多语言总闸：false 时站点只保留默认语言（单语模式），C 端隐藏语言切换器并 302 未生效语言前缀
    enabled: true,
    defaultLocale: 'en',
    locales: ['en', 'zh', 'ar', 'de', 'fr'] as string[],
    // 预置默认站点配置引用的所有动态 i18n key（nav./cat./footer.），
    // C 端切换语言时由 useSiteProfile.applyI18nTranslations 合并进 vue-i18n 运行时。
    // 新增语言只需在 locales 数组追加 code，并在 translations 补一份对应文案表（后台 i18n 面板可按语言 Tab 编辑）。
    translations: {
      en: {
        'nav.home': 'Home',
        'nav.products': 'Products',
        'nav.pets': 'My Pets',
        'nav.orders': 'Orders',
        'nav.chat': 'AI Chat',
        'cat.food': 'Pet Food',
        'cat.toys': 'Toys',
        'cat.healthWellness': 'Health & Wellness',
        'cat.accessories': 'Accessories',
        'footer.shop': 'Shop',
        'footer.support': 'Support',
        'footer.about': 'About',
        'footer.legal': 'Legal',
        'footer.petFood': 'Pet Food',
        'footer.toys': 'Toys',
        'footer.healthWellness': 'Health & Wellness',
        'footer.faqs': 'FAQ',
        'footer.shippingInfo': 'Shipping Info',
        'footer.ourStory': 'Our Story',
        'footer.blog': 'Blog',
        'footer.privacyPolicy': 'Privacy Policy',
        'footer.termsOfService': 'Terms of Service'
      },
      zh: {
        'nav.home': '首页',
        'nav.products': '商品',
        'nav.pets': '我的宠物',
        'nav.orders': '订单',
        'nav.chat': 'AI客服',
        'cat.food': '宠物食品',
        'cat.toys': '玩具',
        'cat.healthWellness': '健康护理',
        'cat.accessories': '配件',
        'footer.shop': '购物',
        'footer.support': '帮助',
        'footer.about': '关于',
        'footer.legal': '法律',
        'footer.petFood': '宠物食品',
        'footer.toys': '玩具',
        'footer.healthWellness': '健康护理',
        'footer.faqs': '常见问题',
        'footer.shippingInfo': '配送说明',
        'footer.ourStory': '我们的故事',
        'footer.blog': '博客',
        'footer.privacyPolicy': '隐私政策',
        'footer.termsOfService': '服务条款',
        'hero.title': '给宠物最好的陪伴',
        'hero.subtitle': 'AI 驱动的智能购物，为您的毛孩子挑选最好的。',
        'hero.cta1Label': '立即选购',
        'hero.cta2Label': '添加您的宠物'
      },
      de: {
        'nav.home': 'Startseite',
        'nav.products': 'Produkte',
        'nav.pets': 'Meine Haustiere',
        'nav.orders': 'Bestellungen',
        'nav.chat': 'KI-Chat',
        'cat.food': 'Tierfutter',
        'cat.toys': 'Spielzeug',
        'cat.healthWellness': 'Gesundheit & Wohlbefinden',
        'cat.accessories': 'Zubehör',
        'footer.shop': 'Shop',
        'footer.support': 'Hilfe',
        'footer.about': 'Über uns',
        'footer.legal': 'Rechtliches',
        'footer.petFood': 'Tierfutter',
        'footer.toys': 'Spielzeug',
        'footer.healthWellness': 'Gesundheit & Wohlbefinden',
        'footer.faqs': 'FAQ',
        'footer.shippingInfo': 'Versandinformationen',
        'footer.ourStory': 'Unsere Geschichte',
        'footer.blog': 'Blog',
        'footer.privacyPolicy': 'Datenschutzrichtlinie',
        'footer.termsOfService': 'Nutzungsbedingungen',
        'hero.title': 'Ihr Haustier verdient das Beste',
        'hero.subtitle': 'Intelligentes Einkaufen für Ihre pelzigen Freunde, unterstützt von KI.',
        'hero.cta1Label': 'Jetzt einkaufen',
        'hero.cta2Label': 'Haustier hinzufügen'
      },
      fr: {
        'nav.home': 'Accueil',
        'nav.products': 'Produits',
        'nav.pets': 'Mes animaux',
        'nav.orders': 'Commandes',
        'nav.chat': 'Chat IA',
        'cat.food': 'Aliments pour animaux',
        'cat.toys': 'Jouets',
        'cat.healthWellness': 'Santé et bien-être',
        'cat.accessories': 'Accessoires',
        'footer.shop': 'Boutique',
        'footer.support': 'Aide',
        'footer.about': 'À propos',
        'footer.legal': 'Légal',
        'footer.petFood': 'Aliments pour animaux',
        'footer.toys': 'Jouets',
        'footer.healthWellness': 'Santé et bien-être',
        'footer.faqs': 'FAQ',
        'footer.shippingInfo': 'Informations de livraison',
        'footer.ourStory': 'Notre histoire',
        'footer.blog': 'Blog',
        'footer.privacyPolicy': 'Politique de confidentialité',
        'footer.termsOfService': "Conditions d'utilisation",
        'hero.title': 'Votre animal mérite le meilleur',
        'hero.subtitle': "Shopping intelligent pour vos amis à fourrure, propulsé par l'IA.",
        'hero.cta1Label': 'Acheter maintenant',
        'hero.cta2Label': 'Ajouter votre animal'
      },
      ar: {
        'nav.home': 'الرئيسية',
        'nav.products': 'المنتجات',
        'nav.pets': 'حيواناتي الأليفة',
        'nav.orders': 'الطلبات',
        'nav.chat': 'الدردشة الذكية',
        'cat.food': 'طعام الحيوانات الأليفة',
        'cat.toys': 'الألعاب',
        'cat.healthWellness': 'الصحة والعافية',
        'cat.accessories': 'الإكسسوارات',
        'footer.shop': 'المتجر',
        'footer.support': 'الدعم',
        'footer.about': 'من نحن',
        'footer.legal': 'القانون',
        'footer.petFood': 'طعام الحيوانات الأليفة',
        'footer.toys': 'الألعاب',
        'footer.healthWellness': 'الصحة والعافية',
        'footer.faqs': 'الأسئلة الشائعة',
        'footer.shippingInfo': 'معلومات الشحن',
        'footer.ourStory': 'قصتنا',
        'footer.blog': 'المدونة',
        'footer.privacyPolicy': 'سياسة الخصوصية',
        'footer.termsOfService': 'شروط الخدمة',
        'hero.title': 'حيوانك الأليف يستحق الأفضل',
        'hero.subtitle': 'تسوق ذكي لأصدقائك ذوي الفراء، مدعوم بالذكاء الاصطناعي.',
        'hero.cta1Label': 'تسوق الآن',
        'hero.cta2Label': 'أضف حيوانك الأليف'
      }
    } as Record<string, Record<string, string>>
  },
  featureFlags: {
    show_pets_page: true,
    show_ai_chat: true,
    show_categories_section: true,
    show_featured_products: true,
    show_tailored_pets: true,
    show_ai_teaser: true,
    show_newsletter: true,
    enable_reviews: true,
    enable_wishlist: false,
    enable_live_chat: true
  } as Record<string, boolean>,
  products: {
    default_sort: 'default'
  } as { default_sort: string },
  currencies: ['USD'] as string[],
  watermark: {
    enabled: true,
    logoUrl: '',
    logoResourceId: '',
    position: 'bottom-right',
    opacity: 0.35,
    maxAreaRatio: 0.05
  } as {
    enabled: boolean;
    logoUrl: string;
    logoResourceId: string;
    position: 'top-left' | 'top-right' | 'bottom-left' | 'bottom-right';
    opacity: number;
    maxAreaRatio: number;
  },
  trustBadges: {
    freeShipping: { enabled: true, threshold: 50 },
    returns: { enabled: true, days: 30 },
    secureCheckout: { enabled: true }
  } as {
    freeShipping: { enabled: boolean; threshold: number };
    returns: { enabled: boolean; days: number };
    secureCheckout: { enabled: boolean };
  },
  productAudit: { enabled: false } as { enabled: boolean },
  orderSettings: {
    autoReview: false,
    maxItemsPerOrder: 10,
    orderPrefix: 'PAI',
    expiryHours: 24
  } as {
    autoReview: boolean;
    maxItemsPerOrder: number;
    orderPrefix: string;
    expiryHours: number;
  },
  shoppingInfo: {
    delivery: { enabled: true, handlingDays: 2, transitMinDays: 5, transitMaxDays: 10 },
    importFee: { enabled: false, amount: null as number | null, label: '' },
    // methods 已退役：前台付款方式改由支付通道启用状态联动，仅保留字段兼容历史配置
    paymentMethods: { enabled: true, methods: [] as string[] }
  } as {
    delivery: {
      enabled: boolean;
      handlingDays: number;
      transitMinDays: number;
      transitMaxDays: number;
    };
    importFee: { enabled: boolean; amount: number | null; label: string };
    paymentMethods: { enabled: boolean; methods: string[] };
  },
  homeHero: {
    useCarousel: false,
    hero: {
      titleKey: 'hero.title',
      title: 'Smart Shopping for Your Pet',
      subtitleKey: 'hero.subtitle',
      subtitle: 'AI-powered product recommendations tailored to your pet.',
      cta1LabelKey: 'hero.cta1Label',
      cta1Label: 'Shop Now',
      cta1To: '/products',
      cta2LabelKey: 'hero.cta2Label',
      cta2Label: 'Add Your Pet',
      cta2To: '/pets',
      backgroundImage: ''
    },
    carousel: {
      images: [] as { url: string; alt: string; link: string; title: string }[],
      autoplay: true,
      interval: 4000
    }
  },
  sections: [
    { type: 'hero', visible: true, order: 0, config: {} },
    { type: 'categories', visible: true, order: 1, config: {} },
    { type: 'featured_products', visible: true, order: 2, config: {} },
    { type: 'ai_teaser', visible: true, order: 3, config: {} }
  ],
  regions: [] as string[],
  diyPageSlug: ''
};

/** 选中元素的信息（元素选择模式下从 iframe 中提取） */
export type SelectedElementInfo = {
  elid: string;
  selector: string;
  tag: string;
  id: string;
  classes: string[];
  textContent: string;
  rect: { top: number; left: number; width: number; height: number };
  computedStyles: Record<string, string>;
};

/** 主题预设：经典配色方案 */
export const THEME_PRESETS: Record<
  string,
  { label: string; swatch: string[]; colors: Partial<typeof DEFAULT_SITE_CONFIG.theme> }
> = {
  forge: {
    label: 'Forge 绿 (默认)',
    swatch: ['#18a058', '#36ad6a', '#0c7a43'],
    colors: {
      preset: 'forge',
      primaryColor: '#18a058',
      primaryLight: '#36ad6a',
      primaryDark: '#0c7a43',
      secondaryColor: '#f0a020',
      accentColor: '#2080f0'
    }
  },
  apple: {
    label: 'Apple 风格',
    swatch: ['#0071e3', '#0077ed', '#0077ed'],
    colors: {
      preset: 'apple',
      primaryColor: '#0071e3',
      primaryLight: '#2997ff',
      primaryDark: '#0062cc',
      secondaryColor: '#f5f5f7',
      accentColor: '#ff3b30'
    }
  },
  cloudflare: {
    label: 'Cloudflare 橙',
    swatch: ['#f38020', '#faa040', '#c96a15'],
    colors: {
      preset: 'cloudflare',
      primaryColor: '#f38020',
      primaryLight: '#faa040',
      primaryDark: '#c96a15',
      secondaryColor: '#1d1d1d',
      accentColor: '#f59e0b'
    }
  },
  linear: {
    label: 'Linear 靛青',
    swatch: ['#5e6ad2', '#7d86dd', '#4a56c0'],
    colors: {
      preset: 'linear',
      primaryColor: '#5e6ad2',
      primaryLight: '#7d86dd',
      primaryDark: '#4a56c0',
      secondaryColor: '#8e8ea0',
      accentColor: '#2dd4bf'
    }
  },
  vercel: {
    label: 'Vercel 黑白',
    swatch: ['#000000', '#111111', '#000000'],
    colors: {
      preset: 'vercel',
      primaryColor: '#000000',
      primaryLight: '#333333',
      primaryDark: '#000000',
      secondaryColor: '#eaeaea',
      accentColor: '#ff0080'
    }
  },
  stripe: {
    label: 'Stripe 蓝紫',
    swatch: ['#635bff', '#8074ff', '#4b44d9'],
    colors: {
      preset: 'stripe',
      primaryColor: '#635bff',
      primaryLight: '#8074ff',
      primaryDark: '#4b44d9',
      secondaryColor: '#00d4ff',
      accentColor: '#ff80bf'
    }
  },
  notik: {
    label: 'Notion 灰',
    swatch: ['#2f3437', '#464c50', '#191c1d'],
    colors: {
      preset: 'notik',
      primaryColor: '#2f3437',
      primaryLight: '#464c50',
      primaryDark: '#191c1d',
      secondaryColor: '#eb5757',
      accentColor: '#f7c948'
    }
  },
  shopify: {
    label: 'Shopify 青',
    swatch: ['#008060', '#009e73', '#006b51'],
    colors: {
      preset: 'shopify',
      primaryColor: '#008060',
      primaryLight: '#009e73',
      primaryDark: '#006b51',
      secondaryColor: '#002e25',
      accentColor: '#fb7185'
    }
  }
};

/** 站点配置编辑器状态 */
export const useDiyStore = defineStore('diy-store', () => {
  /** 当前选中的站点配置项 key */
  const activeSiteConfigItem = ref<SiteConfigKey | null>(null);
  /** 站点配置数据 */
  const siteConfig = reactive<any>(JSON.parse(JSON.stringify(DEFAULT_SITE_CONFIG)));

  // ========== 元素选择模式状态 ==========
  const elementSelectMode = ref(false);
  const selectedElement = ref<SelectedElementInfo | null>(null);

  // ========== 站点配置方法 ==========
  async function fetchSiteConfig() {
    try {
      const res = await httpGet('/api/admin/v1/site/config');
      const data = res.data?.data ?? res.data ?? res;
      if (data && typeof data === 'object') {
        const defaults = JSON.parse(JSON.stringify(DEFAULT_SITE_CONFIG));
        deepMerge(defaults, data);
        // 同步到 reactive store
        Object.keys(defaults).forEach(k => {
          siteConfig[k] = JSON.parse(JSON.stringify(defaults[k]));
        });
      }
    } catch {
      /* 配置未就绪时使用默认值 */
    }
  }

  async function saveSiteConfig() {
    // 保存前按 order 字段同步导航顺序，并兜底拼接 nav. 前缀（兼容历史数据/直接编辑漏前缀）
    if (Array.isArray(siteConfig.navigation)) {
      siteConfig.navigation.forEach((n: any, i: number) => {
        n.order = i;
        if (n.labelKey && !String(n.labelKey).trim().startsWith('nav.')) {
          n.labelKey = `nav.${String(n.labelKey).trim().replace(/^\.+/, '')}`;
        }
      });
    }
    if (Array.isArray(siteConfig.categories)) {
      siteConfig.categories.forEach((c: any, i: number) => {
        c.order = i;
        // 分类 i18n key 统一 cat. 前缀（兼容历史 footer. 开头 / 漏前缀数据）
        // 注意 footer.petFood 应映射为 cat.food（规范翻译键），而非 cat.petFood
        const CAT_KEY_MAP: Record<string, string> = { petFood: 'food' };
        if (c.nameKey) {
          const k = String(c.nameKey).trim().replace(/^\.+/, '');
          if (k.startsWith('cat.')) {
            c.nameKey = k;
          } else if (k.startsWith('footer.')) {
            const suffix = k.replace(/^footer\./, '');
            c.nameKey = `cat.${CAT_KEY_MAP[suffix] || suffix}`;
          } else {
            c.nameKey = `cat.${k}`;
          }
        }
      });
    }
    if (siteConfig.footer?.linkGroups) {
      siteConfig.footer.linkGroups.forEach((g: any, i: number) => {
        g.order = i;
      });
    }
    // Hero i18n key 统一 hero. 前缀（兼容历史 home. 前缀数据，保存时迁移为 hero.*）
    const heroCfg: any = siteConfig.homeHero?.hero;
    if (heroCfg && typeof heroCfg === 'object') {
      const HERO_KEY_MAP: Record<string, string> = {
        'home.heroTitle': 'hero.title',
        'home.heroDesc': 'hero.subtitle',
        'home.shopNow': 'hero.cta1Label',
        'home.addPet': 'hero.cta2Label'
      };
      (['titleKey', 'subtitleKey', 'cta1LabelKey', 'cta2LabelKey'] as const).forEach(f => {
        const k = String(heroCfg[f] || '')
          .trim()
          .replace(/^\.+/, '');
        if (!k) {
          heroCfg[f] = '';
          return;
        }
        if (k.startsWith('hero.')) {
          heroCfg[f] = k;
          return;
        }
        if (k.startsWith('home.')) {
          heroCfg[f] = HERO_KEY_MAP[k] || `hero.${k.replace(/^home\./, '')}`;
          return;
        }
        heroCfg[f] = `hero.${k}`;
      });
    }
    // translations 中 home.* hero 键迁移为 hero.*（避免 C 端旧 key 失效）
    const heroLegacyMap: Record<string, string> = {
      'home.heroTitle': 'hero.title',
      'home.heroDesc': 'hero.subtitle',
      'home.shopNow': 'hero.cta1Label',
      'home.addPet': 'hero.cta2Label'
    };
    const tDicts: any = siteConfig.i18n?.translations;
    if (tDicts && typeof tDicts === 'object') {
      Object.keys(tDicts).forEach(lc => {
        const dict = tDicts[lc];
        if (!dict || typeof dict !== 'object') return;
        Object.keys(heroLegacyMap).forEach(oldK => {
          if (oldK in dict && !(heroLegacyMap[oldK] in dict)) {
            dict[heroLegacyMap[oldK]] = dict[oldK];
          }
          delete dict[oldK];
        });
      });
    }
    const res = await httpPut('/api/admin/v1/site/config', { config: deepClone(siteConfig) });
    const data = res.data?.data ?? res.data;
    if (data && typeof data === 'object') {
      const defaults = JSON.parse(JSON.stringify(DEFAULT_SITE_CONFIG));
      deepMerge(defaults, data);
      Object.keys(defaults).forEach(k => {
        siteConfig[k] = JSON.parse(JSON.stringify(defaults[k]));
      });
    }
    return res;
  }

  function selectSiteConfigItem(key: SiteConfigKey | null) {
    activeSiteConfigItem.value = key;
    if (key) selectedElement.value = null;
  }

  // ========== 元素选择方法 ==========
  function setElementSelectMode(v: boolean) {
    elementSelectMode.value = v;
  }
  function setSelectedElement(el: SelectedElementInfo | null) {
    selectedElement.value = el;
    if (el) activeSiteConfigItem.value = null;
  }
  function reset() {
    activeSiteConfigItem.value = null;
    selectedElement.value = null;
    elementSelectMode.value = false;
  }

  return {
    activeSiteConfigItem,
    siteConfig,
    fetchSiteConfig,
    saveSiteConfig,
    selectSiteConfigItem,
    elementSelectMode,
    selectedElement,
    setElementSelectMode,
    setSelectedElement,
    reset
  };
});

// ---- 工具函数 ----
function deepClone<T>(o: T): T {
  return JSON.parse(JSON.stringify(o));
}
function deepMerge(base: any, override: any) {
  if (!override || typeof override !== 'object') return;
  for (const k of Object.keys(override)) {
    const v = override[k];
    if (
      v &&
      typeof v === 'object' &&
      !Array.isArray(v) &&
      base[k] &&
      typeof base[k] === 'object' &&
      !Array.isArray(base[k])
    ) {
      deepMerge(base[k], v);
    } else {
      base[k] = v;
    }
  }
}
