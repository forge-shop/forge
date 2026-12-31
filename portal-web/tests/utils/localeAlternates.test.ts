import { describe, it, expect } from "vitest";
import {
  buildLocaleAlternates,
  normalizeLocaleCodes,
  toAbsoluteUrl,
} from "~/utils/localeAlternates";

const ORIGIN = "https://shop.example.com";

/** 模拟 @nuxtjs/i18n strategy: 'prefix' —— 所有语言都带前缀 */
const pathFor = (current: string) => (code: string) => `/${code}${current}`;

describe("normalizeLocaleCodes", () => {
  it("转小写、去空白、去重、剔除空值", () => {
    expect(normalizeLocaleCodes([" EN ", "zh", "Zh", "", null as any, "ar"])).toEqual([
      "en",
      "zh",
      "ar",
    ]);
  });

  it("空输入返回空数组", () => {
    expect(normalizeLocaleCodes(undefined)).toEqual([]);
    expect(normalizeLocaleCodes([])).toEqual([]);
  });
});

describe("toAbsoluteUrl", () => {
  it("origin 结尾斜杠不会产生双斜杠", () => {
    expect(toAbsoluteUrl(`${ORIGIN}/`, "/en/products")).toBe(`${ORIGIN}/en/products`);
  });

  it("path 缺少前导斜杠时补齐", () => {
    expect(toAbsoluteUrl(ORIGIN, "en/products")).toBe(`${ORIGIN}/en/products`);
  });

  it("根路径补 /", () => {
    expect(toAbsoluteUrl(ORIGIN, "/")).toBe(`${ORIGIN}/`);
    expect(toAbsoluteUrl(ORIGIN, "")).toBe(`${ORIGIN}/`);
  });
});

describe("buildLocaleAlternates", () => {
  it("多语站点：每个生效语言一条 + x-default 指向默认语言", () => {
    const links = buildLocaleAlternates({
      active: ["en", "zh", "ar"],
      defaultLocale: "en",
      origin: ORIGIN,
      pathFor: pathFor("/products/dog-food"),
    });

    expect(links).toEqual([
      { rel: "alternate", hreflang: "en", href: `${ORIGIN}/en/products/dog-food` },
      { rel: "alternate", hreflang: "zh", href: `${ORIGIN}/zh/products/dog-food` },
      { rel: "alternate", hreflang: "ar", href: `${ORIGIN}/ar/products/dog-food` },
      { rel: "alternate", hreflang: "x-default", href: `${ORIGIN}/en/products/dog-food` },
    ]);
  });

  it("单语站点不输出任何 hreflang", () => {
    const links = buildLocaleAlternates({
      active: ["en"],
      defaultLocale: "en",
      origin: ORIGIN,
      pathFor: pathFor("/products"),
    });
    expect(links).toEqual([]);
  });

  it("未生效语言不出现（只按 active 裁剪）", () => {
    const links = buildLocaleAlternates({
      active: ["en", "de"],
      defaultLocale: "en",
      origin: ORIGIN,
      pathFor: pathFor("/products"),
    });
    const codes = links.map((item) => item.hreflang);
    expect(codes).toEqual(["en", "de", "x-default"]);
    expect(codes).not.toContain("zh");
    expect(codes).not.toContain("ar");
  });

  it("pathFor 返回空的语言被跳过", () => {
    const links = buildLocaleAlternates({
      active: ["en", "zh"],
      defaultLocale: "en",
      origin: ORIGIN,
      pathFor: (code) => (code === "zh" ? null : `/en/products`),
    });
    expect(links.map((item) => item.hreflang)).toEqual(["en", "x-default"]);
  });

  it("默认语言不在生效集合时不输出 x-default", () => {
    const links = buildLocaleAlternates({
      active: ["zh", "de"],
      defaultLocale: "en",
      origin: ORIGIN,
      pathFor: (code) => `/${code}/products`,
    });
    expect(links.map((item) => item.hreflang)).toEqual(["zh", "de"]);
  });

  it("多语言解析到同一 URL 时只保留一条", () => {
    const links = buildLocaleAlternates({
      active: ["en", "zh"],
      defaultLocale: "en",
      origin: ORIGIN,
      pathFor: () => "/products",
    });
    expect(links).toEqual([
      { rel: "alternate", hreflang: "en", href: `${ORIGIN}/products` },
      { rel: "alternate", hreflang: "x-default", href: `${ORIGIN}/products` },
    ]);
  });

  it("origin 缺失时返回空数组，不输出相对地址", () => {
    const links = buildLocaleAlternates({
      active: ["en", "zh"],
      defaultLocale: "en",
      origin: "  ",
      pathFor: (code) => `/${code}/products`,
    });
    expect(links).toEqual([]);
  });

  it("语言码大小写混写时归一化后不重复", () => {
    const links = buildLocaleAlternates({
      active: ["EN", "en ", "zh"],
      defaultLocale: "EN",
      origin: ORIGIN,
      pathFor: (code) => `/${code}/products`,
    });
    expect(links.map((item) => item.hreflang)).toEqual(["en", "zh", "x-default"]);
  });
});
