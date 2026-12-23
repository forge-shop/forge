"""多币种汇率服务单测（TM-04：汇率快照 / 严格与宽松结算币种解析）。"""

from decimal import Decimal
from typing import Any

import pytest

from forge.api.errors import APIError, ErrorCode
from forge.application.services import currency_service as cs


@pytest.fixture(autouse=True)
def _force_base_currency(monkeypatch: pytest.MonkeyPatch) -> None:
    """固定定价基准币种，避免受本地配置影响。"""
    monkeypatch.setattr(cs, "base_currency", lambda: "USD")


class TestNormalizeCurrency:
    def test_upper_and_strip(self) -> None:
        assert cs.normalize_currency(" eur ") == "EUR"

    @pytest.mark.parametrize("bad", ["EURO", "EU", "", None, "12A"])
    def test_invalid_code_rejected(self, bad: Any) -> None:
        with pytest.raises(APIError) as exc:
            cs.normalize_currency(bad)
        assert exc.value.code == ErrorCode.CURRENCY_UNSUPPORTED


class TestDecimalsFor:
    @pytest.mark.parametrize(
        ("currency", "expected"),
        [("USD", 2), ("EUR", 2), ("JPY", 0), ("KRW", 0), ("BHD", 3), ("KWD", 3)],
    )
    def test_decimals(self, currency: str, expected: int) -> None:
        assert cs.decimals_for(currency) == expected


class TestQuantize:
    def test_half_up_two_decimals(self) -> None:
        assert cs.quantize_amount(Decimal("7.3508"), "EUR") == Decimal("7.35")
        assert cs.quantize_amount(Decimal("7.355"), "EUR") == Decimal("7.36")

    def test_zero_decimal_currency_rounds_up(self) -> None:
        assert cs.quantize_amount(Decimal("1198.5"), "JPY") == Decimal("1199")

    def test_three_decimal_currency(self) -> None:
        assert cs.quantize_amount(Decimal("1.2345"), "BHD") == Decimal("1.235")


class TestConvertAmount:
    def test_identity_snapshot(self) -> None:
        snapshot = cs.RateSnapshot(base="USD", quote="USD", rate=Decimal("1"), source="identity")
        assert snapshot.is_identity is True
        assert cs.convert_amount(Decimal("15.98"), snapshot) == Decimal("15.98")

    def test_manual_rate(self) -> None:
        snapshot = cs.RateSnapshot(base="USD", quote="EUR", rate=Decimal("0.92"), source="manual")
        assert snapshot.is_identity is False
        assert cs.convert_amount(Decimal("15.98"), snapshot) == Decimal("14.70")
        assert cs.convert_amount(Decimal("5.00"), snapshot) == Decimal("4.60")

    def test_zero_decimal_target(self) -> None:
        snapshot = cs.RateSnapshot(base="USD", quote="JPY", rate=Decimal("150"), source="manual")
        assert cs.convert_amount(Decimal("7.99"), snapshot) == Decimal("1199")

    def test_convert_back_to_base(self) -> None:
        snapshot = cs.RateSnapshot(base="USD", quote="EUR", rate=Decimal("0.92"), source="manual")
        assert cs.convert_to_base(Decimal("14.70"), snapshot) == Decimal("15.98")

    def test_convert_to_base_without_rate_returns_amount(self) -> None:
        assert cs.convert_to_base(Decimal("14.70"), None) == Decimal("14.70")


class TestResolveSettlement:
    async def test_strict_raises_when_rate_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        async def _no_rate(*_args: Any, **_kwargs: Any) -> None:
            return None

        monkeypatch.setattr(cs, "get_rate", _no_rate)
        with pytest.raises(APIError) as exc:
            await cs.resolve_settlement(None, "CHF")
        assert exc.value.code == ErrorCode.EXCHANGE_RATE_MISSING

    async def test_strict_returns_snapshot(self, monkeypatch: pytest.MonkeyPatch) -> None:
        snapshot = cs.RateSnapshot(base="USD", quote="EUR", rate=Decimal("0.92"), source="manual")

        async def _rate(*_args: Any, **_kwargs: Any) -> cs.RateSnapshot:
            return snapshot

        monkeypatch.setattr(cs, "get_rate", _rate)
        currency, resolved = await cs.resolve_settlement(None, "eur")
        assert currency == "EUR"
        assert resolved.rate == Decimal("0.92")
        assert resolved.source == "manual"

    async def test_lenient_falls_back_to_base_currency(self, monkeypatch: pytest.MonkeyPatch) -> None:
        async def _no_rate(*_args: Any, **_kwargs: Any) -> None:
            return None

        monkeypatch.setattr(cs, "get_rate", _no_rate)
        currency, snapshot, missing = await cs.resolve_settlement_lenient(None, "CHF")
        assert (currency, missing) == ("USD", True)
        assert snapshot.is_identity is True
        assert snapshot.quote == "USD"

    async def test_lenient_keeps_configured_currency(self, monkeypatch: pytest.MonkeyPatch) -> None:
        snapshot = cs.RateSnapshot(base="USD", quote="EUR", rate=Decimal("0.92"), source="manual")

        async def _rate(*_args: Any, **_kwargs: Any) -> cs.RateSnapshot:
            return snapshot

        monkeypatch.setattr(cs, "get_rate", _rate)
        currency, resolved, missing = await cs.resolve_settlement_lenient(None, "EUR")
        assert (currency, missing) == ("EUR", False)
        assert resolved.rate == Decimal("0.92")
