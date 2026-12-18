"""支付渠道字段规格（Channel Spec）与规格注册表。

Why this module
---------------
渠道「可后台配置的字段」「已配置判定条件」「展示顺序」原先写死在
``payment_config_service`` 里（``STRIPE_SPEC`` / ``PAYPAL_SPEC`` / ``MOCK_SPEC``
+ ``CHANNEL_ORDER``）。新增一个支付渠道要同时改适配器和配置服务，且顺序靠手写
元组维护，容易漏。

这里把规格抽成独立契约：

- ``CredentialField`` / ``ChannelSpec``：纯数据，不依赖 DB 与 HTTP；
- 每个适配器在自己的模块里声明 ``spec``（字段、必填项、文档链接、展示顺序）；
- ``ChannelSpecRegistry`` 从通道注册表聚合 spec，Admin 配置页、启停校验、
  凭证保存校验全部走 registry，新增渠道只写一个适配器文件即可。

依赖方向：``payment_spec`` -> (lazy) ``payment_gateway``，反向不成立。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from forge.api.errors import APIError, ErrorCode

# 未声明 order 的渠道排在此值之后（按名称排序）
DEFAULT_SPEC_ORDER = 100


@dataclass(frozen=True)
class CredentialField:
    """一个可后台配置的渠道字段。"""

    key: str
    label: str
    type: str = "text"  # text | secret | select
    required: bool = False
    placeholder: str = ""
    options: tuple[dict[str, str], ...] = ()
    help_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "type": self.type,
            "required": self.required,
            "placeholder": self.placeholder,
            "options": [dict(o) for o in self.options],
            "help_text": self.help_text,
        }


@dataclass(frozen=True)
class ChannelSpec:
    """渠道元信息 + 可配置字段。

    ``order`` 决定 Admin 卡片顺序（数值小的在前），同一渠道只应声明一次。
    """

    channel: str
    name: str
    description: str
    fields: tuple[CredentialField, ...] = ()
    # 判断「已配置」所必需的字段（DB 或 env 任一来源具备即可）
    configured_when: tuple[str, ...] = ()
    docs_url: str = ""
    order: int = DEFAULT_SPEC_ORDER

    @property
    def secret_keys(self) -> tuple[str, ...]:
        return tuple(f.key for f in self.fields if f.type == "secret")

    @property
    def plain_keys(self) -> tuple[str, ...]:
        return tuple(f.key for f in self.fields if f.type != "secret")

    def field(self, key: str) -> CredentialField | None:
        for f in self.fields:
            if f.key == key:
                return f
        return None


class ChannelSpecRegistry:
    """按渠道名索引的 spec 注册表（进程内、幂等）。"""

    def __init__(self) -> None:
        self._specs: dict[str, ChannelSpec] = {}

    def register(self, spec: ChannelSpec) -> None:
        self._specs[spec.channel.lower()] = spec

    def get(self, channel: str) -> ChannelSpec | None:
        return self._specs.get(channel.strip().lower())

    def require(self, channel: str) -> ChannelSpec:
        name = channel.strip().lower()
        spec = self._specs.get(name)
        if spec is None:
            raise APIError(ErrorCode.VALIDATION_ERROR, message=f"Unknown payment channel: {name}")
        return spec

    def is_registered(self, channel: str) -> bool:
        return channel.strip().lower() in self._specs

    def all(self) -> list[ChannelSpec]:
        """按 order、再按渠道名排序的规格列表（Admin 展示顺序）。"""
        return sorted(self._specs.values(), key=lambda s: (s.order, s.channel))

    def channels(self) -> list[str]:
        return [s.channel for s in self.all()]


_spec_registry: ChannelSpecRegistry | None = None


def _fallback_spec(channel: str) -> ChannelSpec:
    """通道未声明 spec 时的兜底：仅暴露可启停，不暴露任何凭证字段。"""
    return ChannelSpec(channel=channel, name=channel, description="")


def get_spec_registry() -> ChannelSpecRegistry:
    """聚合所有已注册通道的 spec（首次调用时构建，之后直接返回缓存）。"""
    global _spec_registry
    if _spec_registry is None:
        # 延迟导入：payment_gateway 在模块级依赖本模块的 ChannelSpec。
        from forge.application.services.payment_gateway import get_payment_registry

        registry = ChannelSpecRegistry()
        for name in get_payment_registry().available():
            registry.register(registry_spec_for(name))
        _spec_registry = registry
    return _spec_registry


def registry_spec_for(channel: str) -> ChannelSpec:
    """取通道适配器声明的 spec；适配器未声明时返回兜底 spec。"""
    from forge.application.services.payment_gateway import get_payment_registry

    gateway_registry = get_payment_registry()
    if not gateway_registry.is_registered(channel):
        return _fallback_spec(channel)
    adapter = gateway_registry.get(channel)
    return getattr(adapter, "spec", None) or _fallback_spec(channel)


def reset_spec_registry() -> None:
    """清空缓存（测试用）。"""
    global _spec_registry
    _spec_registry = None
