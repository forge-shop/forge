"""Payment gateway abstraction with pluggable channel adapters.

Design: Channel Adapter model. Each payment provider (mock / paypal /
stripe / alipay / wechat ...) implements ``PaymentChannel`` with four
capabilities:

    create_session -> PaymentSession  (channel-specific launch data)
    capture        -> CaptureResult   (server-side finalize)
    refund         -> RefundResult    (optional capability)
    handle_webhook -> WebhookEvent    (verified, normalized)

Providers register into ``PaymentRegistry``; which channels are enabled for
a site is driven by the ``payment.enabled_channels`` app_settings KV (with
env fallback ``FORGE_PAYMENT_ENABLED_CHANNELS``), so multiple channels can
coexist (e.g. mock + paypal during QA).

Backward-compat: the legacy Stripe-style intent flow
(``create_payment_intent`` / ``confirm``) is preserved for the mock channel
and the existing ``POST /orders/{order_number}/pay`` endpoint, so the C-end
mock checkout keeps working untouched.

Environment knobs (read lazily, no settings-model coupling):

    FORGE_PAYMENT_PROVIDER          - "mock" (default) | "paypal" | ...
    FORGE_PAYMENT_ENABLED_CHANNELS  - comma list; falls back to provider
    PAYPAL_CLIENT_ID / PAYPAL_CLIENT_SECRET / PAYPAL_MODE (sandbox|live)
    FORGE_MOCK_PAYMENT_DECLINE      - "1" forces every mock capture to decline
"""

from __future__ import annotations

import os
import secrets
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from forge.api.errors import APIError, ErrorCode
from forge.application.services.payment_spec import ChannelSpec


def normalize_refund_currency(currency: str | None) -> str:
    """校验退款币种（ISO-4217 三字母大写）。

    退款严禁使用默认币种：历史实现把 ``USD`` 写死，非美元订单在渠道侧必然
    失败或退错币种（TM-14）。调用方必须传入订单/会话快照上记录的币种。
    """
    code = str(currency or "").strip().upper()
    if len(code) != 3 or not code.isalpha():
        raise APIError(
            ErrorCode.CURRENCY_UNSUPPORTED,
            message=f"Currency '{currency}' is not a valid ISO-4217 code.",
        )
    return code


# ---------------------------------------------------------------------------
# Domain DTOs (unified, channel-agnostic)
# ---------------------------------------------------------------------------


@dataclass
class ChannelCapabilities:
    """Static capability flags used by checkout UI and business rules."""

    flow: str = "redirect"  # redirect | popup | qr | client_token | mock
    supports_refund: bool = False
    supports_subscription: bool = False
    supported_currencies: tuple[str, ...] = ("USD", "EUR", "GBP")
    # 前台「付款方式」展示标签（card / paypal / apple_pay / google_pay）：
    # 渠道启用且凭证可用时，C 端商品页与结账页据 /orders/payment-channels 联动渲染，
    # 店铺设置不再手工勾选付款方式，避免与支付通道配置脱钩。
    display_methods: tuple[str, ...] = ("card",)


@dataclass
class PaymentSession:
    """Launch data returned after ``create_session``.

    ``session_id`` is the channel-side reference (PayPal order id, Stripe PI
    id, Alipay trade no ...) stored on the order as payment_intent_id.
    Exactly one of approve_url / redirect_url / qr_code / client_token is
    typically populated depending on the channel flow.
    """

    channel: str
    session_id: str
    status: str  # requires_action | paid | failed
    approve_url: str | None = None
    redirect_url: str | None = None
    qr_code: str | None = None
    client_token: str | None = None
    amount: Decimal | None = None
    currency: str | None = None
    channel_meta: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())


@dataclass
class CaptureResult:
    success: bool
    session_id: str
    transaction_id: str | None = None
    status: str = "failed"  # paid | requires_action | failed
    error_code: str | None = None
    error_message: str | None = None
    channel_meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class RefundResult:
    success: bool
    transaction_id: str | None = None
    refund_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None


@dataclass
class WebhookEvent:
    """Normalized inbound webhook event after channel signature verification."""

    channel: str
    event_type: str  # payment.captured | payment.refunded | payment.denied | ...
    # 渠道侧事件唯一 ID（Stripe: evt_xxx / PayPal: WH-xxx）；渠道无事件 ID 时留空，
    # 上层退化为按请求体指纹去重（见 payment_webhook_idempotency）。
    event_id: str | None = None
    session_id: str | None = None
    transaction_id: str | None = None
    amount: Decimal | None = None
    currency: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Legacy DTOs (mock intent flow, kept for backward compatibility)
# ---------------------------------------------------------------------------


@dataclass
class PaymentIntent:
    id: str
    amount: int  # minor units (cents)
    currency: str
    status: str  # requires_payment_method | succeeded | requires_capture
    method: str  # card | paypal | mock
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())


@dataclass
class PaymentResult:
    success: bool
    intent_id: str
    transaction_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None


# ---------------------------------------------------------------------------
# Channel contract
# ---------------------------------------------------------------------------


class PaymentChannel(ABC):
    """Provider-agnostic channel contract.

    A channel must implement all four methods; capability flags in
    ``capabilities`` tell the caller which optional paths are safe to use.

    ``spec`` declares the admin-configurable credential fields for this
    channel; the admin payment config page, enable/disable validation and
    credential-saving validation all read it via ``ChannelSpecRegistry``, so
    adding a channel only requires touching its own adapter file.
    """

    channel: str
    capabilities: ChannelCapabilities
    spec: ChannelSpec

    @property
    def configured(self) -> bool:
        """Whether runtime credentials are present.

        ``False`` means the channel is registered but cannot take real money
        yet; callers (e.g. /orders/payment-channels) hide it from the
        storefront instead of letting the customer hit a hard error.
        """
        return True

    async def probe(self) -> dict[str, Any]:
        """Read-only connectivity probe used by the admin "test" button.

        Default: channels that need no credentials also need no probe. Channels
        talking to a provider override this with a non-billing request
        (account balance / OAuth token) so nothing is ever charged.
        """
        return {
            "channel": self.channel,
            "ok": True,
            "message": "该渠道无需凭证，无需测试。",
        }

    @abstractmethod
    async def create_session(
        self,
        reference: str,
        amount: Decimal,
        currency: str,
        **ctx: Any,
    ) -> PaymentSession: ...

    @abstractmethod
    async def capture(self, session_id: str, **ctx: Any) -> CaptureResult: ...

    @abstractmethod
    async def refund(
        self,
        transaction_id: str,
        amount: Decimal,
        currency: str,
        *,
        reason: str | None = None,
    ) -> RefundResult:
        """Refund a captured payment in the order snapshot currency.

        ``currency`` is mandatory on purpose: refunds used to hardcode ``USD``,
        which silently broke every non-USD order at the provider side (TM-14).
        Callers must pass the currency captured on the order/session snapshot.
        """
        ...

    @abstractmethod
    async def handle_webhook(
        self,
        headers: dict[str, Any],
        body: dict[str, Any],
        raw_body: bytes | None = None,
    ) -> WebhookEvent:
        """Verify + normalize an inbound webhook.

        ``raw_body`` carries the untouched request bytes; channels that sign
        the raw payload locally (Stripe) require it, API-verified channels
        (PayPal) may ignore it.
        """
        ...


# ---------------------------------------------------------------------------
# Mock channel (test-cards: 4242... success, 4000 0000 0000 0002 decline)
# ---------------------------------------------------------------------------

# mock 是独立付款方式（前台标签为「测试支付」），不再伪装成信用卡；
# 同时保留 card / paypal 以兼容历史订单与卡拒付等测试场景
MOCK_SPEC = ChannelSpec(
    channel="mock",
    name="Mock 测试支付",
    description="本地/QA 专用无真实扣款渠道；生产站点应关闭，避免用户选到假支付。",
    order=90,
)

_SUPPORTED_METHODS = {"card", "paypal", "mock"}
_SUCCESS_CARDS = {"4242424242424242"}
_DECLINE_CARDS = {"4000000000000002"}


class MockPaymentChannel(PaymentChannel):
    """Deterministic in-process channel for development & e2e verification.

    - Implements the unified PaymentChannel contract.
    - Keeps the legacy create_payment_intent/confirm methods so the existing
      ``POST /orders/{order_number}/pay`` endpoint keeps working.
    - Confirms are idempotent by session id in-memory only.
    """

    channel = "mock"
    # display_methods 是该渠道向顾客展示的付款方式：mock 展示自身（测试支付），
    # 卡支付由真正支持卡的渠道（stripe）声明，避免维度混淆
    capabilities = ChannelCapabilities(flow="mock", supports_refund=True, display_methods=("mock",))
    spec = MOCK_SPEC

    def __init__(self) -> None:
        self._confirmed: set[str] = set()

    @staticmethod
    def _force_decline() -> bool:
        return os.getenv("FORGE_MOCK_PAYMENT_DECLINE", "") == "1"

    # -- unified contract ---------------------------------------------------

    async def create_session(
        self,
        reference: str,
        amount: Decimal,
        currency: str,
        **ctx: Any,
    ) -> PaymentSession:
        method = str(ctx.get("method") or "card").lower()
        if method not in _SUPPORTED_METHODS:
            raise APIError(
                ErrorCode.PAYMENT_METHOD_UNSUPPORTED,
                message=f"Payment method '{method}' is not supported.",
            )
        session_id = f"pi_mock_{secrets.token_hex(8)}"
        return PaymentSession(
            channel=self.channel,
            session_id=session_id,
            status="requires_action",
            amount=amount,
            currency=currency.upper(),
            channel_meta={"method": method},
        )

    async def capture(self, session_id: str, **ctx: Any) -> CaptureResult:
        if session_id in self._confirmed:
            # Idempotent replay returns success (Stripe-like behavior).
            return CaptureResult(
                success=True,
                session_id=session_id,
                transaction_id=f"txn_mock_{session_id[-8:]}",
                status="paid",
            )
        card_number = str((ctx.get("card") or {}).get("number") or "").replace(" ", "").replace("-", "")
        if self._force_decline() or (card_number and card_number in _DECLINE_CARDS):
            return CaptureResult(
                success=False,
                session_id=session_id,
                error_code="PAYMENT_DECLINED",
                error_message="Your card was declined.",
                status="failed",
            )
        if card_number and card_number not in _SUCCESS_CARDS and len(card_number) >= 13:
            # Unknown test numbers behave like a generic decline unless they
            # look like the classic Visa success card.
            return CaptureResult(
                success=False,
                session_id=session_id,
                error_code="PAYMENT_DECLINED",
                error_message="Your card was declined.",
                status="failed",
            )
        self._confirmed.add(session_id)
        return CaptureResult(
            success=True,
            session_id=session_id,
            transaction_id=f"txn_mock_{secrets.token_hex(8)}",
            status="paid",
        )

    async def refund(
        self,
        transaction_id: str,
        amount: Decimal,
        currency: str,
        *,
        reason: str | None = None,
    ) -> RefundResult:
        normalize_refund_currency(currency)  # 与真实渠道保持同一币种校验口径
        return RefundResult(success=True, transaction_id=transaction_id, refund_id=f"ref_mock_{secrets.token_hex(8)}")

    async def handle_webhook(
        self,
        headers: dict[str, Any],
        body: dict[str, Any],
        raw_body: bytes | None = None,
    ) -> WebhookEvent:
        # Mock channels have no inbound webhooks.
        raise APIError(ErrorCode.PAYMENT_GATEWAY_ERROR, message="Mock channel does not accept webhooks.")

    # -- legacy intent flow (backward compatibility) ------------------------

    async def create_payment_intent(
        self,
        reference: str,
        amount: Decimal,
        currency: str,
        method: str,
    ) -> PaymentIntent:
        if method not in _SUPPORTED_METHODS:
            raise APIError(
                ErrorCode.PAYMENT_METHOD_UNSUPPORTED,
                message=f"Payment method '{method}' is not supported.",
            )
        return PaymentIntent(
            id=f"pi_mock_{secrets.token_hex(8)}",
            amount=int((amount * 100).to_integral_value()),
            currency=currency.upper(),
            status="requires_payment_method",
            method=method,
        )

    async def confirm(self, intent_id: str, card: dict[str, Any] | None = None) -> PaymentResult:
        return await self._confirm_legacy(intent_id, card)

    async def _confirm_legacy(self, intent_id: str, card: dict[str, Any] | None = None) -> PaymentResult:
        result = await self.capture(intent_id, card=card or {})
        return PaymentResult(
            success=result.success,
            intent_id=intent_id,
            transaction_id=result.transaction_id,
            error_code=result.error_code,
            error_message=result.error_message,
        )


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------


class PaymentRegistry:
    """In-process channel registry.

    Channels register by class at import time; ``get`` raises for unknown
    channels. Which channels are *enabled* for a site is a business decision
    (app_settings ``payment.enabled_channels``), not a registry concern.
    """

    def __init__(self) -> None:
        self._channels: dict[str, PaymentChannel] = {}

    def register(self, channel: PaymentChannel) -> None:
        self._channels[channel.channel] = channel

    def get(self, channel_name: str) -> PaymentChannel:
        key = channel_name.lower()
        channel = self._channels.get(key)
        if channel is None:
            raise APIError(
                ErrorCode.PAYMENT_GATEWAY_ERROR,
                message=f"Payment channel '{channel_name}' is not registered.",
            )
        return channel

    def available(self) -> list[str]:
        return sorted(self._channels)

    def is_registered(self, channel_name: str) -> bool:
        return channel_name.lower() in self._channels


_registry: PaymentRegistry | None = None


def get_payment_registry() -> PaymentRegistry:
    """Return the process-wide channel registry (populated on first use)."""
    global _registry
    if _registry is None:
        _registry = PaymentRegistry()
        _registry.register(MockPaymentChannel())
        # Real-world channels register via lazy import; constructing a channel
        # is side-effect free (credentials are read lazily per call).
        from forge.application.services.payment_channels import PayPalChannel
        from forge.application.services.payment_stripe import StripeChannel

        _registry.register(PayPalChannel())
        _registry.register(StripeChannel())
    return _registry


# ---------------------------------------------------------------------------
# Legacy facade
# ---------------------------------------------------------------------------

_gateway: Any | None = None


def get_payment_gateway() -> Any:
    """Backward-compatible legacy facade.

    Returns a provider object exposing the Stripe-style intent flow used by
    ``POST /orders/{order_number}/pay``. For the default ``mock`` provider it
    is the MockPaymentChannel instance itself; other providers should expose
    the same legacy methods until the orders API migrates to sessions.
    """
    global _gateway
    if _gateway is None:
        provider = os.getenv("FORGE_PAYMENT_PROVIDER", "mock").lower()
        registry = get_payment_registry()
        if provider == "mock":
            _gateway = registry.get("mock")
        elif provider in {"paypal", "stripe", "alipay", "wechat"}:
            # Defer to the unified channel registry; the channel must expose
            # legacy methods or the legacy pay endpoint will raise.
            try:
                _gateway = registry.get(provider)
            except APIError:
                raise APIError(
                    ErrorCode.PAYMENT_GATEWAY_ERROR,
                    message=f"Payment provider '{provider}' is not configured.",
                ) from None
        else:
            raise APIError(
                ErrorCode.PAYMENT_GATEWAY_ERROR,
                message=f"Payment provider '{provider}' is not configured.",
            )
    return _gateway
