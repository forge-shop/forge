"""支付渠道规格注册表测试（spec 内聚到适配器后的契约校验）。"""

from __future__ import annotations

import httpx

from forge.application.services.payment_channels import PAYPAL_SPEC, PayPalChannel
from forge.application.services.payment_config_service import _all_channels
from forge.application.services.payment_gateway import get_payment_registry
from forge.application.services.payment_spec import get_spec_registry
from forge.application.services.payment_stripe import STRIPE_SPEC, StripeChannel


def test_every_registered_channel_declares_matching_spec() -> None:
    """注册表中的每个通道都必须声明 spec，且 spec.channel 与注册名一致。"""
    registry = get_payment_registry()
    specs = get_spec_registry()
    for name in registry.available():
        spec = specs.get(name)
        assert spec is not None, f"通道 {name} 未声明 spec"
        assert spec.channel == name


def test_channel_order_follows_spec_order() -> None:
    """Admin 卡片顺序由适配器 spec.order 决定。"""
    assert get_spec_registry().channels() == ["stripe", "paypal", "mock"]


def test_admin_channel_list_covers_registry() -> None:
    """Admin 配置页通道清单覆盖全部已注册通道。"""
    assert set(_all_channels()) == set(get_payment_registry().available())


def test_spec_fields_are_owned_by_adapters() -> None:
    """凭证字段来自适配器自身声明，敏感字段出现在 secret_keys。"""
    assert STRIPE_SPEC.secret_keys == ("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET")
    assert STRIPE_SPEC.configured_when == ("STRIPE_SECRET_KEY",)
    assert PAYPAL_SPEC.secret_keys == ("PAYPAL_CLIENT_SECRET",)
    assert PAYPAL_SPEC.configured_when == ("PAYPAL_CLIENT_ID", "PAYPAL_CLIENT_SECRET")
    mock_spec = get_spec_registry().get("mock")
    assert mock_spec is not None
    assert mock_spec.fields == ()


def test_unknown_channel_is_rejected() -> None:
    """未注册通道在规格层被拒绝（保存凭证/启停的入参校验依赖它）。"""
    from forge.api.errors import APIError, ErrorCode

    try:
        get_spec_registry().require("alipay")
    except APIError as exc:
        assert exc.code == ErrorCode.VALIDATION_ERROR
        assert "alipay" in exc.message
    else:
        raise AssertionError("未注册通道应当报错")


async def test_mock_probe_needs_no_credentials() -> None:
    result = await get_payment_registry().get("mock").probe()
    assert result["ok"] is True


async def test_stripe_probe_reads_balance(monkeypatch) -> None:
    """Stripe probe 走只读余额接口，不产生任何扣款。"""
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_DUMMY")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/balance"
        return httpx.Response(200, json={"livemode": False})

    channel = StripeChannel(transport=httpx.MockTransport(handler))
    result = await channel.probe()
    assert result["ok"] is True
    assert "test" in str(result["message"])


async def test_stripe_probe_without_secret(monkeypatch) -> None:
    monkeypatch.delenv("STRIPE_SECRET_KEY", raising=False)
    result = await StripeChannel().probe()
    assert result["ok"] is False


async def test_paypal_probe_without_credentials(monkeypatch) -> None:
    monkeypatch.delenv("PAYPAL_CLIENT_ID", raising=False)
    monkeypatch.delenv("PAYPAL_CLIENT_SECRET", raising=False)
    result = await PayPalChannel().probe()
    assert result["ok"] is False
    assert "Client" in str(result["message"])
