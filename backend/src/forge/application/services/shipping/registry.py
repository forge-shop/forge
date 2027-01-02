"""物流渠道注册表与适配器自动发现。

可插拔的实现要点
---------------
新增服务商（AfterShip / TrackingMore / 承运商直连）只需要：

1. 在 ``shipping/providers/`` 下新增一个模块，声明继承 ``ShippingProvider`` 的类；
2. 在该模块里创建实例并赋给 ``PROVIDER``（或直接暴露实例）；
3. Admin 后台建档、填凭证、启用。

**不需要**改本文件、不需要改中心清单、不需要改 ``api/`` 任何代码。

自动发现用 ``pkgutil.iter_modules`` + 模块属性遍历，而不是依赖"导入即注册"的
副作用：后者在模块已被 ``sys.modules`` 缓存时（例如测试重置注册表后再构建）
不会重新执行模块体，导致 provider 静默消失。
"""

from __future__ import annotations

import importlib
import logging
import pkgutil
from collections.abc import Iterable

from forge.api.errors import APIError, ErrorCode
from forge.application.services.shipping.contracts import ProviderSpec, ShippingProvider

logger = logging.getLogger(__name__)


class ShippingProviderRegistry:
    """按 ``code`` 索引的进程内注册表（幂等，可重复注册同一实现）。"""

    def __init__(self) -> None:
        self._providers: dict[str, ShippingProvider] = {}

    def register(self, provider: ShippingProvider) -> None:
        code = (provider.code or "").strip().lower()
        if not code:
            raise ValueError("ShippingProvider.code must not be empty.")
        provider.code = code
        if code in self._providers and type(self._providers[code]) is not type(provider):
            logger.warning("Shipping provider '%s' overridden by %s", code, type(provider).__name__)
        self._providers[code] = provider

    def is_registered(self, code: str) -> bool:
        return (code or "").strip().lower() in self._providers

    def try_get(self, code: str) -> ShippingProvider | None:
        return self._providers.get((code or "").strip().lower())

    def get(self, code: str) -> ShippingProvider:
        provider = self.try_get(code)
        if provider is None:
            raise APIError(
                ErrorCode.VALIDATION_ERROR,
                message=f"Unknown shipping provider: {code}",
            )
        return provider

    def available(self) -> list[str]:
        return [spec.code for spec in self.all_specs()]

    def all_specs(self) -> list[ProviderSpec]:
        """按 ``spec.order``、再按 code 排序（Admin 展示顺序）。"""

        return sorted(
            (p.spec for p in self._providers.values()),
            key=lambda s: (s.order, s.code),
        )

    def all(self) -> list[ShippingProvider]:
        return sorted(self._providers.values(), key=lambda p: (p.spec.order, p.code))

    def by_capability(self, capability: str) -> list[ShippingProvider]:
        """返回声明了该能力且已实现的适配器（顺序同 ``all()``）。"""

        return [p for p in self.all() if p.capabilities.has(capability)]


_registry: ShippingProviderRegistry | None = None


def _iter_candidate_providers(module: object) -> Iterable[ShippingProvider]:
    """从适配器模块中提取 provider 实例：优先 ``PROVIDER`` / ``PROVIDERS`` 约定。"""

    explicit = getattr(module, "PROVIDERS", None)
    if isinstance(explicit, (list, tuple)):
        for item in explicit:
            if isinstance(item, ShippingProvider):
                yield item
        return
    single = getattr(module, "PROVIDER", None)
    if isinstance(single, ShippingProvider):
        yield single
        return
    # 兜底：遍历模块属性，实例优先，其次是无参可构造的子类
    for _name, obj in vars(module).items():
        if isinstance(obj, ShippingProvider):
            yield obj
        elif isinstance(obj, type) and issubclass(obj, ShippingProvider) and obj is not ShippingProvider:
            try:
                yield obj()
            except TypeError:
                logger.debug("Skip non-instantiable shipping provider class %s", obj.__name__)


def _discover(registry: ShippingProviderRegistry) -> None:
    from forge.application.services.shipping import providers as providers_pkg

    for module_info in pkgutil.iter_modules(providers_pkg.__path__):
        if module_info.name.startswith("_"):
            continue
        module = importlib.import_module(f"{providers_pkg.__name__}.{module_info.name}")
        for provider in _iter_candidate_providers(module):
            registry.register(provider)


def get_shipping_registry() -> ShippingProviderRegistry:
    """构建并缓存注册表（首次调用时自动发现所有适配器）。"""

    global _registry
    if _registry is None:
        registry = ShippingProviderRegistry()
        # 先暴露，避免适配器模块在导入期调用 register_provider 时递归构建
        _registry = registry
        _discover(registry)
    return _registry


def register_provider(provider: ShippingProvider) -> None:
    """适配器模块可主动注册（与自动发现等价，两者都幂等）。"""

    get_shipping_registry().register(provider)


def reset_shipping_registry() -> None:
    """清空缓存（测试用）。"""

    global _registry
    _registry = None
