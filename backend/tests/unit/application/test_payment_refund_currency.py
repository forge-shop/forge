"""退款币种回归测试（TM-14）。

历史缺陷：Stripe / PayPal 的 ``refund`` 把币种写死为 ``USD``，非美元订单在
渠道侧要么退错币种要么直接失败。本用例锁定三条不变量：

1. ``refund`` 的 ``currency`` 为必填位置参数（不允许隐式回落到 USD）；
2. 渠道请求体携带调用方传入的订单快照币种；
3. 非法 / 渠道不支持的币种在发起网络请求前即被拒绝。
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import httpx
import pytest

from forge.api.errors import APIError, ErrorCode
from forge.application.services import payment_channels
from forge.application.services.payment_channels import PayPalChannel
from forge.application.services.payment_gateway import MockPaymentChannel, normalize_refund_currency
from forge.application.services.payment_stripe import StripeChannel


async def _no_call(request: httpx.Request) -> httpx.Response:  # pragma: no cover - guard
    raise AssertionError(f"unexpected network call: {request.method} {request.url}")


# ---------------------------------------------------------------------------
# normalize_refund_currency
# ---------------------------------------------------------------------------


def test_normalize_refund_currency_accepts_iso_codes() -> None:
    assert normalize_refund_currency("eur") == "EUR"
    assert normalize_refund_currency(" jpy ") == "JPY"


@pytest.mark.parametrize("bad", [None, "", "US", "USDX", "12A"])
def test_normalize_refund_currency_rejects_invalid_codes(bad: str | None) -> None:
    with pytest.raises(APIError) as exc:
        normalize_refund_currency(bad)
    assert exc.value.code == ErrorCode.CURRENCY_UNSUPPORTED


# ---------------------------------------------------------------------------
# Mock channel
# ---------------------------------------------------------------------------


async def test_mock_refund_requires_currency_argument() -> None:
    channel = MockPaymentChannel()
    with pytest.raises(TypeError):
        await channel.refund("txn_mock_1", Decimal("10.00"))  # type: ignore[call-arg]


async def test_mock_refund_accepts_non_usd_currency() -> None:
    result = await MockPaymentChannel().refund("txn_mock_1", Decimal("10.00"), "EUR")
    assert result.success is True
    assert result.refund_id is not None


async def test_mock_refund_rejects_invalid_currency() -> None:
    with pytest.raises(APIError) as exc:
        await MockPaymentChannel().refund("txn_mock_1", Decimal("10.00"), "EURO")
    assert exc.value.code == ErrorCode.CURRENCY_UNSUPPORTED


# ---------------------------------------------------------------------------
# Stripe channel
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _stripe_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_DUMMY")
    monkeypatch.setenv("STRIPE_API_BASE", "https://api.stripe.test")


def _stripe(handler: Any) -> StripeChannel:
    return StripeChannel(transport=httpx.MockTransport(handler))


@pytest.mark.parametrize(
    ("currency", "amount", "expected_minor"),
    [
        ("EUR", Decimal("12.34"), "1234"),
        ("GBP", Decimal("0.99"), "99"),
        ("JPY", Decimal("1000"), "1000"),  # 零小数位币种不做 *100
    ],
)
async def test_stripe_refund_uses_order_currency_amount(
    currency: str, amount: Decimal, expected_minor: str
) -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["form"] = dict(httpx.QueryParams(request.content.decode()))
        return httpx.Response(200, json={"id": "re_test_1", "status": "succeeded"})

    result = await _stripe(handler).refund("pi_test_1", amount, currency, reason="customer request")

    assert result.success is True
    assert captured["form"]["amount"] == expected_minor
    assert captured["form"]["payment_intent"] == "pi_test_1"
    assert "currency" not in captured["form"]  # Stripe 退款币种取自 payment_intent
    assert captured["form"]["metadata[reason]"] == "customer request"


async def test_stripe_refund_rejects_unsupported_currency_before_network() -> None:
    with pytest.raises(APIError) as exc:
        await _stripe(_no_call).refund("pi_test_1", Decimal("10.00"), "XXX")
    assert exc.value.code == ErrorCode.CURRENCY_UNSUPPORTED


# ---------------------------------------------------------------------------
# PayPal channel
# ---------------------------------------------------------------------------


@pytest.fixture
def paypal(monkeypatch: pytest.MonkeyPatch) -> PayPalChannel:
    monkeypatch.setenv("PAYPAL_CLIENT_ID", "client_id_test")
    monkeypatch.setenv("PAYPAL_CLIENT_SECRET", "client_secret_test")
    monkeypatch.setenv("PAYPAL_MODE", "sandbox")
    channel = PayPalChannel()
    channel._base_url = "https://api-m.sandbox.paypal.test"
    return channel


def _patch_paypal_transport(monkeypatch: pytest.MonkeyPatch, handler: Any) -> None:
    real_client = httpx.AsyncClient

    def factory(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        kwargs.pop("transport", None)
        return real_client(*args, transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(payment_channels.httpx, "AsyncClient", factory)


async def test_paypal_refund_sends_order_currency(paypal: PayPalChannel, monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/v1/oauth2/token"):
            return httpx.Response(200, json={"access_token": "A21AA_test"})
        captured["url"] = str(request.url)
        captured["json"] = __import__("json").loads(request.content.decode())
        return httpx.Response(200, json={"id": "REF-TEST-1", "status": "COMPLETED"})

    _patch_paypal_transport(monkeypatch, handler)

    result = await paypal.refund("CAPTURE-9", Decimal("42.50"), "gbp", reason="damaged item")

    assert result.success is True
    assert captured["url"].endswith("/v2/payments/captures/CAPTURE-9/refund")
    assert captured["json"]["amount"] == {"value": "42.50", "currency_code": "GBP"}
    assert captured["json"]["note_to_payer"] == "damaged item"


async def test_paypal_refund_rejects_invalid_currency_before_network(
    paypal: PayPalChannel, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_paypal_transport(monkeypatch, _no_call)
    with pytest.raises(APIError) as exc:
        await paypal.refund("CAPTURE-9", Decimal("1.00"), "usdollar")
    assert exc.value.code == ErrorCode.CURRENCY_UNSUPPORTED
