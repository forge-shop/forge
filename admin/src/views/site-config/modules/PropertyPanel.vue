<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue';
import { NButton, NColorPicker, NInput, NInputNumber, NSelect, NSlider, NSwitch, NTag } from 'naive-ui';
import { VueDraggable } from 'vue-draggable-plus';
import { useDiyStore, SITE_CONFIG_ITEMS, THEME_PRESETS } from '@/store/modules/diy';
import type { SelectedElementInfo } from '@/store/modules/diy';
import { resourceApi } from '@/service/api/resources';
import ResourcePickerModal, { type ResourceItem } from '@/components/ResourcePickerModal.vue';
import FieldLabel from './FieldLabel.vue';
import ConfigCard from './ConfigCard.vue';

const store = useDiyStore();

const activeConfigKey = computed(() => store.activeSiteConfigItem);

const selectedElement = computed<SelectedElementInfo | null>(() => store.selectedElement);

function clearSelectedElement() {
  store.setSelectedElement(null);
}

const configLabel = computed(() => {
  const item = SITE_CONFIG_ITEMS.find(i => i.key === activeConfigKey.value);
  return item?.label || '';
});

const config = computed(() => store.siteConfig);

/**
 * 简易 SVG sanitize：过滤 <script> / <iframe> / <object> / <embed> / 内联事件 onxxx= / javascript: 协议，
 * 防止 v-html 注入。生产级可替换为 dompurify，这里轻量覆盖常见攻击向量。
 */
function sanitizeSvg(input: string): string {
  if (!input) return '';
  let s = input;
  // 1) 移除危险标签（含内部内容，非贪婪）
  s = s.replace(/<\s*(script|iframe|object|embed|form|input|button|a)\b[\s\S]*?<\/\s*\1\s*>/gi, '');
  s = s.replace(/<\s*(script|iframe|object|embed|form|input|button|a)\b[^>]*(\/)?>/gi, '');
  // 2) 移除 XML 外部实体解析 / DOCTYPE 注入
  s = s.replace(/<!DOCTYPE[\s\S]*?>/gi, '');
  s = s.replace(/<!\[CDATA\[[\s\S]*?\]\]>/g, '');
  s = s.replace(/<\?[\s\S]*?\?>/g, '');
  // 3) 移除所有 onxxx= 事件处理
  s = s.replace(/\son[a-z]+\s*=\s*("([^"]*)"|'([^']*)'|([^\s>]+))/gi, '');
  // 4) 移除 href / src 等属性中的 javascript: / data:text/html 协议
  s = s.replace(
    /(\s(?:href|src|srcdoc|xlink:href|action|style)\s*=\s*)("([^"]*)"|'([^']*)')/gi,
    (match, _attr, quoted) => {
      const inner = quoted.slice(1, -1).trim();
      if (/^(javascript|vbscript|data:text)/i.test(inner.replace(/\s+/g, ''))) return '';
      return match;
    }
  );
  // 5) 禁止 style 内的 expression / url(javascript:)
  s = s.replace(/(\sstyle\s*=\s*)("([^"]*)"|'([^']*)')/gi, (_, attr, quoted) => {
    const raw = quoted.slice(1, -1);
    const cleaned = raw.replace(/expression\s*\(/gi, '').replace(/url\s*\(\s*['"]?\s*javascript:/gi, 'url("');
    return `${attr}"${cleaned}"`;
  });
  return s;
}

/** 品牌 SVG 代码的实时预览（经过 sanitize） */
const brandSvgPreview = computed(() => {
  if (config.value.brand?.logo?.type !== 'svg') return '';
  return sanitizeSvg(config.value.brand?.logo?.data || '');
});

/** 品牌文字颜色：auto=跟随主题主色（随主题变化）；#hex=自定义固定颜色 */
const brandNameColor = computed(() => {
  const c = config.value.brand?.nameColor;
  if (c && c !== 'auto' && /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(c)) return c;
  return config.value.theme?.primaryColor || '#4f46e5';
});
/** 品牌文字颜色模式：auto / custom（custom 时 nameColor 存储 hex） */
const brandNameColorMode = computed({
  get: () => (config.value.brand?.nameColor && config.value.brand.nameColor !== 'auto' ? 'custom' : 'auto'),
  set: (v: string) => {
    if (v === 'auto') {
      config.value.brand.nameColor = 'auto';
    } else if (!config.value.brand.nameColor || config.value.brand.nameColor === 'auto') {
      config.value.brand.nameColor = config.value.theme?.primaryColor || '#18a058';
    }
  }
});

const saving = ref(false);

const localeOptions = [
  { label: 'English', value: 'en' },
  { label: '中文', value: 'zh' },
  { label: '日本語', value: 'ja' },
  { label: '한국어', value: 'ko' },
  { label: 'Français', value: 'fr' },
  { label: 'Deutsch', value: 'de' },
  { label: 'Español', value: 'es' },
  { label: 'العربية', value: 'ar' }
];

const localeTabsOptions = computed(() => {
  const locales = config.value.i18n?.locales || [];
  return locales.filter(Boolean).map((locale: string) => {
    const found = localeOptions.find(opt => opt.value === locale);
    return { label: found?.label || locale, value: locale };
  });
});

/** 多语言总闸（i18n.enabled，缺省 true：兼容未写入该字段的存量配置） */
const i18nEnabled = computed({
  get: () => config.value.i18n?.enabled !== false,
  set: (val: boolean) => {
    if (!config.value.i18n) config.value.i18n = {};
    config.value.i18n.enabled = val;
  }
});

/** 默认语言候选：优先已勾选语言（空清单时退回全集） */
const defaultLocaleOptions = computed(() => {
  const locales: string[] = (config.value.i18n?.locales || []).filter(Boolean);
  const pool = locales.length > 0 ? localeOptions.filter(opt => locales.includes(opt.value)) : localeOptions;
  return pool.length > 0 ? pool : localeOptions;
});

/** 生效语言预览（总闸关闭 → 仅默认语言） */
const effectiveLocaleLabels = computed(() => {
  const def = String(config.value.i18n?.defaultLocale || 'en');
  const codes = i18nEnabled.value ? (config.value.i18n?.locales || [def]) : [def];
  return codes
    .filter(Boolean)
    .map((code: string) => localeOptions.find(opt => opt.value === code)?.label || code)
    .join('、');
});

/** 法务信息按语言覆盖：占位符落在语法内嵌位置时（de: “Recht von {{JURISDICTION}}”）
 *  需要该语言自己的写法，留空字段回退全局值。 */
const legalOverrideLocale = ref('de');
const legalOverrideLocaleOptions = [
  { label: 'English (en)', value: 'en' },
  { label: '中文 (zh)', value: 'zh' },
  { label: 'Deutsch (de)', value: 'de' },
  { label: 'Français (fr)', value: 'fr' },
  { label: 'العربية (ar)', value: 'ar' }
];
type LegalOverrideField = 'companyLegalName' | 'registeredAddress' | 'privacyEmail' | 'jurisdiction';

function emptyLegalOverride() {
  return { companyLegalName: '', registeredAddress: '', privacyEmail: '', jurisdiction: '' };
}

/** 取（必要时创建）指定语言的覆盖桶，保证 v-model 写入落在 store.siteConfig 上 */
function legalOverrideBucket(lang: string) {
  const legal = config.value.legal as any;
  if (!legal.byLocale || typeof legal.byLocale !== 'object') legal.byLocale = {};
  if (!legal.byLocale[lang]) legal.byLocale[lang] = emptyLegalOverride();
  return legal.byLocale[lang] as Record<LegalOverrideField, string>;
}

const legalOverride = computed(() => legalOverrideBucket(legalOverrideLocale.value));

/** 各语言 {{JURISDICTION}} 内嵌句式的推荐写法（只填空字段，不覆盖已填内容） */
const SUGGESTED_JURISDICTION: Record<string, string> = {
  en: 'the People\u2019s Republic of China',
  zh: '中华人民共和国',
  de: 'der Volksrepublik China',
  fr: 'la République populaire de Chine',
  ar: 'جمهورية الصين الشعبية'
};

function applySuggestedJurisdictions() {
  Object.entries(SUGGESTED_JURISDICTION).forEach(([lang, value]) => {
    const bucket = legalOverrideBucket(lang);
    if (!bucket.jurisdiction) bucket.jurisdiction = value;
  });
}

watch(
  () => legalOverrideLocale.value,
  lang => {
    legalOverrideBucket(lang);
  },
  { immediate: true }
);

const FLAG_LABELS: Record<string, string> = {
  show_pets_page: '宠物页面',
  show_ai_chat: 'AI客服聊天',
  show_categories_section: '分类展示区',
  show_featured_products: '精选商品区',
  show_tailored_pets: '宠物定制推荐区',
  show_ai_teaser: 'AI推荐引导横幅',
  show_newsletter: '底部订阅邮件',
  enable_reviews: '商品评价',
  enable_wishlist: '心愿单',
  enable_live_chat: '在线客服浮窗'
};

/** 导航配置 - 快捷预设 */
const NAV_PRESETS: Array<{ label: string; to: string; featureFlag?: string }> = [
  { label: '🏠 首页', to: '/' },
  { label: '🛍 商品', to: '/products' },
  { label: '🐾 宠物', to: '/pets', featureFlag: 'show_pets_page' },
  { label: '📦 订单', to: '/orders' },
  { label: '💬 AI客服', to: '/chat', featureFlag: 'show_ai_chat' },
  { label: '👤 登录', to: '/login' },
  { label: '📝 注册', to: '/register' },
  { label: '📖 博客', to: '/blog' }
];

/** 导航路径下拉选项（常用路径） */
const PATH_OPTIONS = NAV_PRESETS.map(p => ({ label: `${p.label}  →  ${p.to}`, value: p.to })).concat([
  { label: '/cart 购物车', value: '/cart' },
  { label: '/checkout 结算', value: '/checkout' },
  { label: '/faq 常见问题', value: '/faqs' },
  { label: '/contact 联系我们', value: '/contact' },
  { label: '/about 关于我们', value: '/story' },
  { label: '/shipping 配送', value: '/shipping' },
  { label: '/returns 退换货', value: '/returns' },
  { label: '/privacy 隐私政策', value: '/privacy' },
  { label: '/terms 服务条款', value: '/terms' }
]);

/** feature flag 下拉选项（首项为空值=不联动，保证已选后可取消） */
const FLAG_OPTIONS = [
  { label: '不联动（留空）', value: '' },
  ...Object.entries(FLAG_LABELS).map(([value, label]) => ({
    label: `${value} (${label})`,
    value
  }))
];

/** 商品默认排序档位选项 */
const PRODUCT_SORT_OPTIONS = [
  { label: '综合排序（人工权重 → 销量 → 上架时间）', value: 'default' },
  { label: '销量优先', value: 'sales' },
  { label: '最新上架', value: 'newest' },
  { label: '价格从低到高', value: 'price_asc' },
  { label: '价格从高到低', value: 'price_desc' }
];

/**
 * ============ 自动 i18n 工具函数 ============
 *  - slugify：把中文/英文标签转成 camelCase key 片段
 *  - ensureAllLocalesReady：确保启用的 locales 都有 translations 表（默认 zh/en 至少存在）
 *  - writeTranslation：写某个 locale 的翻译（写入所有启用的 locale，中文 locale 用原文，英文 locale 简单占位或用简单原文）
 *  - bindLabelToI18n：用户改 label 时，若 labelKey 为空则生成并回填，同时写入翻译表
 */

const ZH_RE = /[\u4e00-\u9fa5]/;

/**
 * 轻量转 key：
 *  - 含中文 → 拼音风格（无法拼音就用 nav.item${n} 递增 fallback，这里简单用 hash-free index）
 *  - 英文 → camelCase
 *  - 返回结果保证唯一性（在现有 translations keys + 已有 labelKeys 中查重）
 */
function slugifyPart(input: string): string {
  const s = (input || '').trim();
  if (!s) return 'item';
  if (ZH_RE.test(s)) {
    // 中文：简单 fallback：每个字 -> 'zh'，实际项目可替换为 pinyin-pro，这里用简短 hash
    return (
      'zh_' +
      Array.from(s)
        .slice(0, 4)
        .map(ch => ch.charCodeAt(0).toString(36))
        .join('')
    );
  }
  // 英文/数字：word 分隔 → camelCase
  const words = s.split(/[^A-Za-z0-9]+/).filter(Boolean);
  if (words.length === 0) return 'item';
  const first = words[0].toLowerCase();
  const rest = words.slice(1).map(w => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase());
  return (first + rest.join('')).replace(/^[0-9]+/, '');
}

function usedI18nKeys(): Set<string> {
  const set = new Set<string>();
  if (config.value.i18n?.translations) {
    for (const locale of Object.keys(config.value.i18n.translations)) {
      Object.keys(config.value.i18n.translations[locale]).forEach(k => set.add(k));
    }
  }
  (config.value.navigation || []).forEach((n: any) => n.labelKey && set.add(n.labelKey));
  (config.value.categories || []).forEach((c: any) => c.nameKey && set.add(c.nameKey));
  (config.value.footer?.linkGroups || []).forEach((g: any) => {
    if (g.titleKey) set.add(g.titleKey);
    (g.links || []).forEach((l: any) => l.labelKey && set.add(l.labelKey));
  });
  return set;
}

function ensureAllLocalesReady() {
  if (!config.value.i18n) return;
  if (!config.value.i18n.locales || config.value.i18n.locales.length === 0) {
    config.value.i18n.locales = ['zh', 'en'];
  }
  if (!config.value.i18n.defaultLocale) {
    config.value.i18n.defaultLocale = config.value.i18n.locales[0];
  }
  if (!config.value.i18n.translations) config.value.i18n.translations = {};
  for (const locale of config.value.i18n.locales) {
    if (!config.value.i18n.translations[locale]) {
      config.value.i18n.translations[locale] = {};
    }
  }
}

/**
 * 生成唯一 i18n key 并写入 translations 表（所有启用 locale）
 * @param prefix 命名空间，如 'nav' / 'cat' / 'footer' / 'footer.link'
 * @param value 用户输入的原始标签文本
 */
function generateLabelKeyAndWrite(prefix: string, value: string): string {
  ensureAllLocalesReady();
  const used = usedI18nKeys();
  const base = slugifyPart(value) || 'item';
  let key = `${prefix}.${base}`;
  let i = 2;
  while (used.has(key)) {
    key = `${prefix}.${base}${i}`;
    i += 1;
  }
  // 写入所有启用 locale
  const locales = config.value.i18n!.locales as string[];
  for (const locale of locales) {
    ensureTranslationsForLocale(locale);
    // 中文 locale：写入用户原文；英文 locale：如用户写英文就用原文，否则先用占位 + 中文原文
    if (locale.startsWith('zh') || ZH_RE.test(value) === false) {
      config.value.i18n!.translations![locale][key] = value;
    } else {
      config.value.i18n!.translations![locale][key] = value; // 占位，用户可后续在翻译面板精修
    }
  }
  return key;
}

/**
 * 手动修改 i18n key 时，把旧 key 下已有的所有 locale 翻译值迁移到新 key，
 * 若旧 key 不存在值则回写 fallbackValue 到新 key（防止 labelKey 与 translations 字典 key 脱节）。
 */
function renameTranslationKey(oldKey: string, newKey: string, fallbackValue?: string) {
  const from = (oldKey || '').trim();
  const to = (newKey || '').trim();
  if (!to || from === to) return;
  ensureAllLocalesReady();
  const locales = config.value.i18n!.locales as string[];
  for (const locale of locales) {
    ensureTranslationsForLocale(locale);
    const dict = config.value.i18n!.translations![locale];
    if (from && Object.prototype.hasOwnProperty.call(dict, from)) {
      dict[to] = dict[from];
      const { [from]: _dropped, ...rest } = dict;
      Object.assign(dict, rest);
    } else if (fallbackValue !== undefined && fallbackValue !== null && `${fallbackValue}`.length > 0) {
      if (!Object.prototype.hasOwnProperty.call(dict, to)) {
        dict[to] = `${fallbackValue}`;
      }
    }
  }
}

/** ============ i18n key 手动变更回调（迁移旧 key → 新 key，避免 translations 错位） ============ */

function onNavLabelKeyChanged(idx: number | string, oldKey: string, v: string | number) {
  const i = Number(idx);
  const item: any = config.value.navigation?.[i];
  if (!item) return;
  // 自动剥离并拼接 nav. 公共前缀：输入框只填后缀，存储为完整 key（兼容粘贴完整 key 的场景）
  const raw = String(v ?? '').trim();
  let suffix = raw.startsWith('nav.') ? raw.slice(4) : raw;
  suffix = suffix.replace(/^\.+/, '');
  const newKey = suffix ? `nav.${suffix}` : '';
  item.labelKey = newKey;
  renameTranslationKey(oldKey, newKey, item.label);
}

/** 导航 labelKey 显示为去前缀后的后缀（输入框只展示/编辑 nav. 之后的部分） */
function navKeySuffix(key: string): string {
  const k = (key || '').trim();
  return k.startsWith('nav.') ? k.slice(4) : k;
}

function onCategoryNameKeyChanged(idx: number | string, oldKey: string, v: string | number) {
  const i = Number(idx);
  const cat: any = config.value.categories?.[i];
  if (!cat) return;
  // 自动剥离并拼接 cat. 公共前缀（兼容粘贴完整 cat.xxx 或历史 footer.xxx 的场景）
  const raw = String(v ?? '').trim();
  let suffix = raw.startsWith('cat.') ? raw.slice(4) : raw;
  suffix = suffix.replace(/^\.+/, '');
  const newKey = suffix ? `cat.${suffix}` : '';
  cat.nameKey = newKey;
  renameTranslationKey(oldKey, newKey, cat.name);
}

/** 分类 nameKey 显示为去前缀后的后缀（输入框只展示/编辑 cat. 之后的部分） */
function catKeySuffix(key: string): string {
  const k = (key || '').trim();
  return k.startsWith('cat.') ? k.slice(4) : k;
}

function onGroupTitleKeyChanged(gIdx: number | string, oldKey: string, v: string | number) {
  const gi = Number(gIdx);
  const group: any = config.value.footer?.linkGroups?.[gi];
  if (!group) return;
  // 自动剥离并拼接 footer. 公共前缀（兼容粘贴完整 footer.xxx 的场景）
  const raw = String(v ?? '').trim();
  let suffix = raw.startsWith('footer.') ? raw.slice(7) : raw;
  suffix = suffix.replace(/^\.+/, '');
  const newKey = suffix ? `footer.${suffix}` : '';
  group.titleKey = newKey;
  renameTranslationKey(oldKey, newKey, group.title);
}

/** 页脚 key 显示为去前缀后的后缀（输入框只展示/编辑 footer. 之后的部分） */
function footerKeySuffix(key: string): string {
  const k = (key || '').trim();
  return k.startsWith('footer.') ? k.slice(7) : k;
}

function onLinkLabelKeyChanged(gIdx: number | string, lIdx: number | string, oldKey: string, v: string | number) {
  const gi = Number(gIdx);
  const li = Number(lIdx);
  const link: any = config.value.footer?.linkGroups?.[gi]?.links?.[li];
  if (!link) return;
  // 自动剥离并拼接 footer. 公共前缀（兼容粘贴完整 footer.xxx 或 footer.link.xxx 的场景）
  const raw = String(v ?? '').trim();
  let suffix = raw.startsWith('footer.') ? raw.slice(7) : raw;
  suffix = suffix.replace(/^\.+/, '');
  const newKey = suffix ? `footer.${suffix}` : '';
  link.labelKey = newKey;
  renameTranslationKey(oldKey, newKey, link.label);
}

/** 历史 home.* hero 键 → hero.* 标准键 的后缀映射（兼容旧数据，编辑时自动迁移） */
const HERO_LEGACY_SUFFIX_MAP: Record<string, string> = {
  heroTitle: 'title',
  heroDesc: 'subtitle',
  shopNow: 'cta1Label',
  addPet: 'cta2Label'
};

function heroKeySuffix(key: string): string {
  const k = (key || '').trim();
  if (k.startsWith('hero.')) return k.slice(5);
  if (k.startsWith('home.')) return HERO_LEGACY_SUFFIX_MAP[k.slice(5)] ?? k.slice(5);
  return k;
}

function onHeroTextKeyChanged(
  field: 'titleKey' | 'subtitleKey' | 'cta1LabelKey' | 'cta2LabelKey',
  oldKey: string,
  v: string | number
) {
  // 自动剥离并拼接 hero. 公共前缀（兼容粘贴完整 hero.xxx / 历史 home.xxx 的场景，旧 key 自动迁移为 hero.*）
  const raw = String(v ?? '').trim();
  let suffix = raw.startsWith('hero.') ? raw.slice(5) : raw.startsWith('home.') ? raw.slice(5) : raw;
  suffix = suffix.replace(/^\.+/, '');
  suffix = HERO_LEGACY_SUFFIX_MAP[suffix] ?? suffix;
  const newKey = suffix ? `hero.${suffix}` : '';
  const hero: any = config.value.homeHero?.hero;
  if (!hero) return;
  hero[field] = newKey;
  const fallbackField =
    field === 'titleKey'
      ? 'title'
      : field === 'subtitleKey'
        ? 'subtitle'
        : field === 'cta1LabelKey'
          ? 'cta1Label'
          : 'cta2Label';
  renameTranslationKey(oldKey, newKey, hero[fallbackField]);
}

/** ============ 各模块 label 变更回调 ============ */

function onNavLabelChanged(idx: number | string, v: string | number) {
  const i = Number(idx);
  const value = String(v ?? '');
  const item: any = config.value.navigation?.[i];
  if (!item || !value) return;
  if (!item.labelKey) {
    item.labelKey = generateLabelKeyAndWrite('nav', value);
  } else {
    // 已有 key：更新各 locale 中的 value（保持 key 不变）
    ensureAllLocalesReady();
    const locales = config.value.i18n!.locales as string[];
    for (const locale of locales) {
      ensureTranslationsForLocale(locale);
      config.value.i18n!.translations![locale][item.labelKey] = value;
    }
  }
}

function onCategoryNameChanged(idx: number | string, v: string | number) {
  const i = Number(idx);
  const value = String(v ?? '');
  const cat: any = config.value.categories?.[i];
  if (!cat || !value) return;
  if (!cat.nameKey) {
    cat.nameKey = generateLabelKeyAndWrite('cat', value);
    // 顺便生成 slug（name 若英文直接 slugify，中文使用 nameKey 后缀）
    if (!cat.slug) {
      const base = ZH_RE.test(value)
        ? slugifyPart(value)
        : value
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, '-')
            .replace(/^-|-$/g, '');
      cat.slug = base || `cat-${Date.now()}`;
    }
  } else {
    ensureAllLocalesReady();
    const locales = config.value.i18n!.locales as string[];
    for (const locale of locales) {
      ensureTranslationsForLocale(locale);
      config.value.i18n!.translations![locale][cat.nameKey] = value;
    }
  }
}

function onGroupTitleChanged(gIdx: number | string, v: string | number) {
  const gi = Number(gIdx);
  const value = String(v ?? '');
  const group: any = config.value.footer?.linkGroups?.[gi];
  if (!group || !value) return;
  if (!group.titleKey) {
    group.titleKey = generateLabelKeyAndWrite('footer', value);
  } else {
    ensureAllLocalesReady();
    const locales = config.value.i18n!.locales as string[];
    for (const locale of locales) {
      ensureTranslationsForLocale(locale);
      config.value.i18n!.translations![locale][group.titleKey] = value;
    }
  }
}

function onLinkLabelChanged(gIdx: number | string, lIdx: number | string, v: string | number) {
  const gi = Number(gIdx);
  const li = Number(lIdx);
  const value = String(v ?? '');
  const link: any = config.value.footer?.linkGroups?.[gi]?.links?.[li];
  if (!link || !value) return;
  if (!link.labelKey) {
    link.labelKey = generateLabelKeyAndWrite('footer.link', value);
  } else {
    ensureAllLocalesReady();
    const locales = config.value.i18n!.locales as string[];
    for (const locale of locales) {
      ensureTranslationsForLocale(locale);
      config.value.i18n!.translations![locale][link.labelKey] = value;
    }
  }
}

const customFlags = computed(() => {
  const result: Record<string, boolean> = {};
  if (!config.value.featureFlags) return result;
  for (const k of Object.keys(config.value.featureFlags)) {
    if (!(k in FLAG_LABELS)) {
      result[k] = config.value.featureFlags[k];
    }
  }
  return result;
});

const newFlagKey = ref('');

function addFlag() {
  const k = newFlagKey.value.trim();
  if (k && config.value.featureFlags) {
    config.value.featureFlags[k] = false;
    newFlagKey.value = '';
  }
}

function deleteCustomFlag(key: string) {
  if (config.value.featureFlags) {
    const { [key]: _dropped, ...rest } = config.value.featureFlags;
    Object.assign(config.value.featureFlags, rest);
  }
}

async function handleSaveSiteConfig() {
  saving.value = true;
  try {
    await store.saveSiteConfig();
    // 同步资源引用关系（失败不阻塞保存主流程）
    const usedIds = collectUsedResourceIds();
    if (usedIds.length) {
      try {
        await resourceApi.syncRefs({
          refType: 'site_config',
          refId: 'active',
          refLabel: '站点配置',
          resourceIds: usedIds
        });
      } catch {
        window.$message?.warning('资源引用同步失败');
      }
    }
    window.$message?.success('站点配置已保存');
  } catch {
    window.$message?.error('保存失败');
  } finally {
    saving.value = false;
  }
}

/** 扫描站点配置中当前实际使用到的资源 id（图片字段为空时不收集） */
function collectUsedResourceIds(): string[] {
  const ids = new Set<string>();
  const c = config.value;
  const add = (id?: string) => {
    if (id) ids.add(id);
  };
  if (c.brand?.logo?.data && c.brand?.logo?.resourceId) add(c.brand.logo.resourceId);
  if (c.brand?.favicon && c.brand?.faviconResourceId) add(c.brand.faviconResourceId);
  (c.categories || []).forEach((cat: any) => {
    if (cat?.image && cat?.resourceId) add(cat.resourceId);
  });
  if (c.homeHero?.hero?.backgroundImage && c.homeHero?.hero?.resourceId) {
    add(c.homeHero.hero.resourceId);
  }
  (c.homeHero?.carousel?.images || []).forEach((img: any) => {
    if (img?.url && img?.resourceId) add(img.resourceId);
  });
  if (c.watermark?.logoUrl && c.watermark?.logoResourceId) add(c.watermark.logoResourceId);
  return Array.from(ids);
}

/** 资源选择弹窗状态 */
type PickerTarget = 'brandLogo' | 'favicon' | 'heroBg' | 'categoryImage' | 'carouselImage' | 'carouselImageNew' | 'watermarkLogo';
const picker = reactive<{ show: boolean; target: PickerTarget | null; multiple: boolean; index: number }>({
  show: false,
  target: null,
  multiple: false,
  index: 0
});

function openResourcePicker(opts: UploadTarget, multiple = false) {
  picker.target = opts.target;
  picker.index = 'index' in opts ? opts.index : 0;
  picker.multiple = multiple;
  picker.show = true;
}

function onResourcePicked(items: ResourceItem[]) {
  if (!picker.target || !items.length) return;
  const first = items[0];
  switch (picker.target) {
    case 'brandLogo':
      config.value.brand.logo.data = first.url;
      config.value.brand.logo.resourceId = first.id;
      break;
    case 'favicon':
      config.value.brand.favicon = first.url;
      config.value.brand.faviconResourceId = first.id;
      break;
    case 'heroBg':
      config.value.homeHero.hero.backgroundImage = first.url;
      config.value.homeHero.hero.resourceId = first.id;
      break;
    case 'categoryImage':
      if (config.value.categories[picker.index]) {
        const cat = config.value.categories[picker.index];
        cat.image = first.url;
        cat.resourceId = first.id;
      }
      break;
    case 'carouselImage':
      if (config.value.homeHero.carousel.images[picker.index]) {
        const img = config.value.homeHero.carousel.images[picker.index];
        img.url = first.url;
        img.resourceId = first.id;
      }
      break;
    case 'carouselImageNew':
      items.forEach(it => {
        config.value.homeHero.carousel.images.push({
          url: it.url,
          alt: '',
          link: '',
          title: '',
          resourceId: it.id
        });
      });
      break;
    case 'watermarkLogo':
      config.value.watermark.logoUrl = first.url;
      config.value.watermark.logoResourceId = first.id;
      break;
  }
}

type UploadTarget =
  | { target: 'brandLogo' }
  | { target: 'favicon' }
  | { target: 'heroBg' }
  | { target: 'categoryImage'; index: number }
  | { target: 'carouselImage'; index: number }
  | { target: 'carouselImageNew' }
  | { target: 'watermarkLogo' };

function applyThemePreset(presetKey: string) {
  const preset = THEME_PRESETS[presetKey];
  if (!preset || !preset.colors) return;
  const colors = preset.colors as any;
  for (const k of Object.keys(colors)) {
    if (k in config.value.theme) {
      config.value.theme[k] = colors[k];
    }
  }
}

function addNavItem() {
  const item: any = {
    key: `nav_${Date.now()}`,
    to: '/',
    label: '新导航',
    labelKey: '',
    visible: true,
    order: 0,
    _open: true
  };
  config.value.navigation.push(item);
  // 自动生成 i18n labelKey + 翻译
  item.labelKey = generateLabelKeyAndWrite('nav', item.label);
}

/** 导航快捷预设：一键添加并绑定 feature flag 联动 */
function addNavPreset(preset: { label: string; to: string; featureFlag?: string }) {
  // 若已有 to 相同的导航项，不再重复添加（避免重复）
  const exists = (config.value.navigation || []).some((n: any) => n.to === preset.to);
  if (exists) {
    window.$message?.warning(`已存在跳转路径为 ${preset.to} 的导航项`);
    return;
  }
  const item: any = {
    key: `nav_${Date.now()}`,
    to: preset.to,
    label: preset.label.replace(/^[^\u4e00-\u9fa5A-Za-z]+/, '').trim() || preset.label,
    labelKey: '',
    visible: true,
    order: 0,
    featureFlag: preset.featureFlag || '',
    _open: true
  };
  config.value.navigation.push(item);
  item.labelKey = generateLabelKeyAndWrite('nav', item.label);
  // 若绑定了 feature flag 且当前 flag=false，则初始置为不可见（自动同步）
  if (item.featureFlag && config.value.featureFlags && config.value.featureFlags[item.featureFlag] === false) {
    item.visible = false;
  }
}

/**
 * 导航 feature flag 联动监听器
 *  - 当 feature flag X 关闭时：所有 featureFlag === X 的导航项 visible=false
 *  - 当 feature flag X 打开时：还原 visible=true（仅针对那些因 flag 被关闭的项，这里简单恢复）
 */
watch(
  () => config.value.featureFlags,
  flags => {
    if (!flags || !config.value.navigation) return;
    for (const navItem of config.value.navigation as any[]) {
      if (!navItem.featureFlag) continue;
      const flagVal = flags[navItem.featureFlag];
      if (flagVal === false) {
        navItem.visible = false;
      } else if (flagVal === true && !navItem.visible) {
        // flag 打开 → 若导航之前因 flag 而不可见，则恢复可见（保留用户手动操作的简单策略）
        navItem.visible = true;
      }
    }
  },
  { deep: true }
);

function addCategory() {
  const cat: any = {
    slug: '',
    name: '新分类',
    nameKey: '',
    icon: '📦',
    image: '',
    visible: true,
    order: 0
  };
  config.value.categories.push(cat);
  cat.nameKey = generateLabelKeyAndWrite('cat', cat.name);
  cat.slug = `cat-${Date.now()}`;
}

function addLinkGroup() {
  const group: any = {
    key: `g_${Date.now()}`,
    title: '新分组',
    titleKey: '',
    visible: true,
    order: 0,
    links: []
  };
  config.value.footer.linkGroups.push(group);
  group.titleKey = generateLabelKeyAndWrite('footer', group.title);
}

function addLinkToGroup(group: any) {
  const link: any = {
    label: '新链接',
    labelKey: '',
    to: '/',
    visible: true
  };
  group.links.push(link);
  link.labelKey = generateLabelKeyAndWrite('footer.link', link.label);
}

const activeLocale = ref<string>('en');

watch(
  () => config.value.i18n?.defaultLocale,
  v => {
    // 默认语言必须始终在勾选清单内（已是后端/ C 端派生口径的前提）
    if (v && Array.isArray(config.value.i18n?.locales) && config.value.i18n.locales.length > 0) {
      if (!config.value.i18n.locales.includes(v)) config.value.i18n.locales.unshift(v);
      activeLocale.value = v;
    }
  },
  { immediate: true }
);

watch(
  () => config.value.i18n?.locales?.[0],
  v => {
    if (v && !activeLocale.value) activeLocale.value = v;
    if (v && !config.value.i18n?.locales?.includes(activeLocale.value)) {
      activeLocale.value = v;
    }
  }
);

function ensureTranslationsForLocale(locale: string) {
  if (!config.value.i18n.translations) {
    config.value.i18n.translations = {};
  }
  if (!config.value.i18n.translations[locale]) {
    config.value.i18n.translations[locale] = {};
  }
}

const currentTranslations = computed({
  get(): Record<string, string> {
    const locale = activeLocale.value;
    ensureTranslationsForLocale(locale);
    return config.value.i18n.translations[locale];
  },
  set() {}
});

const translationEntries = computed<Array<{ _idx: number; k: string; v: string }>>(() => {
  return Object.entries(currentTranslations.value).map(([k, v], idx) => ({ _idx: idx, k, v }));
});

function updateTranslationKey(idx: number, newKey: string) {
  const locale = activeLocale.value;
  ensureTranslationsForLocale(locale);
  const entries = Object.entries(config.value.i18n.translations[locale]);
  const target = entries[idx];
  if (!target) return;
  const [oldKey, oldVal] = target;
  if (oldKey === newKey) return;
  const { [oldKey]: _dropped, ...rest } = config.value.i18n.translations[locale];
  Object.assign(config.value.i18n.translations[locale], rest);
  config.value.i18n.translations[locale][newKey] = oldVal;
}

function updateTranslationVal(idx: number, newVal: string) {
  const locale = activeLocale.value;
  ensureTranslationsForLocale(locale);
  const entries = Object.entries(config.value.i18n.translations[locale]);
  const target = entries[idx];
  if (!target) return;
  const [k] = target;
  config.value.i18n.translations[locale][k] = newVal;
}

const newKey = ref('');
const newValue = ref('');

function addTranslation() {
  const k = newKey.value.trim();
  const v = newValue.value;
  if (!k) return;
  const locale = activeLocale.value;
  ensureTranslationsForLocale(locale);
  config.value.i18n.translations[locale][k] = v;
  newKey.value = '';
  newValue.value = '';
}

function removeTranslation(k: string) {
  const locale = activeLocale.value;
  if (config.value.i18n?.translations?.[locale]) {
    const { [k]: _dropped, ...rest } = config.value.i18n.translations[locale];
    Object.assign(config.value.i18n.translations[locale], rest);
  }
}
</script>

<template>
  <div class="property-panel h-full overflow-y-auto rounded bg-white p-4 shadow-sm dark:bg-dark">
    <template v-if="selectedElement">
      <div class="mb-4 flex items-center gap-2 border-b border-gray-100 border-solid pb-3 dark:border-gray-700">
        <SvgIcon icon="mdi:cursor-default-click" class="text-18px text-blue-600" />
        <span class="font-semibold">选中元素</span>
        <NButton size="tiny" quaternary type="error" class="ml-auto" @click="clearSelectedElement">
          <template #icon><SvgIcon icon="mdi:close" /></template>
        </NButton>
      </div>
      <div class="mb-4 flex flex-col gap-2 rounded bg-gray-50 p-2 text-xs dark:bg-gray-800">
        <div class="flex items-center gap-2">
          <span class="text-gray-500">标签:</span>
          <span class="font-mono font-medium">{{ selectedElement.tag }}</span>
          <span class="text-gray-400">·</span>
          <span class="font-mono">{{ selectedElement.rect.width }}×{{ selectedElement.rect.height }}</span>
        </div>
        <div v-if="selectedElement.id" class="flex items-center gap-2">
          <span class="text-gray-500">ID:</span>
          <span class="font-mono">#{{ selectedElement.id }}</span>
        </div>
        <div v-if="selectedElement.classes.length" class="flex items-start gap-2">
          <span class="text-gray-500 shrink-0">类:</span>
          <div class="flex flex-wrap gap-1">
            <span
              v-for="cls in selectedElement.classes"
              :key="cls"
              class="font-mono rounded bg-blue-100 px-1 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300"
            >
              .{{ cls }}
            </span>
          </div>
        </div>
        <div v-if="selectedElement.textContent" class="flex items-start gap-2">
          <span class="text-gray-500 shrink-0">文本:</span>
          <span class="flex-1 truncate" :title="selectedElement.textContent">{{ selectedElement.textContent }}</span>
        </div>
        <div class="flex items-start gap-2">
          <span class="text-gray-500 shrink-0">选择器:</span>
          <span class="flex-1 break-all font-mono text-[10px] leading-tight">{{ selectedElement.selector }}</span>
        </div>
      </div>
      <div
        class="rounded border border-dashed border-gray-200 border-solid p-3 text-xs text-gray-400 dark:border-gray-700"
      >
        <SvgIcon icon="mdi:information-outline" class="mr-1 text-14px" />
        元素选择后的操作功能规划中
      </div>
    </template>

    <template v-else-if="activeConfigKey">
      <div class="mb-4 flex items-center gap-2 border-b border-gray-100 border-solid pb-3 dark:border-gray-700">
        <SvgIcon icon="mdi:cog-outline" class="text-18px text-green-600" />
        <span class="font-semibold">{{ configLabel }}</span>
        <NButton v-permission="'site_config:manage'" size="tiny" type="primary" class="ml-auto" :loading="saving" @click="handleSaveSiteConfig">
          保存站点配置
        </NButton>
      </div>

      <!-- 0. 店铺设置 -->
      <div v-if="activeConfigKey === 'store'" class="flex flex-col gap-3">
        <ConfigCard title="店铺信息">
          <div class="flex flex-col gap-3">
            <div class="flex flex-col gap-1">
              <FieldLabel
                label="店铺名称"
                name="brand.name"
                type="string"
                range="≤ 50 字符"
                example="Forge"
                desc="店铺名称（品牌名），全局展示于页头/页脚及浏览器标题。"
              />
              <NInput v-model:value="config.brand.name" placeholder="请输入店铺名称" />
            </div>
            <div class="flex flex-col gap-1">
              <FieldLabel
                label="品牌标语"
                name="brand.tagline"
                type="string"
                range="≤ 80 字符"
                example="AI-Powered Pet Supplies"
                desc="品牌 Slogan；展示在前台页脚等位置。"
              />
              <NInput v-model:value="config.brand.tagline" placeholder="品牌标语" />
            </div>
            <div class="flex flex-col gap-1">
              <FieldLabel
                label="品牌文字颜色"
                name="brand.nameColor"
                type="string"
                range="hex 颜色"
                example="#0f172a"
                desc="品牌名称文字颜色。"
              />
              <NInput v-model:value="config.brand.nameColor" placeholder="#0f172a" />
            </div>
          </div>
        </ConfigCard>

        <ConfigCard title="品牌 Logo">
          <div class="flex flex-col gap-3">
            <div class="flex items-center justify-between gap-2">
              <FieldLabel
                label="Logo 类型"
                name="brand.logo.type"
                type="enum"
                range="text | image | svg"
                example="text"
                desc="text 用文字 Logo；image 使用上传图片；svg 使用内联 SVG。"
              />
              <NSelect
                v-model:value="config.brand.logo.type"
                size="small"
                style="width: 120px"
                :options="[
                  { label: '文字', value: 'text' },
                  { label: '图片', value: 'image' },
                  { label: 'SVG', value: 'svg' },
                ]"
              />
            </div>
            <template v-if="config.brand.logo.type === 'image'">
              <div class="flex flex-col gap-1">
                <FieldLabel
                  label="Logo 图片"
                  name="brand.logo.data"
                  type="image URL"
                  range="http(s):// 或上传"
                  example="https://cdn.example.com/logo.png"
                  desc="品牌 Logo 图片；上传或从资源库选择。"
                />
                <NButton size="small" @click="openResourcePicker({ target: 'brandLogo' })">
                  <template #icon><SvgIcon icon="mdi:upload" /></template>
                  上传 / 从资源库选择
                </NButton>
              </div>
              <div v-if="config.brand.logo.data" class="relative">
                <img
                  :src="config.brand.logo.data"
                  class="h-16 w-32 rounded border border-gray-200 object-contain dark:border-gray-700"
                  alt="Logo"
                />
                <NButton
                  size="tiny"
                  quaternary
                  type="error"
                  class="absolute right-1 top-1"
                  @click="config.brand.logo.data = ''"
                >
                  <template #icon><SvgIcon icon="mdi:close" /></template>
                </NButton>
              </div>
            </template>
            <template v-else-if="config.brand.logo.type === 'svg'">
              <div class="flex flex-col gap-1">
                <FieldLabel
                  label="SVG 内容"
                  name="brand.logo.data"
                  type="string"
                  range="内联 SVG 代码"
                  example="<svg>...</svg>"
                  desc="直接粘贴内联 SVG 代码。"
                />
                <NInput v-model:value="config.brand.logo.data" type="textarea" :rows="4" placeholder="<svg>...</svg>" />
              </div>
            </template>
          </div>
        </ConfigCard>

        <ConfigCard title="浏览器标签图标（Favicon）">
          <div class="flex flex-col gap-2">
            <FieldLabel
              label="浏览器标签图标"
              name="brand.favicon"
              type="image URL"
              range="http(s):// 或上传"
              example="https://cdn.example.com/favicon.ico"
              desc="C 端浏览器标签页显示的站点图标；建议 32x32 或 16x16 的 ico/png。留空使用默认图标。"
            />
            <NButton size="small" @click="openResourcePicker({ target: 'favicon' })">
              <template #icon><SvgIcon icon="mdi:upload" /></template>
              上传 / 从资源库选择
            </NButton>
            <div v-if="config.brand.favicon" class="flex items-center gap-2">
              <img
                :src="config.brand.favicon"
                class="h-8 w-8 rounded border border-gray-200 object-contain dark:border-gray-700"
                alt="Favicon"
              />
              <NButton size="tiny" quaternary type="error" @click="config.brand.favicon = ''">
                <template #icon><SvgIcon icon="mdi:close" /></template>
              </NButton>
            </div>
          </div>
        </ConfigCard>

        <ConfigCard title="货币与区域">
          <div class="flex flex-col gap-3">
            <div class="flex flex-col gap-1">
              <FieldLabel
                label="默认货币"
                name="currencies[0]"
                type="string (ISO 4217)"
                range="3 位大写字母代码"
                example="USD"
                desc="默认结算/展示货币；即货币列表的第一项。"
              />
              <NInput v-model:value="config.currencies[0]" placeholder="默认货币代码 (如 USD, CNY, EUR)" />
            </div>
            <div class="flex flex-col gap-1">
              <FieldLabel
                label="销售区域"
                name="regions[]"
                type="array<string>"
                range="两位大写国家/地区代码"
                example="['US','EU','CN']"
                desc="允许销售/配送的国家或地区代码列表。"
              />
              <div v-for="(region, idx) in config.regions" :key="idx" class="flex items-center gap-2">
                <ConfigCard content-padding="6px 10px" class="flex-1">
                  <NInput v-model:value="config.regions[idx]" size="small" placeholder="区域代码 (如 US, EU, CN)" />
                </ConfigCard>
                <NButton size="tiny" quaternary type="error" class="shrink-0" @click="config.regions.splice(idx, 1)">
                  <template #icon><SvgIcon icon="mdi:close" /></template>
                </NButton>
              </div>
              <NButton size="small" dashed @click="config.regions.push('')">
                <template #icon><SvgIcon icon="mdi:plus" /></template>
                添加区域
              </NButton>
            </div>
          </div>
        </ConfigCard>

        <ConfigCard title="信任标识">
          <div class="flex flex-col gap-3">
            <div class="flex items-center justify-between gap-2">
              <span class="text-sm text-gray-700 dark:text-gray-200">启用免邮（满额免运费）</span>
              <NSwitch v-model:value="config.trustBadges.freeShipping.enabled" />
            </div>
            <div
              class="flex items-center justify-between gap-2"
              :class="{ 'pointer-events-none opacity-40': !config.trustBadges.freeShipping.enabled }"
            >
              <span class="text-sm text-gray-600 dark:text-gray-300">免邮阈值（金额）</span>
              <NInputNumber v-model:value="config.trustBadges.freeShipping.threshold" size="small" :min="0" />
            </div>
            <div class="flex items-center justify-between gap-2">
              <span class="text-sm text-gray-700 dark:text-gray-200">启用退换货保障</span>
              <NSwitch v-model:value="config.trustBadges.returns.enabled" />
            </div>
            <div
              class="flex items-center justify-between gap-2"
              :class="{ 'pointer-events-none opacity-40': !config.trustBadges.returns.enabled }"
            >
              <span class="text-sm text-gray-600 dark:text-gray-300">退换货天数</span>
              <NInputNumber v-model:value="config.trustBadges.returns.days" size="small" :min="1" />
            </div>
            <div class="flex items-center justify-between gap-2">
              <span class="text-sm text-gray-700 dark:text-gray-200">启用安全结账标识</span>
              <NSwitch v-model:value="config.trustBadges.secureCheckout.enabled" />
            </div>
          </div>
        </ConfigCard>
      </div>

      <!-- 法务信息（组1 店铺基础）：CMS 法务页占位符的唯一数据源 -->
      <div v-else-if="activeConfigKey === 'legal'" class="flex flex-col gap-3">
        <div
          class="rounded border border-amber-300/60 bg-amber-50 px-3 py-2 text-xs leading-relaxed text-amber-700 dark:bg-amber-900/20 dark:text-amber-300"
        >
          这里的值会注入到 CMS 法务页正文的占位符中（<code v-pre>{{COMPANY_LEGAL_NAME}}</code> /
          <code v-pre>{{COMPANY_ADDRESS}}</code> / <code v-pre>{{PRIVACY_EMAIL}}</code> /
          <code v-pre>{{JURISDICTION}}</code> / <code v-pre>{{LAST_UPDATED}}</code> /
          <code v-pre>{{VAT_ID}}</code> / <code v-pre>{{RCS_NUMBER}}</code>）。 任一字段留空，引用它的页面（privacy /
          terms / cookies）即视为未就绪，不会对外展示。
        </div>

        <ConfigCard title="公司主体">
          <div class="flex flex-col gap-3">
            <div class="flex flex-col gap-1">
              <FieldLabel
                label="公司法定主体名"
                name="legal.companyLegalName"
                type="string"
                range="与营业执照完全一致"
                example="Forge Pet Supplies Co., Ltd."
                desc="德国 Impressum（§5 DDG）、法国 mentions légales 强制披露项。"
              />
              <NInput v-model:value="config.legal.companyLegalName" placeholder="如 XXXXXX有限公司" />
            </div>
            <div class="flex flex-col gap-1">
              <FieldLabel
                label="注册地址"
                name="legal.registeredAddress"
                type="string (textarea)"
                range="可送达地址，含国家"
                example="XX省XX市XX区XX路XX号（邮编 XXXXXX）"
                desc="必须是可实际投递的地址，不能只写邮箱或信箱。"
              />
              <NInput
                v-model:value="config.legal.registeredAddress"
                type="textarea"
                :autosize="{ minRows: 2, maxRows: 4 }"
                placeholder="注册地址"
              />
            </div>
            <div class="flex flex-col gap-1">
              <FieldLabel
                label="增值税号 (VAT ID)"
                name="legal.vatId"
                type="string"
                range="按注册国格式"
                example="DE123456789"
                desc="仅欧盟主体需要（德国 Impressum 要求）；无则留空。"
              />
              <NInput v-model:value="config.legal.vatId" placeholder="留空则不注入 VAT 号" />
            </div>
            <div class="flex flex-col gap-1">
              <FieldLabel
                label="RCS 号"
                name="legal.rcsNumber"
                type="string"
                range="按注册地格式"
                example="RCS Paris 123 456 789"
                desc="法国 mentions légales 要求；非法国主体留空。"
              />
              <NInput v-model:value="config.legal.rcsNumber" placeholder="留空则不注入 RCS 号" />
            </div>
          </div>
        </ConfigCard>

        <ConfigCard title="联系方式与管辖">
          <div class="flex flex-col gap-3">
            <div class="flex flex-col gap-1">
              <FieldLabel
                label="隐私联系邮箱"
                name="legal.privacyEmail"
                type="email"
                range="≤ 254 字符"
                example="privacy@yourdomain.com"
                desc="隐私政策中数据主体行使权利的收件邮箱（GDpr / CNIL 建议为专用别名）。"
              />
              <NInput v-model:value="config.legal.privacyEmail" placeholder="privacy@yourdomain.com" />
            </div>
            <div class="flex flex-col gap-1">
              <FieldLabel
                label="管辖法律"
                name="legal.jurisdiction"
                type="string"
                range="法律适用 + 管辖地"
                example="中华人民共和国法律；消费者住所地强制保护规定优先"
                desc="写入 terms 的适用法律条款；面向欧盟/中东消费者须保留当地强制保护优先。"
              />
              <NInput v-model:value="config.legal.jurisdiction" placeholder="如 中华人民共和国法律（消费者保护强制规定优先）" />
            </div>
          </div>
        </ConfigCard>

        <ConfigCard title="生效日期">
          <div class="flex flex-col gap-1">
            <FieldLabel
              label="法务页生效日期"
              name="legal.lastUpdated"
              type="string (YYYY-MM-DD)"
              range="YYYY-MM-DD，留空则不注入"
              example="2026-11-06"
              desc="渲染时按页面语言本地化：en → November 6, 2026；de → 6. November 2026；fr/ar → 6 novembre 2026；zh → 2026年11月6日。"
            />
            <NInput v-model:value="config.legal.lastUpdated" placeholder="2026-11-06" />
          </div>
        </ConfigCard>

        <ConfigCard title="按语言覆盖（可选）">
          <div class="flex flex-col gap-3">
            <div class="text-xs leading-relaxed text-gray-500 dark:text-gray-400">
              占位符落在语法内嵌位置时必须用该语言自己的写法，否则会渲染成病句（例：de 正文 “Es gilt das Recht von
              <code v-pre>{{JURISDICTION}}</code>”，填「中国」会变成 “Recht von 中国”）。此处只为选定语言覆盖以下字段，留空即回退上方全局值。
            </div>
            <div class="flex items-center gap-2">
              <NSelect v-model:value="legalOverrideLocale" :options="legalOverrideLocaleOptions" size="small" class="w-40" />
              <NButton size="small" secondary type="primary" @click="applySuggestedJurisdictions">填入推荐管辖写法</NButton>
            </div>
            <div class="flex flex-col gap-1">
              <span class="text-sm text-gray-600 dark:text-gray-300">管辖法律（该语言写法）</span>
              <NInput v-model:value="legalOverride.jurisdiction" placeholder="如 der Volksrepublik China" />
            </div>
            <div class="flex flex-col gap-1">
              <span class="text-sm text-gray-600 dark:text-gray-300">公司法定主体名</span>
              <NInput v-model:value="legalOverride.companyLegalName" placeholder="留空回退全局值" />
            </div>
            <div class="flex flex-col gap-1">
              <span class="text-sm text-gray-600 dark:text-gray-300">注册地址</span>
              <NInput v-model:value="legalOverride.registeredAddress" type="textarea" :autosize="{ minRows: 2, maxRows: 3 }" placeholder="留空回退全局值" />
            </div>
            <div class="flex flex-col gap-1">
              <span class="text-sm text-gray-600 dark:text-gray-300">隐私联系邮箱</span>
              <NInput v-model:value="legalOverride.privacyEmail" placeholder="留空回退全局值" />
            </div>
          </div>
        </ConfigCard>
      </div>

      <!-- 2. 主题配置 -->
      <div v-else-if="activeConfigKey === 'brand'" class="flex flex-col gap-3">
        <!-- 品牌预览卡片：Logo + 品牌名称/标语 -->
        <ConfigCard title="品牌预览">
          <div class="flex items-center gap-3">
            <div class="flex h-12 w-12 shrink-0 items-center justify-center overflow-hidden">
              <div
                v-if="config.brand.logo.type === 'image' && config.brand.logo.data"
                class="flex h-full w-full items-center justify-center"
                :style="{
                  backgroundImage: 'conic-gradient(#d4d4d4 25%, transparent 0 50%, #d4d4d4 0 75%, transparent 0)',
                  backgroundSize: '8px 8px'
                }"
              >
                <img :src="config.brand.logo.data" class="max-h-full max-w-full object-contain" alt="Logo" />
              </div>
              <div
                v-else-if="config.brand.logo.type === 'svg' && brandSvgPreview"
                class="flex h-full w-full items-center justify-center [&>svg]:h-6 [&>svg]:w-auto"
                v-html="brandSvgPreview"
              />
              <span
                v-else
                class="px-1 text-center text-sm font-semibold text-gray-700 dark:text-gray-200"
                :style="{ color: brandNameColor }"
              >
                {{ config.brand.name || 'Forge' }}
              </span>
            </div>
            <div class="min-w-0 flex-1">
              <div
                class="truncate text-sm font-semibold text-gray-800 dark:text-gray-100"
                :style="{ color: brandNameColor }"
              >
                {{ config.brand.name || 'Forge' }}
              </div>
              <div v-if="config.brand.tagline" class="truncate text-xs text-gray-500">{{ config.brand.tagline }}</div>
              <div v-else class="text-xs text-gray-400">品牌标语（未设置）</div>
            </div>
          </div>
        </ConfigCard>
        <FieldLabel
          label="品牌名称"
          name="name"
          type="string"
          range="≤ 50 字符"
          example="Forge"
          desc="品牌名称，显示在站点页头/页脚及浏览器标题。"
        />
        <NInput v-model:value="config.brand.name" placeholder="请输入品牌名称" />
        <FieldLabel
          label="品牌标语"
          name="tagline"
          type="string"
          range="≤ 120 字符"
          example="AI 驱动的宠物用品商店"
          desc="一句话品牌介绍（可留空），显示在页头副标题区域。"
        />
        <NInput v-model:value="config.brand.tagline" placeholder="一句话品牌介绍（可留空）" />
        <FieldLabel
          label="品牌文字颜色"
          name="brand.nameColor"
          type="color"
          range="auto | #hex"
          example="#18a058"
          desc="auto=跟随主题主色（主题变化时品牌文字颜色随之变化）；或选择自定义固定颜色。C 端品牌名称/文字 Logo 与预览一致。"
        />
        <div class="flex items-center gap-2">
          <NSelect
            v-model:value="brandNameColorMode"
            :options="[
              { label: '自动（跟随主题主色）', value: 'auto' },
              { label: '自定义颜色', value: 'custom' }
            ]"
            size="small"
            class="flex-1"
          />
          <NColorPicker
            v-if="brandNameColorMode === 'custom'"
            v-model:value="config.brand.nameColor"
            :show-alpha="false"
            :modes="['hex']"
            size="small"
            style="width: 180px"
          />
        </div>
        <FieldLabel
          label="Logo 类型"
          name="logo.type"
          type="enum"
          range="text | image | svg"
          example="text"
          desc="Logo 渲染方式：文字 / 图片 / 内联 SVG 代码。"
        />
        <NSelect
          v-model:value="config.brand.logo.type"
          :options="[
            { label: '文字 Logo', value: 'text' },
            { label: '图片 Logo', value: 'image' },
            { label: 'SVG 代码', value: 'svg' }
          ]"
          size="small"
        />
        <template v-if="config.brand.logo.type === 'text'">
          <FieldLabel
            label="Logo 文字"
            name="logo.data"
            type="string"
            range="≤ 30 字符"
            example="Forge"
            desc="显示在 Logo 位置的文字。"
          />
          <NInput v-model:value="config.brand.logo.data" placeholder="显示在 Logo 位置的文字" />
        </template>
        <template v-else-if="config.brand.logo.type === 'image'">
          <FieldLabel
            label="Logo 图片"
            name="logo.data"
            type="image URL"
            range="http(s):// 或 data:image"
            example="https://example.com/logo.png"
            desc="上传 Logo 图片，或手动输入图片 URL。"
          />
          <NButton size="small" @click="openResourcePicker({ target: 'brandLogo' })">
            <template #icon><SvgIcon icon="mdi:upload" /></template>
            上传 / 从资源库选择
          </NButton>
          <div
            v-if="config.brand.logo.data"
            class="flex items-center gap-2 rounded border border-gray-200 border-solid bg-gray-50 p-2"
          >
            <img :src="config.brand.logo.data" class="h-10 w-10 rounded object-cover" alt="Logo" />
            <span class="flex-1 truncate text-xs text-gray-500">{{ config.brand.logo.data }}</span>
            <NButton size="tiny" quaternary type="error" @click="config.brand.logo.data = ''">
              <template #icon><SvgIcon icon="mdi:close" /></template>
            </NButton>
          </div>
          <FieldLabel
            label="Logo 图片 URL"
            name="logo.data (URL)"
            type="string"
            range="http(s)://"
            example="https://example.com/logo.png"
            desc="或手动输入图片 URL。"
          />
          <NInput v-model:value="config.brand.logo.data" placeholder="https://example.com/logo.png" />
        </template>
        <template v-else-if="config.brand.logo.type === 'svg'">
          <FieldLabel
            label="Logo SVG 代码"
            name="logo.data"
            type="string (SVG)"
            range="合法 SVG 源码"
            example="<svg viewBox=&quot;0 0 100 100&quot;>...</svg>"
            desc="粘贴 SVG 源码，将过滤 script / on* 等注入后实时预览。"
          />
          <NInput
            v-model:value="config.brand.logo.data"
            type="textarea"
            :autosize="{ minRows: 8, maxRows: 16 }"
            placeholder="<svg xmlns=&quot;http://www.w3.org/2000/svg&quot; viewBox=&quot;0 0 100 100&quot;>...</svg>"
            class="font-mono text-[11px] leading-5"
          />
          <div
            class="flex flex-col gap-2 rounded border border-dashed border-gray-200 border-solid bg-gray-50 p-3 dark:border-gray-700 dark:bg-gray-800"
          >
            <div class="flex items-center justify-between">
              <span class="text-[11px] text-gray-400">实时预览（已过滤 script / on* 等注入）</span>
              <NButton
                v-if="config.brand.logo.data"
                size="tiny"
                quaternary
                type="error"
                @click="config.brand.logo.data = ''"
              >
                <template #icon><SvgIcon icon="mdi:close" /></template>
                清空
              </NButton>
            </div>
            <div
              v-if="brandSvgPreview"
              class="flex h-14 w-full items-center justify-center rounded border border-gray-200 border-solid bg-white p-2 dark:border-gray-700 dark:bg-dark"
            >
              <div class="h-full w-auto [&>svg]:h-full [&>svg]:w-auto [&>svg]:max-h-full" v-html="brandSvgPreview" />
            </div>
            <div
              v-else
              class="flex h-14 w-full items-center justify-center rounded border border-dashed border-gray-200 border-solid text-[11px] text-gray-400 dark:border-gray-700"
            >
              暂无 SVG 代码
            </div>
          </div>
        </template>
      </div>

      <!-- 2. 主题配置 -->
      <div v-else-if="activeConfigKey === 'theme'" class="flex flex-col gap-4">
        <FieldLabel
          label="主题预设"
          name="preset"
          type="enum"
          range="forge | apple | cloudflare | linear | vercel | stripe | notik | shopify"
          example="forge"
          desc="一键套用预置配色方案，点击后覆盖下方各色值。"
        />
        <div class="grid grid-cols-2 gap-2">
          <div
            v-for="(preset, presetKey) in THEME_PRESETS"
            :key="presetKey"
            class="cursor-pointer rounded-lg border-2 border-solid p-2 transition-all"
            :class="
              config.theme.preset === presetKey
                ? 'border-green-500 bg-green-50 dark:bg-green-900/20'
                : 'border-gray-200 hover:border-gray-300 dark:border-gray-700'
            "
            @click="applyThemePreset(presetKey as string)"
          >
            <div class="mb-1 flex items-center gap-1">
              <div
                v-for="(color, ci) in preset.swatch"
                :key="ci"
                class="h-4 w-4 rounded"
                :style="{ backgroundColor: color }"
              />
            </div>
            <div class="text-xs font-medium">{{ preset.label }}</div>
          </div>
        </div>
        <div class="border-t border-gray-100 border-solid pt-3 dark:border-gray-700" />
        <div class="flex flex-col gap-3">
          <FieldLabel
            label="主色"
            name="primaryColor"
            type="hex color"
            range="#000000 ~ #ffffff"
            example="#18a058"
            desc="主题主色，用于按钮/链接/选中态等核心交互元素。"
          />
          <div class="flex items-center gap-2">
            <NColorPicker
              :value="config.theme.primaryColor"
              size="small"
              @update:value="v => (config.theme.primaryColor = v)"
            />
            <NInput v-model:value="config.theme.primaryColor" size="small" style="flex: 1" />
          </div>
          <FieldLabel
            label="主色浅变体"
            name="primaryLight"
            type="hex color"
            range="#000000 ~ #ffffff"
            example="#36ad6a"
            desc="主色的浅色变体，用于 hover 状态 / 浅色背景。"
          />
          <div class="flex items-center gap-2">
            <NColorPicker
              :value="config.theme.primaryLight"
              size="small"
              @update:value="v => (config.theme.primaryLight = v)"
            />
            <NInput v-model:value="config.theme.primaryLight" size="small" style="flex: 1" />
          </div>
          <FieldLabel
            label="主色深变体"
            name="primaryDark"
            type="hex color"
            range="#000000 ~ #ffffff"
            example="#0c7a43"
            desc="主色的深色变体，用于 active 状态 / 强调文字。"
          />
          <div class="flex items-center gap-2">
            <NColorPicker
              :value="config.theme.primaryDark"
              size="small"
              @update:value="v => (config.theme.primaryDark = v)"
            />
            <NInput v-model:value="config.theme.primaryDark" size="small" style="flex: 1" />
          </div>
          <FieldLabel
            label="辅助色"
            name="secondaryColor"
            type="hex color"
            range="#000000 ~ #ffffff"
            example="#f0a020"
            desc="辅助色，用于次要按钮 / 标签 / 价格等。"
          />
          <div class="flex items-center gap-2">
            <NColorPicker
              :value="config.theme.secondaryColor"
              size="small"
              @update:value="v => (config.theme.secondaryColor = v)"
            />
            <NInput v-model:value="config.theme.secondaryColor" size="small" style="flex: 1" />
          </div>
          <FieldLabel
            label="强调色"
            name="accentColor"
            type="hex color"
            range="#000000 ~ #ffffff"
            example="#2080f0"
            desc="强调色，用于促销/提示/链接等需要突出的元素。"
          />
          <div class="flex items-center gap-2">
            <NColorPicker
              :value="config.theme.accentColor"
              size="small"
              @update:value="v => (config.theme.accentColor = v)"
            />
            <NInput v-model:value="config.theme.accentColor" size="small" style="flex: 1" />
          </div>
          <FieldLabel
            label="标题字体"
            name="fontHeading"
            type="string (font-family)"
            range="CSS font-family 值"
            example="Inter, sans-serif"
            desc="标题字体栈，可填 Google Fonts 字体名 + 兜底字体。"
          />
          <NInput v-model:value="config.theme.fontHeading" placeholder="如 Inter, sans-serif" />
          <FieldLabel
            label="正文字体"
            name="fontBody"
            type="string (font-family)"
            range="CSS font-family 值"
            example="Inter, sans-serif"
            desc="正文字体栈，可填 Google Fonts 字体名 + 兜底字体。"
          />
          <NInput v-model:value="config.theme.fontBody" placeholder="如 Inter, sans-serif" />

          <div
            class="mt-1 rounded border border-dashed border-gray-200 border-solid p-2 text-[11px] leading-relaxed text-gray-400 dark:border-gray-700"
          >
            📐 富文本排版：作用于 CMS 内容页、商品详情富文本、DIY 富文本块（共用
            <code>.prose-forge</code>
            ）。三项留空即用主站基准 17px / 1.75 / 68ch。
          </div>
          <FieldLabel
            label="正文字号"
            name="contentStyle.fontSize"
            type="string (css length)"
            range="12px ~ 22px"
            example="17px"
            desc="正文基准字号，需带单位。留空 = 17px。"
          />
          <NInput
            v-model:value="config.theme.contentStyle.fontSize"
            placeholder="留空 = 17px"
            size="small"
          />
          <FieldLabel
            label="正文行高"
            name="contentStyle.lineHeight"
            type="string (number)"
            range="1.4 ~ 2.0"
            example="1.75"
            desc="正文行高倍数，不带单位。留空 = 1.75。"
          />
          <NInput
            v-model:value="config.theme.contentStyle.lineHeight"
            placeholder="留空 = 1.75"
            size="small"
          />
          <FieldLabel
            label="阅读行宽"
            name="contentStyle.measure"
            type="string (css length)"
            range="52ch ~ 88ch"
            example="68ch"
            desc="正文最大行宽，需带单位（ch / rem / px）。留空 = 68ch。"
          />
          <NInput
            v-model:value="config.theme.contentStyle.measure"
            placeholder="留空 = 68ch"
            size="small"
          />
        </div>
      </div>

      <!-- 3. 导航配置（新版：可折叠卡片 + feature flag 联动 + 快捷预设） -->
      <div v-else-if="activeConfigKey === 'navigation'" class="flex flex-col gap-3">
        <!-- 快捷预设按钮 -->
        <div
          class="flex flex-wrap items-center gap-1 rounded border border-dashed border-gray-200 border-solid bg-gray-50 p-2 dark:border-gray-700 dark:bg-gray-800"
        >
          <span class="mr-1 text-[11px] text-gray-400">快捷添加：</span>
          <NButton
            v-for="preset in NAV_PRESETS"
            :key="preset.to"
            size="tiny"
            quaternary
            type="primary"
            @click="addNavPreset(preset)"
          >
            {{ preset.label }}
          </NButton>
        </div>

        <!-- 公共前缀置顶：导航项 i18n key 统一以 nav. 开头，下方只需填后缀 -->
        <div
          class="rounded border border-dashed border-gray-200 border-solid p-2 text-[11px] leading-relaxed text-gray-400 dark:border-gray-700"
        >
          🔑 公共前缀：导航翻译 key 统一以
          <b>nav.</b>
          开头，下方每个导航项的「翻译 Key 后缀」只需填写后半段，保存时自动拼接（如
          <code>myPets</code>
          →
          <code>nav.myPets</code>
          ）。
        </div>

        <template v-if="config.navigation.length === 0">
          <div
            class="rounded border border-dashed border-gray-200 border-solid p-6 text-center text-sm text-gray-400 dark:border-gray-700"
          >
            暂无导航项，点击下方按钮添加或使用上方快捷预设
          </div>
        </template>

        <VueDraggable
          v-model="config.navigation"
          handle=".nav-drag-handle"
          :animation="150"
          class="flex flex-col gap-2"
        >
          <ConfigCard
            v-for="(navItem, idx) in config.navigation"
            :key="navItem.key || idx"
            class="transition-all"
            :class="navItem.visible ? '' : 'opacity-60'"
          >
            <template #header>
              <SvgIcon
                icon="mdi:drag-vertical"
                class="nav-drag-handle cursor-grab shrink-0 text-gray-400 hover:text-gray-600"
              />
              <NSwitch v-model:value="navItem.visible" size="small" class="shrink-0" />
              <NInput
                v-model:value="navItem.label"
                size="small"
                placeholder="导航名称（例如：我的宠物）"
                style="flex: 1; min-width: 0"
                @update:value="v => onNavLabelChanged(idx, v)"
              />
              <NButton
                size="tiny"
                quaternary
                class="shrink-0"
                :title="navItem._open ? '收起' : '展开更多'"
                @click="navItem._open = !navItem._open"
              >
                <template #icon>
                  <SvgIcon :icon="navItem._open ? 'mdi:chevron-up' : 'mdi:chevron-down'" />
                </template>
              </NButton>
              <NButton size="tiny" quaternary type="error" class="shrink-0" @click="config.navigation.splice(idx, 1)">
                <template #icon><SvgIcon icon="mdi:close" /></template>
              </NButton>
            </template>

            <!-- 展开的详细配置：单列 -->
            <div v-if="navItem._open !== false" class="flex flex-col gap-3">
              <div class="flex flex-col gap-1">
                <FieldLabel
                  label="跳转路径"
                  name="to"
                  type="string"
                  range="站内路径，/ 开头"
                  example="/products"
                  desc="导航项点击跳转的站内路由路径。"
                />
                <NSelect
                  v-model:value="navItem.to"
                  filterable
                  allow-input
                  :options="PATH_OPTIONS"
                  size="small"
                  placeholder="选择或输入路径"
                />
              </div>
              <div class="flex flex-col gap-1">
                <FieldLabel
                  label="翻译 Key 后缀"
                  name="labelKey"
                  type="string"
                  range="自动拼接 nav. 前缀"
                  example="myPets"
                  desc="导航 i18n key 统一以 nav. 开头（公共前缀已置顶展示），此处只填后缀，保存时自动拼接为 nav.myPets；留空则按名称自动生成。"
                />
                <div class="flex items-center gap-1">
                  <NTag
                    size="small"
                    type="info"
                    :bordered="false"
                    class="shrink-0"
                    title="导航 i18n key 公共前缀，自动拼接"
                  >
                    nav.
                  </NTag>
                  <NInput
                    :value="navKeySuffix(navItem.labelKey)"
                    size="small"
                    placeholder="如 myPets（留空将自动生成）"
                    @update:value="v => onNavLabelKeyChanged(idx, navItem.labelKey, v)"
                  />
                </div>
              </div>
              <div class="flex flex-col gap-1">
                <FieldLabel
                  label="联动功能开关"
                  name="featureFlag"
                  type="string (flag key)"
                  range="功能开关 key 或留空"
                  example="show_ai_chat"
                  desc="关联功能开关：开关关闭时自动隐藏该导航项；留空表示不联动。"
                />
                <NSelect
                  v-model:value="navItem.featureFlag"
                  :options="FLAG_OPTIONS"
                  allow-input
                  clearable
                  size="small"
                  placeholder="不联动（默认显示）"
                />
              </div>
            </div>
          </ConfigCard>
        </VueDraggable>

        <NButton size="small" dashed @click="addNavItem">
          <template #icon><SvgIcon icon="mdi:plus" /></template>
          手动添加导航项
        </NButton>

        <div
          class="rounded border border-dashed border-gray-200 border-solid p-2 text-[11px] leading-relaxed text-gray-400 dark:border-gray-700"
        >
          💡 提示：翻译 key 自动拼接 nav. 前缀；修改「名称」将自动生成唯一后缀并回填 zh/en 翻译；关联 feature flag
          后，开关关闭会自动隐藏此导航项。
        </div>
      </div>

      <!-- 4. 分类配置 -->
      <div v-else-if="activeConfigKey === 'categories'" class="flex flex-col gap-3">
        <VueDraggable
          v-model="config.categories"
          handle=".cat-drag-handle"
          :animation="150"
          class="flex flex-col gap-3"
        >
          <ConfigCard v-for="(cat, idx) in config.categories" :key="cat.slug || idx">
            <template #header>
              <SvgIcon
                icon="mdi:drag-vertical"
                class="cat-drag-handle cursor-grab shrink-0 text-gray-400 hover:text-gray-600"
              />
              <NSwitch v-model:value="cat.visible" size="small" class="shrink-0" />
              <NInput
                v-model:value="cat.name"
                size="small"
                placeholder="分类名称"
                style="flex: 1; min-width: 0"
                @update:value="v => onCategoryNameChanged(idx, v)"
              />
              <NButton size="tiny" quaternary type="error" class="shrink-0" @click="config.categories.splice(idx, 1)">
                <template #icon><SvgIcon icon="mdi:close" /></template>
              </NButton>
            </template>

            <!-- 第二行：图片/图标 + 字段 -->
            <div class="flex items-start gap-3">
              <div class="flex w-16 shrink-0 flex-col items-center gap-1">
                <div
                  v-if="!cat.image"
                  class="flex h-16 w-16 cursor-pointer items-center justify-center rounded border border-dashed border-gray-300 border-solid text-xs text-gray-400 hover:border-gray-400 dark:border-gray-600"
                  @click="openResourcePicker({ target: 'categoryImage', index: Number(idx) })"
                >
                  <SvgIcon icon="mdi:upload" />
                </div>
                <div v-else class="relative h-16 w-16 shrink-0">
                  <img :src="cat.image" class="h-16 w-16 rounded object-cover" alt="分类图" />
                  <NButton
                    size="tiny"
                    quaternary
                    type="error"
                    class="absolute -right-1 -top-1 !p-0 !h-4 !w-4"
                    @click="cat.image = ''"
                  >
                    <template #icon><SvgIcon icon="mdi:close" class="text-10px" /></template>
                  </NButton>
                </div>
                <NInput
                  v-model:value="cat.icon"
                  size="small"
                  placeholder="📦"
                  style="width: 56px"
                  class="shrink-0 !text-center"
                />
              </div>
              <div class="flex min-w-0 flex-1 flex-col gap-2">
                <div class="flex flex-col gap-1">
                  <FieldLabel
                    label="分类图片"
                    name="image"
                    type="image URL"
                    range="http(s):// 或上传"
                    example="https://cdn.example.com/cat-food.png"
                    desc="分类卡片展示图；未上传时可用 Emoji 图标替代。"
                  />
                  <NInput v-model:value="cat.image" size="small" placeholder="分类图 URL（可选）" />
                </div>
                <div class="flex flex-col gap-1">
                  <FieldLabel
                    label="翻译 Key"
                    name="nameKey"
                    type="string (i18n key)"
                    range="点分命名，留空自动生成"
                    example="cat.food"
                    desc="分类名称的 i18n 翻译 key；修改名称时自动生成并回填翻译。"
                  />
                  <div class="flex items-center gap-1">
                    <NTag
                      size="small"
                      type="info"
                      :bordered="false"
                      class="shrink-0"
                      title="分类 i18n key 公共前缀，自动拼接"
                    >
                      cat.
                    </NTag>
                    <NInput
                      :value="catKeySuffix(cat.nameKey)"
                      size="small"
                      placeholder="如 food（留空自动生成）"
                      @update:value="v => onCategoryNameKeyChanged(idx, cat.nameKey, v)"
                    />
                  </div>
                </div>
                <div class="flex flex-col gap-1">
                  <FieldLabel
                    label="路径片段"
                    name="slug"
                    type="string"
                    range="小写字母/数字/中划线"
                    example="cat-food"
                    desc="URL 路径片段，用于分类路由与商品过滤参数。"
                  />
                  <NInput v-model:value="cat.slug" size="small" placeholder="路径片段 slug" />
                </div>
              </div>
            </div>
          </ConfigCard>
        </VueDraggable>
        <NButton size="small" dashed @click="addCategory">
          <template #icon><SvgIcon icon="mdi:plus" /></template>
          添加分类
        </NButton>
      </div>

      <!-- 5. 页脚链接配置 -->
      <div v-else-if="activeConfigKey === 'footer'" class="flex flex-col gap-4">
        <ConfigCard title="基本信息">
          <div class="flex flex-col gap-3">
            <div class="flex flex-col gap-1">
              <FieldLabel
                label="版权文案"
                name="copyright"
                type="string"
                range="≤ 200 字符"
                example="© 2026 Forge. 版权所有。"
                desc="页脚底部版权文案。"
              />
              <NInput v-model:value="config.footer.copyright" placeholder="© 2026 Forge. 版权所有。" />
            </div>
            <div class="flex items-center justify-between">
              <FieldLabel
                label="邮件订阅"
                name="newsletter"
                type="boolean"
                range="true | false"
                example="true"
                desc="是否在页脚显示 Newsletter 订阅输入框。"
              />
              <NSwitch v-model:value="config.footer.newsletter" />
            </div>
          </div>
        </ConfigCard>

        <ConfigCard title="社交媒体">
          <div class="flex flex-col gap-2">
            <FieldLabel
              label="平台开关与链接"
              name="social"
              type="object[]"
              range="facebook / x / instagram / youtube / tiktok / linkedin / pinterest"
              desc="开启后，C 端页脚将显示对应平台图标，点击跳转到所填 URL（需以 http(s):// 开头）。"
            />
            <div
              v-for="(item, sIdx) in config.footer.social || []"
              :key="item.platform || sIdx"
              class="flex items-center gap-2 rounded border border-gray-200 border-solid bg-white px-2 py-1.5 dark:border-gray-700 dark:bg-dark"
            >
              <span class="w-20 shrink-0 text-xs font-medium capitalize text-gray-600 dark:text-gray-300">
                {{ item.platform }}
              </span>
              <NSwitch v-model:value="item.enabled" size="small" class="shrink-0" />
              <NInput
                v-model:value="item.url"
                size="small"
                placeholder="https://facebook.com/yourpage"
                style="flex: 1; min-width: 0"
              />
            </div>
          </div>
        </ConfigCard>

        <div class="flex items-center justify-between">
          <label class="text-xs font-medium text-gray-500">链接分组</label>
          <NButton size="small" dashed @click="addLinkGroup">
            <template #icon><SvgIcon icon="mdi:plus" /></template>
            添加分组
          </NButton>
        </div>

        <VueDraggable
          v-model="config.footer.linkGroups"
          handle=".group-drag-handle"
          :animation="150"
          class="flex flex-col gap-3"
        >
          <ConfigCard v-for="(group, gIdx) in config.footer.linkGroups" :key="group.key || gIdx">
            <template #header>
              <SvgIcon
                icon="mdi:drag-vertical"
                class="group-drag-handle cursor-grab shrink-0 text-gray-400 hover:text-gray-600"
              />
              <NSwitch v-model:value="group.visible" size="small" class="shrink-0" />
              <NInput
                v-model:value="group.title"
                size="small"
                placeholder="分组标题"
                style="flex: 1; min-width: 0"
                @update:value="v => onGroupTitleChanged(gIdx, v)"
              />
              <NButton
                size="tiny"
                quaternary
                type="error"
                class="shrink-0"
                @click="config.footer.linkGroups.splice(gIdx, 1)"
              >
                <template #icon><SvgIcon icon="mdi:close" /></template>
              </NButton>
            </template>

            <div class="flex flex-col gap-3">
              <!-- 分组 i18n key：单独一行 -->
              <div class="flex flex-col gap-1">
                <FieldLabel
                  label="分组翻译 Key 后缀"
                  name="titleKey"
                  type="string"
                  range="自动拼接 footer. 前缀"
                  example="support"
                  desc="分组标题翻译 key 统一以 footer. 开头，此处只填后缀，保存时自动拼接为 footer.support；留空则按标题自动生成。"
                />
                <div class="flex items-center gap-1">
                  <NTag
                    size="small"
                    type="info"
                    :bordered="false"
                    class="shrink-0"
                    title="页脚分组 i18n key 公共前缀，自动拼接"
                  >
                    footer.
                  </NTag>
                  <NInput
                    :value="footerKeySuffix(group.titleKey)"
                    size="small"
                    placeholder="如 support（留空自动生成）"
                    @update:value="v => onGroupTitleKeyChanged(gIdx, group.titleKey, v)"
                  />
                </div>
              </div>

              <div class="flex flex-col gap-2">
                <div
                  v-for="(link, lIdx) in group.links"
                  :key="lIdx"
                  class="rounded border border-gray-200 border-solid bg-white dark:border-gray-700 dark:bg-dark"
                >
                  <!-- 第一行：开关 + 链接文字 + 删除 -->
                  <div
                    class="flex items-center gap-2 border-b border-gray-100 border-solid px-2 py-1.5 dark:border-gray-700"
                  >
                    <NSwitch v-model:value="link.visible" size="small" class="shrink-0" />
                    <NInput
                      v-model:value="link.label"
                      size="small"
                      placeholder="链接文字"
                      style="flex: 1; min-width: 0"
                      @update:value="v => onLinkLabelChanged(gIdx, lIdx, v)"
                    />
                    <NButton size="tiny" quaternary type="error" class="shrink-0" @click="group.links.splice(lIdx, 1)">
                      <template #icon><SvgIcon icon="mdi:close" /></template>
                    </NButton>
                  </div>
                  <!-- 第二行：i18n key + 跳转路径（单列） -->
                  <div class="flex flex-col gap-2 p-2">
                    <div class="flex flex-col gap-1">
                      <FieldLabel
                        label="翻译 Key 后缀"
                        name="labelKey"
                        type="string"
                        range="自动拼接 footer. 前缀"
                        example="faqs"
                        desc="链接翻译 key 统一以 footer. 开头，此处只填后缀，保存时自动拼接为 footer.faqs；留空则按链接文字自动生成。"
                      />
                      <div class="flex items-center gap-1">
                        <NTag
                          size="small"
                          type="info"
                          :bordered="false"
                          class="shrink-0"
                          title="页脚链接 i18n key 公共前缀，自动拼接"
                        >
                          footer.
                        </NTag>
                        <NInput
                          :value="footerKeySuffix(link.labelKey)"
                          size="small"
                          placeholder="如 faqs（留空自动生成）"
                          @update:value="v => onLinkLabelKeyChanged(gIdx, lIdx, link.labelKey, v)"
                        />
                      </div>
                    </div>
                    <div class="flex flex-col gap-1">
                      <FieldLabel
                        label="跳转路径"
                        name="to"
                        type="string"
                        range="站内路径，/ 开头"
                        example="/faqs"
                        desc="链接点击跳转路径。"
                      />
                      <NInput v-model:value="link.to" size="small" placeholder="/path" />
                    </div>
                  </div>
                </div>
                <NButton size="tiny" dashed @click="addLinkToGroup(group)">
                  <template #icon><SvgIcon icon="mdi:plus" /></template>
                  添加链接
                </NButton>
              </div>
            </div>
          </ConfigCard>
        </VueDraggable>
      </div>

      <!-- 6. 首页 Hero / 轮播配置 -->
      <div v-else-if="activeConfigKey === 'homeHero'" class="flex flex-col gap-4">
        <ConfigCard title="展示模式">
          <div class="flex items-center justify-between">
            <FieldLabel
              label="轮播模式"
              name="useCarousel"
              type="boolean"
              range="true | false"
              example="false"
              desc="开启后使用轮播模式（多图自动播放），关闭则为单张 Hero 大图。"
            />
            <NSwitch v-model:value="config.homeHero.useCarousel" />
          </div>
        </ConfigCard>

        <template v-if="!config.homeHero.useCarousel">
          <FieldLabel
            label="Hero 主标题"
            name="hero.title"
            type="string"
            range="≤ 60 字符"
            example="Smart Shopping for Your Pet"
            desc="Hero 大标题文案。"
          />
          <NInput v-model:value="config.homeHero.hero.title" placeholder="Hero 大标题" />
          <div class="flex flex-col gap-1">
            <FieldLabel
              label="主标题翻译 Key 后缀"
              name="hero.titleKey"
              type="string"
              range="自动拼接 hero. 前缀"
              example="title"
              desc="Hero 文案 i18n key 统一以 hero. 开头，此处只填后缀，保存时自动拼接为 hero.title。"
            />
            <div class="flex items-center gap-1">
              <NTag
                size="small"
                type="info"
                :bordered="false"
                class="shrink-0"
                title="Hero i18n key 公共前缀，自动拼接"
              >
                hero.
              </NTag>
              <NInput
                :value="heroKeySuffix(config.homeHero.hero.titleKey)"
                size="small"
                placeholder="如 title（留空自动生成）"
                @update:value="v => onHeroTextKeyChanged('titleKey', config.homeHero.hero.titleKey, v)"
              />
            </div>
          </div>
          <FieldLabel
            label="Hero 副标题"
            name="hero.subtitle"
            type="string"
            range="≤ 120 字符"
            example="AI-powered product recommendations..."
            desc="Hero 副标题描述文案。"
          />
          <NInput v-model:value="config.homeHero.hero.subtitle" placeholder="描述文字" />
          <div class="flex flex-col gap-1">
            <FieldLabel
              label="副标题翻译 Key 后缀"
              name="hero.subtitleKey"
              type="string"
              range="自动拼接 hero. 前缀"
              example="subtitle"
              desc="Hero 副标题 i18n key 统一以 hero. 开头，此处只填后缀，保存时自动拼接为 hero.subtitle。"
            />
            <div class="flex items-center gap-1">
              <NTag
                size="small"
                type="info"
                :bordered="false"
                class="shrink-0"
                title="Hero i18n key 公共前缀，自动拼接"
              >
                hero.
              </NTag>
              <NInput
                :value="heroKeySuffix(config.homeHero.hero.subtitleKey)"
                size="small"
                placeholder="如 subtitle（留空自动生成）"
                @update:value="v => onHeroTextKeyChanged('subtitleKey', config.homeHero.hero.subtitleKey, v)"
              />
            </div>
          </div>

          <div class="border-t border-gray-100 border-solid pt-3 dark:border-gray-700" />
          <FieldLabel
            label="主按钮文字"
            name="hero.cta1Label"
            type="string"
            range="≤ 20 字符"
            example="Shop Now"
            desc="主按钮 CTA1 的文字。"
          />
          <NInput v-model:value="config.homeHero.hero.cta1Label" size="small" placeholder="按钮文字" />
          <div class="flex flex-col gap-1">
            <FieldLabel
              label="主按钮翻译 Key 后缀"
              name="hero.cta1LabelKey"
              type="string"
              range="自动拼接 hero. 前缀"
              example="cta1Label"
              desc="主按钮文案 i18n key 统一以 hero. 开头，此处只填后缀，保存时自动拼接为 hero.cta1Label。"
            />
            <div class="flex items-center gap-1">
              <NTag
                size="small"
                type="info"
                :bordered="false"
                class="shrink-0"
                title="Hero i18n key 公共前缀，自动拼接"
              >
                hero.
              </NTag>
              <NInput
                :value="heroKeySuffix(config.homeHero.hero.cta1LabelKey)"
                size="small"
                placeholder="如 cta1Label（留空自动生成）"
                @update:value="v => onHeroTextKeyChanged('cta1LabelKey', config.homeHero.hero.cta1LabelKey, v)"
              />
            </div>
          </div>
          <FieldLabel
            label="主按钮跳转路径"
            name="hero.cta1To"
            type="string"
            range="/ 开头"
            example="/products"
            desc="主按钮 CTA1 的跳转路径。"
          />
          <NInput v-model:value="config.homeHero.hero.cta1To" size="small" placeholder="/path" />
          <FieldLabel
            label="次按钮文字"
            name="hero.cta2Label"
            type="string"
            range="≤ 20 字符"
            example="Add Your Pet"
            desc="次按钮 CTA2 的文字。"
          />
          <NInput v-model:value="config.homeHero.hero.cta2Label" size="small" placeholder="按钮文字" />
          <div class="flex flex-col gap-1">
            <FieldLabel
              label="次按钮翻译 Key 后缀"
              name="hero.cta2LabelKey"
              type="string"
              range="自动拼接 hero. 前缀"
              example="cta2Label"
              desc="次按钮文案 i18n key 统一以 hero. 开头，此处只填后缀，保存时自动拼接为 hero.cta2Label。"
            />
            <div class="flex items-center gap-1">
              <NTag
                size="small"
                type="info"
                :bordered="false"
                class="shrink-0"
                title="Hero i18n key 公共前缀，自动拼接"
              >
                hero.
              </NTag>
              <NInput
                :value="heroKeySuffix(config.homeHero.hero.cta2LabelKey)"
                size="small"
                placeholder="如 cta2Label（留空自动生成）"
                @update:value="v => onHeroTextKeyChanged('cta2LabelKey', config.homeHero.hero.cta2LabelKey, v)"
              />
            </div>
          </div>
          <FieldLabel
            label="次按钮跳转路径"
            name="hero.cta2To"
            type="string"
            range="/ 开头"
            example="/pets"
            desc="次按钮 CTA2 的跳转路径。"
          />
          <NInput v-model:value="config.homeHero.hero.cta2To" size="small" placeholder="/path" />

          <div class="border-t border-gray-100 border-solid pt-3 dark:border-gray-700" />
          <FieldLabel
            label="Hero 背景图"
            name="hero.backgroundImage"
            type="image URL"
            range="http(s):// 或上传"
            example="https://cdn.example.com/hero.png"
            desc="Hero 背景图；留空使用默认渐变背景。"
          />
          <NButton size="small" @click="openResourcePicker({ target: 'heroBg' })">
            <template #icon><SvgIcon icon="mdi:upload" /></template>
            上传 / 从资源库选择
          </NButton>
          <div v-if="config.homeHero.hero.backgroundImage" class="relative">
            <img :src="config.homeHero.hero.backgroundImage" class="h-24 w-full rounded object-cover" alt="背景图" />
            <NButton
              size="tiny"
              quaternary
              type="error"
              class="absolute right-1 top-1"
              @click="config.homeHero.hero.backgroundImage = ''"
            >
              <template #icon><SvgIcon icon="mdi:close" /></template>
            </NButton>
          </div>
        </template>

        <template v-else>
          <ConfigCard title="轮播设置">
            <div class="flex flex-col gap-3">
              <div class="flex items-center justify-between">
                <FieldLabel
                  label="自动轮播"
                  name="carousel.autoplay"
                  type="boolean"
                  range="true | false"
                  example="true"
                  desc="是否自动轮播。"
                />
                <NSwitch v-model:value="config.homeHero.carousel.autoplay" size="small" />
              </div>
              <div class="flex flex-col gap-1">
                <FieldLabel
                  label="轮播间隔"
                  name="carousel.interval"
                  type="number (ms)"
                  range="≥ 500，步进 500"
                  example="4000"
                  desc="自动轮播间隔（毫秒）。"
                />
                <NInputNumber
                  v-model:value="config.homeHero.carousel.interval"
                  :min="500"
                  :step="500"
                  size="small"
                  style="width: 120px"
                />
              </div>
            </div>
          </ConfigCard>

          <FieldLabel
            label="轮播图片列表"
            name="carousel.images[]"
            type="array<{url,alt,link,title}>"
            range="url 必填"
            example="url: https://.../banner.png"
            desc="轮播图片列表：每张图可配置标题、Alt 文本与跳转链接。"
          />
          <VueDraggable
            v-model="config.homeHero.carousel.images"
            handle=".carousel-drag-handle"
            :animation="150"
            class="flex flex-col gap-3"
          >
            <ConfigCard v-for="(img, iIdx) in config.homeHero.carousel.images" :key="iIdx">
              <div class="flex items-start gap-3">
                <div class="flex w-6 shrink-0 items-center justify-center self-center">
                  <SvgIcon
                    icon="mdi:drag-vertical"
                    class="carousel-drag-handle cursor-grab text-gray-400 hover:text-gray-600"
                  />
                </div>
                <div class="w-24 shrink-0">
                  <div
                    v-if="!img.url"
                    class="flex h-16 w-24 cursor-pointer items-center justify-center rounded border border-dashed border-gray-300 border-solid text-xs text-gray-400 hover:border-gray-400 dark:border-gray-600"
                    @click="openResourcePicker({ target: 'carouselImage', index: Number(iIdx) })"
                  >
                    <SvgIcon icon="mdi:upload" />
                  </div>
                  <div v-else class="relative">
                    <img :src="img.url" class="h-16 w-24 rounded object-cover" alt="轮播图" />
                    <div
                      class="absolute inset-0 flex cursor-pointer items-center justify-center rounded bg-black/30 opacity-0 transition-opacity hover:opacity-100"
                      @click="openResourcePicker({ target: 'carouselImage', index: Number(iIdx) })"
                    >
                      <span class="text-xs text-white">更换图片</span>
                    </div>
                  </div>
                </div>
                <div class="flex min-w-0 flex-1 flex-col gap-2">
                  <FieldLabel
                    label="图片标题"
                    name="title"
                    type="string"
                    range="≤ 40 字符"
                    example="夏日促销"
                    desc="轮播图标题（部分主题展示在图片上）。"
                  />
                  <NInput v-model:value="img.title" size="small" placeholder="标题" />
                  <FieldLabel
                    label="Alt 文本"
                    name="alt"
                    type="string"
                    range="≤ 100 字符"
                    example="宠物食品促销横幅"
                    desc="图片 Alt 文本，用于无障碍与 SEO。"
                  />
                  <NInput v-model:value="img.alt" size="small" placeholder="Alt 文本" />
                  <FieldLabel
                    label="跳转链接"
                    name="link"
                    type="string"
                    range="站内路径 / 开头"
                    example="/products"
                    desc="点击轮播图跳转路径。"
                  />
                  <NInput v-model:value="img.link" size="small" placeholder="跳转链接（如 /products）" />
                </div>
                <NButton
                  size="tiny"
                  quaternary
                  type="error"
                  class="shrink-0"
                  @click="config.homeHero.carousel.images.splice(iIdx, 1)"
                >
                  <template #icon><SvgIcon icon="mdi:close" /></template>
                </NButton>
              </div>
            </ConfigCard>
          </VueDraggable>

          <NButton
            size="small"
            dashed
            style="width: 100%"
            @click="openResourcePicker({ target: 'carouselImageNew' }, true)"
          >
            <template #icon><SvgIcon icon="mdi:plus" /></template>
            添加轮播图片
          </NButton>
        </template>
      </div>

      <!-- 7. SEO 配置 -->
      <div v-else-if="activeConfigKey === 'seo'" class="flex flex-col gap-3">
        <FieldLabel
          label="标题模板"
          name="seo.titleTemplate"
          type="string"
          range="含 %s 占位符，≤ 80 字符"
          example="%s | Forge"
          desc="页面标题模板：%s 会被替换为当前页面标题。"
        />
        <NInput v-model:value="config.seo.titleTemplate" placeholder="%s | Forge" />
        <FieldLabel
          label="首页标题"
          name="seo.homeTitle"
          type="string"
          range="≤ 60 字符"
          example="Forge 宠物商城 - AI 驱动"
          desc="首页浏览器标题。"
        />
        <NInput v-model:value="config.seo.homeTitle" placeholder="首页 SEO 标题" />
        <FieldLabel
          label="页面描述"
          name="seo.description"
          type="string"
          range="≤ 150 字符"
          example="AI 驱动的宠物用品商城"
          desc="首页 Meta 描述，展示在搜索结果摘要。"
        />
        <NInput v-model:value="config.seo.description" type="textarea" placeholder="页面描述（150字以内）" :rows="4" />
        <FieldLabel
          label="关键词"
          name="seo.metaKeywords"
          type="string"
          range="英文逗号分隔，≤ 20 个"
          example="宠物,宠物食品,AI商城"
          desc="首页 Meta 关键词。"
        />
        <NInput v-model:value="config.seo.metaKeywords" placeholder="关键词, 用逗号分隔" />
      </div>

      <!-- 8. i18n 多语言配置 -->
      <div v-else-if="activeConfigKey === 'i18n'" class="flex flex-col gap-4">
        <ConfigCard title="语言设置">
          <div class="flex flex-col gap-3">
            <div class="flex items-start justify-between gap-3">
              <div class="flex min-w-0 flex-col gap-0.5">
                <span class="text-xs font-medium text-gray-600 dark:text-gray-300">多语言总闸</span>
                <span class="text-xs leading-relaxed text-gray-400">
                  关闭后站点只保留默认语言（单语模式）：C 端访问其他语言前缀统一 302 到默认语言，前台隐藏语言切换器，
                  CMS 内容仅可录入默认语言。勾选的语言会保留但不生效。
                </span>
              </div>
              <NSwitch v-model:value="i18nEnabled" size="small" class="shrink-0" />
            </div>
            <div class="flex flex-col gap-1">
              <FieldLabel
                label="默认语言"
                name="i18n.defaultLocale"
                type="enum"
                range="已勾选语言之一"
                example="en"
                desc="站点主语言；也是单语模式下的唯一语言、内容接口回退链的兜底语言。"
              />
              <NSelect v-model:value="config.i18n.defaultLocale" :options="defaultLocaleOptions" size="small" />
            </div>
            <div class="flex flex-col gap-1">
              <FieldLabel
                label="启用语言"
                name="i18n.locales[]"
                type="array<enum>"
                range="至少 1 个"
                example="['zh-CN','en-US']"
                desc="逐语言开关；下方下拉框切换编辑各语言翻译。总闸关闭时全部不生效。"
              />
              <NSelect
                v-model:value="config.i18n.locales"
                :options="localeOptions"
                multiple
                size="small"
                :disabled="!i18nEnabled"
              />
            </div>
            <div class="rounded bg-gray-50 px-3 py-2 text-xs text-gray-500 dark:bg-gray-800 dark:text-gray-400">
              当前生效语言：{{ effectiveLocaleLabels }}{{ i18nEnabled ? '' : '（总闸已关闭，仅默认语言）' }}
            </div>
          </div>
        </ConfigCard>

        <template v-if="config.i18n.locales.length === 0">
          <div
            class="rounded border border-dashed border-gray-200 border-solid p-6 text-center text-sm text-gray-400 dark:border-gray-700"
          >
            请先在上方选择启用语言
          </div>
        </template>
        <template v-else>
          <div class="flex items-center gap-2">
            <label class="shrink-0 text-xs font-medium text-gray-500">编辑语言</label>
            <NSelect v-model:value="activeLocale" :options="localeTabsOptions" size="small" style="flex: 1" />
          </div>

          <div class="flex max-h-96 flex-col gap-2 overflow-y-auto">
            <ConfigCard v-for="entry in translationEntries" :key="entry._idx" content-padding="8px 12px">
              <div class="flex items-center gap-2">
                <NInput
                  :value="entry.k"
                  size="small"
                  class="font-mono"
                  placeholder="Key"
                  @update:value="v => updateTranslationKey(entry._idx, v)"
                />
                <NInput
                  :value="entry.v"
                  size="small"
                  placeholder="翻译值"
                  @update:value="v => updateTranslationVal(entry._idx, v)"
                />
                <NButton size="tiny" quaternary type="error" class="shrink-0" @click="removeTranslation(entry.k)">
                  <template #icon><SvgIcon icon="mdi:close" /></template>
                </NButton>
              </div>
            </ConfigCard>
            <div
              v-if="Object.keys(currentTranslations).length === 0"
              class="rounded border border-dashed border-gray-200 border-solid p-6 text-center text-xs text-gray-400 dark:border-gray-700"
            >
              暂无翻译条目，使用下方添加
            </div>
          </div>

          <div class="flex items-center gap-2">
            <NInput
              v-model:value="newKey"
              size="small"
              placeholder="新的 key (如 nav.home)"
              style="flex: 1; min-width: 0"
            />
            <NInput v-model:value="newValue" size="small" placeholder="翻译值" style="flex: 1; min-width: 0" />
            <NButton size="small" type="primary" class="shrink-0" @click="addTranslation">添加</NButton>
          </div>
        </template>
      </div>

      <!-- 9. 功能开关 -->
      <div v-else-if="activeConfigKey === 'featureFlags'" class="flex flex-col gap-3">
        <FieldLabel
          label="内置功能开关"
          name="featureFlags.<key>"
          type="boolean"
          range="true | false"
          example="show_ai_chat: true"
          desc="内置功能开关；关闭后对应功能在前台隐藏。导航项可通过 featureFlag 关联联动显隐。"
        />
        <ConfigCard v-for="(label, key) in FLAG_LABELS" :key="key" content-padding="8px 12px">
          <div class="flex items-center justify-between gap-2">
            <span class="text-sm text-gray-700 dark:text-gray-200">{{ label }}</span>
            <NSwitch v-model:value="config.featureFlags[key]" />
          </div>
        </ConfigCard>
        <FieldLabel
          label="自定义功能开关"
          name="featureFlags.<自定义key>"
          type="boolean"
          range="小写字母/数字/下划线"
          example="enable_loyalty"
          desc="自定义功能开关；输入 key 后添加，供前台按 key 判断。"
        />
        <ConfigCard v-for="(val, key) in customFlags" :key="key" content-padding="8px 12px">
          <div class="flex items-center justify-between gap-2">
            <span class="font-mono text-xs text-gray-600 dark:text-gray-300">{{ key }}</span>
            <div class="flex items-center gap-2">
              <NSwitch v-model:value="config.featureFlags[key]" />
              <NButton size="tiny" quaternary type="error" @click="deleteCustomFlag(key)">
                <template #icon><SvgIcon icon="mdi:close" /></template>
              </NButton>
            </div>
          </div>
        </ConfigCard>
        <div class="flex items-center gap-2 pt-1">
          <NInput
            v-model:value="newFlagKey"
            size="small"
            placeholder="自定义开关 key (如 enable_xxx)"
            style="flex: 1; min-width: 0"
          />
          <NButton size="small" class="shrink-0" @click="addFlag">添加</NButton>
        </div>
      </div>

      <!-- 商品规则 -->
      <div v-else-if="activeConfigKey === 'productRules'" class="flex flex-col gap-3">
        <FieldLabel
          label="商品规则"
          name="productAudit.<field> / products.default_sort"
          type="boolean | string"
          range="见各字段说明"
          example="{ enabled: false, default_sort: 'default' }"
          desc="商品经营规则：审核开关控制新商品是否需管理员审核后可见；默认排序控制前台商品列表排序档。"
        />
        <ConfigCard title="商品审核" content-padding="12px">
          <div class="flex items-center justify-between gap-2">
            <span class="text-sm text-gray-700 dark:text-gray-200">新商品需审核后上架</span>
            <NSwitch v-model:value="config.productAudit.enabled" />
          </div>
        </ConfigCard>
        <ConfigCard title="商品排序" content-padding="12px">
          <div class="flex flex-col gap-2">
            <span class="text-sm text-gray-700 dark:text-gray-200">前台商品列表默认排序</span>
            <NSelect v-model:value="config.products.default_sort" size="small" :options="PRODUCT_SORT_OPTIONS" />
          </div>
        </ConfigCard>
      </div>

      <!-- 订单设置 -->
      <div v-else-if="activeConfigKey === 'orderSettings'" class="flex flex-col gap-3">
        <FieldLabel
          label="订单设置"
          name="orderSettings.<field>"
          type="boolean | number | string"
          range="见各字段说明"
          example="{ autoReview: false, maxItemsPerOrder: 10 }"
          desc="订单流程相关配置；autoReview 开启后订单自动确认，无需人工审核。"
        />
        <ConfigCard title="订单基础设置" content-padding="12px">
          <div class="flex items-center justify-between gap-2">
            <span class="text-sm text-gray-700 dark:text-gray-200">自动确认订单（免人工审核）</span>
            <NSwitch v-model:value="config.orderSettings.autoReview" />
          </div>
          <div class="mt-2 flex items-center justify-between gap-2">
            <span class="text-sm text-gray-600 dark:text-gray-300">单笔订单商品上限</span>
            <NInputNumber v-model:value="config.orderSettings.maxItemsPerOrder" size="small" :min="1" />
          </div>
          <div class="mt-2 flex items-center justify-between gap-2">
            <span class="text-sm text-gray-600 dark:text-gray-300">订单号前缀</span>
            <NInput v-model:value="config.orderSettings.orderPrefix" size="small" placeholder="PAI" />
          </div>
          <div class="mt-2 flex items-center justify-between gap-2">
            <span class="text-sm text-gray-600 dark:text-gray-300">订单有效时长（小时）</span>
            <NInputNumber v-model:value="config.orderSettings.expiryHours" size="small" :min="1" />
          </div>
        </ConfigCard>
      </div>

      <!-- 购物信息（组3 经营规则） -->
      <div v-else-if="activeConfigKey === 'shoppingInfo'" class="flex flex-col gap-3">
        <FieldLabel
          label="购物信息"
          name="shoppingInfo.<field>"
          type="boolean | number | string[]"
          range="见各字段说明"
          example="{ delivery: { enabled: true, handlingDays: 2 }, importFee: { enabled: false }, paymentMethods: { enabled: true } }"
          desc="C 端商品详情页展示的购物信息：预计送达、进口费、可接受的付款方式。"
        />
        <ConfigCard title="预计送达" content-padding="12px">
          <div class="flex items-center justify-between gap-2">
            <span class="text-sm text-gray-700 dark:text-gray-200">展示预计送达信息</span>
            <NSwitch v-model:value="config.shoppingInfo.delivery.enabled" />
          </div>
          <div class="mt-2 flex items-center justify-between gap-2">
            <span class="text-sm text-gray-600 dark:text-gray-300">处理天数（handling）</span>
            <NInputNumber v-model:value="config.shoppingInfo.delivery.handlingDays" size="small" :min="0" />
          </div>
          <div class="mt-2 flex items-center justify-between gap-2">
            <span class="text-sm text-gray-600 dark:text-gray-300">运输最小天数</span>
            <NInputNumber v-model:value="config.shoppingInfo.delivery.transitMinDays" size="small" :min="0" />
          </div>
          <div class="mt-2 flex items-center justify-between gap-2">
            <span class="text-sm text-gray-600 dark:text-gray-300">运输最大天数</span>
            <NInputNumber v-model:value="config.shoppingInfo.delivery.transitMaxDays" size="small" :min="0" />
          </div>
        </ConfigCard>
        <ConfigCard title="进口费" content-padding="12px">
          <div class="flex items-center justify-between gap-2">
            <span class="text-sm text-gray-700 dark:text-gray-200">展示进口费信息</span>
            <NSwitch v-model:value="config.shoppingInfo.importFee.enabled" />
          </div>
          <div v-if="config.shoppingInfo.importFee.enabled" class="mt-2 flex items-center justify-between gap-2">
            <span class="text-sm text-gray-600 dark:text-gray-300">进口费金额（USD）</span>
            <NInputNumber v-model:value="config.shoppingInfo.importFee.amount" size="small" :min="0" />
          </div>
          <div v-if="config.shoppingInfo.importFee.enabled" class="mt-2 flex items-center justify-between gap-2">
            <span class="text-sm text-gray-600 dark:text-gray-300">进口费说明</span>
            <NInput v-model:value="config.shoppingInfo.importFee.label" size="small" placeholder="Import fees included" />
          </div>
        </ConfigCard>
        <ConfigCard title="付款方式" content-padding="12px">
          <div class="flex items-center justify-between gap-2">
            <span class="text-sm text-gray-700 dark:text-gray-200">展示付款方式</span>
            <NSwitch v-model:value="config.shoppingInfo.paymentMethods.enabled" />
          </div>
          <p class="mt-2 text-xs leading-5 text-gray-500 dark:text-gray-400">
            标签随「支付通道」联动，只展示已启用且凭证可用的通道对应付款方式（卡 / PayPal / Apple Pay / Google Pay），无需在此手工勾选。
          </p>
        </ConfigCard>
      </div>

      <!-- 12. 图片水印 -->
      <div v-else-if="activeConfigKey === 'products'" class="flex flex-col gap-3">
        <FieldLabel
          label="商品默认排序"
          name="products.default_sort"
          type="string"
          range="default | sales | newest | price_asc | price_desc"
          example="default"
          desc="C 端商品列表默认排序档；default 为综合排序（人工权重 sort_order 优先 → 销量 → 上架时间）。"
        />
        <ConfigCard content-padding="8px 12px">
          <div class="flex flex-col gap-2">
            <span class="text-sm text-gray-700 dark:text-gray-200">前台商品列表默认排序</span>
            <NSelect v-model:value="config.products.default_sort" size="small" :options="PRODUCT_SORT_OPTIONS" />
          </div>
        </ConfigCard>
      </div>

      <!-- 11. 货币配置 -->

      <div v-else-if="activeConfigKey === 'currencies'" class="flex flex-col gap-2">
        <FieldLabel
          label="结算货币"
          name="currencies[]"
          type="array<string (ISO 4217)>"
          range="3 位大写字母代码"
          example="['CNY','USD']"
          desc="启用的结算货币列表；第一个为默认展示货币。"
        />
        <div v-for="(cur, idx) in config.currencies" :key="idx" class="flex items-center gap-2">
          <ConfigCard content-padding="6px 10px" class="flex-1">
            <NInput v-model:value="config.currencies[idx]" size="small" placeholder="货币代码 (如 USD, CNY, EUR)" />
          </ConfigCard>
          <NButton size="tiny" quaternary type="error" class="shrink-0" @click="config.currencies.splice(idx, 1)">
            <template #icon><SvgIcon icon="mdi:close" /></template>
          </NButton>
        </div>
        <NButton size="small" dashed @click="config.currencies.push('')">
          <template #icon><SvgIcon icon="mdi:plus" /></template>
          添加货币
        </NButton>
      </div>

      <!-- 12. 图片水印 -->
      <div v-else-if="activeConfigKey === 'watermark'" class="flex flex-col gap-3">
        <FieldLabel
          label="启用图片水印"
          name="watermark.enabled"
          type="boolean"
          range="true | false"
          example="true"
          desc="开启后，admin 上传的图片资源自动叠加品牌角标水印；SVG 类型不加水印。关闭不影响已生成图片。"
        />
        <ConfigCard content-padding="8px 12px">
          <div class="flex items-center justify-between gap-2">
            <span class="text-sm text-gray-700 dark:text-gray-200">上传图片自动叠加水印</span>
            <NSwitch v-model:value="config.watermark.enabled" />
          </div>
        </ConfigCard>
        <FieldLabel
          label="水印 Logo"
          name="watermark.logoUrl"
          type="string (资源 URL)"
          example="/minio/forge/site/xxx/resources/logo.png"
          desc="从资源库选择一张透明 PNG 作为水印源；保存时自动登记资源引用。"
        />
        <ConfigCard content-padding="8px 12px">
          <div class="flex flex-col gap-2">
            <div class="flex items-center gap-2">
              <img
                v-if="config.watermark.logoUrl"
                :src="config.watermark.logoUrl"
                alt="水印预览"
                class="h-10 w-10 shrink-0 rounded border border-gray-200 object-contain dark:border-gray-700"
              />
              <span v-else class="text-xs text-gray-400">未选择水印 Logo（启用状态下需配置）</span>
              <NButton size="small" class="ml-auto shrink-0" @click="openResourcePicker({ target: 'watermarkLogo' })">
                选择 Logo
              </NButton>
              <NButton
                v-if="config.watermark.logoUrl"
                size="tiny"
                quaternary
                type="error"
                class="shrink-0"
                @click="config.watermark.logoUrl = ''; config.watermark.logoResourceId = ''"
              >
                <template #icon><SvgIcon icon="mdi:close" /></template>
              </NButton>
            </div>
            <span class="text-xs text-gray-400">建议使用透明背景 PNG，将按等比例缩放叠加。</span>
          </div>
        </ConfigCard>
        <FieldLabel
          label="水印位置"
          name="watermark.position"
          type="string"
          range="top-left | top-right | bottom-left | bottom-right"
          example="bottom-right"
          desc="Logo 叠加在图片的哪个角落。"
        />
        <ConfigCard content-padding="8px 12px">
          <NSelect
            v-model:value="config.watermark.position"
            size="small"
            :options="[
              { label: '左上', value: 'top-left' },
              { label: '右上', value: 'top-right' },
              { label: '左下', value: 'bottom-left' },
              { label: '右下', value: 'bottom-right' }
            ]"
          />
        </ConfigCard>
        <FieldLabel
          label="水印透明度"
          name="watermark.opacity"
          type="number"
          range="0 ~ 1"
          example="0.35"
          desc="Logo 透明度；0 为完全透明（不可见），1 为完全不透明。"
        />
        <ConfigCard content-padding="8px 12px">
          <NSlider
            v-model:value="config.watermark.opacity"
            :min="0"
            :max="1"
            :step="0.05"
            :format-tooltip="(v: number) => v.toFixed(2)"
          />
        </ConfigCard>
        <FieldLabel
          label="最大面积占比"
          name="watermark.maxAreaRatio"
          type="number"
          range="0 ~ 1"
          example="0.05"
          desc="Logo 相对原图的最大面积比例（默认 5%），防止水印过大影响图片观感。"
        />
        <ConfigCard content-padding="8px 12px">
          <NSlider
            v-model:value="config.watermark.maxAreaRatio"
            :min="0.01"
            :max="0.2"
            :step="0.01"
            :format-tooltip="(v: number) => `${Math.round(v * 100)}%`"
          />
        </ConfigCard>
      </div>
    </template>

    <div v-else class="flex h-full flex-col items-center justify-center gap-3 text-gray-400">
      <SvgIcon icon="mdi:cog-outline" class="text-48px" />
      <span class="text-sm">请从左侧选择一个配置项</span>
    </div>

    <ResourcePickerModal
      :show="picker.show"
      :multiple="picker.multiple"
      type="image"
      :title="picker.multiple ? '添加轮播图片' : '选择图片'"
      upload-directory="site-config"
      @update:show="v => (picker.show = v)"
      @confirm="onResourcePicked"
    />
  </div>
</template>
