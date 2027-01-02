"""物流领域包：渠道契约、注册表、编排服务与适配器。"""

from __future__ import annotations

from forge.application.services.shipping.contracts import (
    LabelRequest,
    LabelResult,
    NotSupportedError,
    ProbeResult,
    ProviderContext,
    ProviderSpec,
    RegisterResult,
    ShippingCapabilities,
    ShippingProvider,
    StatusMapping,
    TrackingEvent,
    TrackingRef,
    TrackingSnapshot,
    WebhookRequest,
)
from forge.application.services.shipping.registry import (
    ShippingProviderRegistry,
    get_shipping_registry,
    register_provider,
    reset_shipping_registry,
)
from forge.application.services.shipping.status import (
    IN_FLIGHT_STATUSES,
    TERMINAL_STATUSES,
    CanonicalStatus,
    is_terminal,
    parse_status,
    should_apply,
)

__all__ = [
    "IN_FLIGHT_STATUSES",
    "TERMINAL_STATUSES",
    "CanonicalStatus",
    "LabelRequest",
    "LabelResult",
    "NotSupportedError",
    "ProbeResult",
    "ProviderContext",
    "ProviderSpec",
    "RegisterResult",
    "ShippingCapabilities",
    "ShippingProvider",
    "ShippingProviderRegistry",
    "StatusMapping",
    "TrackingEvent",
    "TrackingRef",
    "TrackingSnapshot",
    "WebhookRequest",
    "get_shipping_registry",
    "is_terminal",
    "parse_status",
    "register_provider",
    "reset_shipping_registry",
    "should_apply",
]
