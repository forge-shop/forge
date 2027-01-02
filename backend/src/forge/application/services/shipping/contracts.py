"""物流渠道契约层（Provider Contract）。

设计目标：17TRACK 是**当前实现**，不是架构。替换成 AfterShip / TrackingMore /
承运商直连时，只允许新增 ``providers/xxx.py`` 一个文件 + Admin 改配置，
禁止改动订单发货、运单管理、C 端展示代码。

依赖方向
--------
``api/*`` -> ``shipping/service.py`` -> ``shipping/contracts.py``
                                            ^
                        ``shipping/providers/*.py``（适配器实现，唯一可插拔区）

适配器**无状态**：凭证与配置通过 ``ProviderContext`` 逐次传入，
这样 Admin 改完凭证立即生效，无需重建实例或重启进程。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from forge.application.services.payment_spec import CredentialField
from forge.application.services.shipping.status import CanonicalStatus

DEFAULT_SPEC_ORDER = 100


class NotSupportedError(Exception):
    """适配器未实现该能力（由 ``capabilities`` 声明，调用方应提前分支）。"""

    def __init__(self, capability: str, provider_code: str) -> None:
        self.capability = capability
        self.provider_code = provider_code
        super().__init__(f"Provider '{provider_code}' does not support '{capability}'.")


@dataclass(frozen=True)
class ShippingCapabilities:
    """能力声明：调用方按能力分支，禁止用 ``hasattr`` 或服务商名判断。"""

    track: bool = False
    register: bool = False
    webhook: bool = False
    label: bool = False
    void_label: bool = False
    estimate_delivery: bool = False
    quota: bool = False

    def to_dict(self) -> dict[str, bool]:
        return {
            "track": self.track,
            "register": self.register,
            "webhook": self.webhook,
            "label": self.label,
            "void_label": self.void_label,
            "estimate_delivery": self.estimate_delivery,
            "quota": self.quota,
        }

    def has(self, capability: str) -> bool:
        return bool(getattr(self, capability, False))


@dataclass(frozen=True)
class ProviderSpec:
    """渠道元信息 + Admin 可配置字段（形态与支付 ``ChannelSpec`` 一致）。"""

    code: str
    name: str
    kind: str = "aggregator"  # manual | aggregator | carrier
    description: str = ""
    fields: tuple[CredentialField, ...] = ()
    # 判定"已配置"所必需的字段 key（DB 或环境变量任一来源具备即可）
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
        for item in self.fields:
            if item.key == key:
                return item
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "name": self.name,
            "kind": self.kind,
            "description": self.description,
            "docs_url": self.docs_url,
            "order": self.order,
            "configured_when": list(self.configured_when),
            "fields": [f.to_dict() for f in self.fields],
        }


@dataclass(frozen=True)
class ProviderContext:
    """一次调用所需的运行时配置（凭证 + 非敏感配置 + 状态映射覆盖）。"""

    code: str
    credentials: Mapping[str, str] = field(default_factory=dict)
    config: Mapping[str, Any] = field(default_factory=dict)

    def credential(self, key: str) -> str:
        value = self.credentials.get(key)
        return str(value).strip() if value is not None else ""


@dataclass(frozen=True)
class TrackingRef:
    """要跟踪的单号。``shipment_id`` 会作为服务商自定义字段回传，便于回调对账。"""

    tracking_number: str
    carrier_code: str | None = None
    shipment_id: str | None = None
    destination_postal_code: str | None = None
    destination_country: str | None = None
    origin_country: str | None = None
    ship_date: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"number": self.tracking_number}
        if self.carrier_code:
            payload["carrier"] = self.carrier_code
        if self.destination_postal_code:
            payload["destination_postal_code"] = self.destination_postal_code
        if self.destination_country:
            payload["destination_country"] = self.destination_country
        if self.origin_country:
            payload["origin_country"] = self.origin_country
        if self.ship_date:
            payload["ship_date"] = self.ship_date
        if self.shipment_id:
            payload["tag"] = self.shipment_id
        return payload


@dataclass(frozen=True)
class TrackingEvent:
    """归一后的单条轨迹事件；``raw_status`` 保留服务商原文以便溯源。"""

    canonical_status: CanonicalStatus
    raw_status: str = ""
    sub_status: str = ""
    description: str = ""
    location: str = ""
    occurred_at: datetime | None = None
    stage: str = ""

    def dedupe_key(self, tracking_number: str) -> str:
        """幂等键：服务商重复投递 / 轮询重复拉取时用于去重。"""

        stamp = self.occurred_at.isoformat() if self.occurred_at else ""
        return f"{tracking_number}|{stamp}|{self.raw_status}|{self.sub_status}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": str(self.canonical_status),
            "raw_status": self.raw_status,
            "sub_status": self.sub_status,
            "description": self.description,
            "location": self.location,
            "occurred_at": self.occurred_at.isoformat() if self.occurred_at else None,
            "stage": self.stage,
        }


@dataclass(frozen=True)
class TrackingSnapshot:
    """一次跟踪结果的完整快照（服务商无关）。"""

    tracking_number: str
    canonical_status: CanonicalStatus
    events: tuple[TrackingEvent, ...] = ()
    carrier_code: str | None = None
    estimated_delivery: datetime | None = None
    actual_delivery: datetime | None = None
    stopped: bool = False
    source: str = ""

    def latest_event(self) -> TrackingEvent | None:
        if not self.events:
            return None
        return max(
            self.events,
            key=lambda e: e.occurred_at.timestamp() if e.occurred_at else 0.0,
        )


@dataclass(frozen=True)
class RegisterResult:
    """注册结果：单号是否成功进入服务商自动跟踪队列。"""

    tracking_number: str
    accepted: bool
    carrier_code: str | None = None
    error_code: str = ""
    error_message: str = ""


@dataclass(frozen=True)
class ProbeResult:
    """连通性探测结果（只读，不应产生计费）。"""

    ok: bool
    message: str = ""
    quota_total: int | None = None
    quota_used: int | None = None
    quota_remain: int | None = None


@dataclass(frozen=True)
class WebhookRequest:
    """原始回调请求。``raw_body`` 必须是未经解析的字节，否则验签必失败。"""

    raw_body: bytes
    headers: Mapping[str, str] = field(default_factory=dict)
    payload: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class LabelRequest:
    """面单请求（Phase C 预留，一期不实现）。"""

    order_id: str
    tracking_number: str | None = None
    weight_g: int | None = None
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class LabelResult:
    tracking_number: str
    label_url: str = ""
    label_base64: str = ""
    carrier_code: str | None = None


class StatusMapping:
    """服务商原始状态 -> ``CanonicalStatus`` 的映射器。

    优先级：DB 配置覆盖 > 适配器默认映射 > ``unknown``。
    运营可在 Admin 热修映射，无需改代码（服务商改枚举时的逃生口）。
    """

    def __init__(
        self,
        defaults: Mapping[str, str] | None = None,
        overrides: Mapping[str, str] | None = None,
    ) -> None:
        self._defaults = {k.strip().lower(): v for k, v in (defaults or {}).items()}
        self._overrides = {k.strip().lower(): v for k, v in (overrides or {}).items()}

    def resolve(self, raw_status: str, sub_status: str = "") -> CanonicalStatus:
        for key in self._candidate_keys(raw_status, sub_status):
            for table in (self._overrides, self._defaults):
                hit = table.get(key)
                if hit:
                    return CanonicalStatus(hit) if hit in set(CanonicalStatus) else CanonicalStatus.UNKNOWN
        # 子状态常带前缀（如 InTransit_CustomsReleased -> in_transit）
        head = raw_status.split("_", 1)[0].strip().lower()
        for table in (self._overrides, self._defaults):
            hit = table.get(head)
            if hit:
                return CanonicalStatus(hit) if hit in set(CanonicalStatus) else CanonicalStatus.UNKNOWN
        return CanonicalStatus.UNKNOWN

    @staticmethod
    def _candidate_keys(raw_status: str, sub_status: str) -> list[str]:
        keys: list[str] = []
        for value in (sub_status, raw_status):
            text = (value or "").strip().lower()
            if text and text not in keys:
                keys.append(text)
        return keys


class ShippingProvider(ABC):
    """物流渠道适配器基类：新服务商只需继承本类并实现所需能力。"""

    code: str = ""
    kind: str = "aggregator"
    capabilities: ShippingCapabilities = ShippingCapabilities()
    spec: ProviderSpec

    #: 服务商原始状态 -> 归一状态（子状态优先命中）
    default_status_map: Mapping[str, str] = {}

    def status_mapping(self, ctx: ProviderContext) -> StatusMapping:
        overrides = ctx.config.get("status_map") or {}
        if not isinstance(overrides, Mapping):
            overrides = {}
        return StatusMapping(self.default_status_map, overrides)

    def configured(self, ctx: ProviderContext) -> bool:
        """按 ``spec.configured_when`` 判定是否已配置齐全。"""

        required = self.spec.configured_when
        if not required:
            return True
        return all(bool(ctx.credential(key) or ctx.config.get(key)) for key in required)

    @abstractmethod
    async def probe(self, ctx: ProviderContext) -> ProbeResult:
        """只读连通性探测（不得产生计费或写入）。"""

    async def register(self, ctx: ProviderContext, refs: list[TrackingRef]) -> list[RegisterResult]:
        raise NotSupportedError("register", self.code)

    async def track(
        self,
        ctx: ProviderContext,
        refs: list[TrackingRef],
        *,
        refresh: bool = False,
    ) -> list[TrackingSnapshot]:
        raise NotSupportedError("track", self.code)

    async def parse_webhook(
        self,
        ctx: ProviderContext,
        request: WebhookRequest,
    ) -> list[TrackingSnapshot]:
        raise NotSupportedError("webhook", self.code)

    async def create_label(self, ctx: ProviderContext, request: LabelRequest) -> LabelResult:
        raise NotSupportedError("label", self.code)
