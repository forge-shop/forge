"""多币种换算服务（TM-04）：汇率台账 + 金额换算 + 结算币种解析。

口径（与购物车 / 下单 / 支付链路保持一致，避免「先换算再计税」和
「先计税再换算」两种顺序产生 1 分钱对不上的差异）：

1. 站点商品价格、运费阈值、税率表一律以**定价基准币种**计价
   （``Settings.default_currency``，默认 USD）；
2. 结算币种由下单 / 购物车请求指定，缺省取 ``app_settings.currency.defaultCurrency``
   （未配置时回退基准币种）；
3. 金额先按基准币种算完（行小计 / 运费 / 税 / 总额），再**逐项**换算到结算币种，
   每一步按目标币种最小单位 ``quantize``（ROUND_HALF_UP）；
4. 下单时把「基准币种 + 汇率 + 来源 + 时间」写进订单快照，后续调整汇率不影响
   历史订单与已创建的支付会话。

汇率台账 ``currency_exchange_rates``：``(base_currency, quote_currency)`` 唯一，
``rate`` 语义为 ``1 base = rate quote``；同币种不落表，换算时按 1.0 处理。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from forge.api.errors import APIError, ErrorCode
from forge.application.services import app_settings_service
from forge.infrastructure.persistence.models import ORMCurrencyExchangeRate
from forge.main.config import get_settings

#: 无小数位币种（Stripe / PayPal 口径一致）：金额必须按整数单位结算
ZERO_DECIMAL_CURRENCIES: frozenset[str] = frozenset(
    {
        "BIF",
        "CLP",
        "DJF",
        "GNF",
        "JPY",
        "KMF",
        "KRW",
        "MGA",
        "PYG",
        "RWF",
        "UGX",
        "VND",
        "VUV",
        "XAF",
        "XOF",
        "XPF",
    }
)

#: 三位小数币种
THREE_DECIMAL_CURRENCIES: frozenset[str] = frozenset({"BHD", "JOD", "KWD", "OMR", "TND"})

#: 结算默认币种在 app_settings 中的键
CURRENCY_SETTING_KEY = "currency"

#: 汇率最大小数位（与 orders.exchange_rate Numeric(20, 10) 对齐）
RATE_QUANT = Decimal("0.0000000001")


@dataclass(frozen=True)
class RateSnapshot:
    """一次换算使用的汇率快照。"""

    base: str
    quote: str
    rate: Decimal
    source: str
    fetched_at: datetime | None = None

    @property
    def is_identity(self) -> bool:
        return self.base == self.quote


def base_currency() -> str:
    """定价基准币种：站点商品价格 / 税费 / 运费阈值的计价币种。"""
    return str(get_settings().default_currency or "USD").strip().upper()


def normalize_currency(code: str | None) -> str:
    """规范化币种代码（ISO-4217 三字母大写），非法直接拒绝。"""
    raw = str(code or "").strip().upper()
    if len(raw) != 3 or not raw.isalpha():
        raise APIError(ErrorCode.CURRENCY_UNSUPPORTED, message=f"Currency '{code}' is not a valid ISO-4217 code.")
    return raw


def decimals_for(currency: str) -> int:
    """目标币种金额最小单位小数位。"""
    code = normalize_currency(currency)
    if code in ZERO_DECIMAL_CURRENCIES:
        return 0
    if code in THREE_DECIMAL_CURRENCIES:
        return 3
    return 2


def quantize_amount(amount: Decimal, currency: str) -> Decimal:
    """按目标币种最小单位四舍五入（ROUND_HALF_UP，与税/金额口径一致）。"""
    decimals = decimals_for(currency)
    quantum = Decimal(1).scaleb(-decimals)
    return Decimal(amount).quantize(quantum, rounding=ROUND_HALF_UP)


def convert_amount(amount_base: Decimal, snapshot: RateSnapshot | None) -> Decimal:
    """基准币种金额 -> 结算币种金额（按快照汇率换算并 quantize）。"""
    if snapshot is None or snapshot.is_identity:
        return quantize_amount(Decimal(amount_base), snapshot.quote if snapshot is not None else base_currency())
    return quantize_amount(Decimal(amount_base) * snapshot.rate, snapshot.quote)


def convert_to_base(amount_quote: Decimal, snapshot: RateSnapshot | None) -> Decimal:
    """结算币种金额 -> 基准币种金额（对账 / 报表用）；汇率缺失时原样返回。"""
    if snapshot is None or snapshot.is_identity or snapshot.rate == 0:
        return quantize_amount(Decimal(amount_quote), snapshot.base if snapshot is not None else base_currency())
    return quantize_amount(Decimal(amount_quote) / snapshot.rate, snapshot.base)


async def get_rate(db: AsyncSession, base: str, quote: str) -> RateSnapshot | None:
    """读取汇率；同币种返回 1.0 恒等快照，未配置返回 None。"""
    base_code = normalize_currency(base)
    quote_code = normalize_currency(quote)
    if base_code == quote_code:
        return RateSnapshot(base=base_code, quote=quote_code, rate=Decimal("1"), source="identity")
    row = (
        await db.execute(
            select(ORMCurrencyExchangeRate).where(
                ORMCurrencyExchangeRate.base_currency == base_code,
                ORMCurrencyExchangeRate.quote_currency == quote_code,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        return None
    return RateSnapshot(
        base=base_code,
        quote=quote_code,
        rate=Decimal(str(row.rate)),
        source=str(row.source or "manual"),
        fetched_at=cast(datetime | None, row.effective_from),
    )


async def resolve_rate(db: AsyncSession, base: str, quote: str) -> RateSnapshot:
    """读取汇率，缺失时抛 ``EXCHANGE_RATE_MISSING``（下单/购物车汇总的强一致前置）。"""
    snapshot = await get_rate(db, base, quote)
    if snapshot is None:
        raise APIError(
            ErrorCode.EXCHANGE_RATE_MISSING,
            message=f"Exchange rate {normalize_currency(base)}->{normalize_currency(quote)} is not configured.",
        )
    return snapshot


async def get_default_currency(db: AsyncSession) -> str:
    """站点默认结算币种（app_settings.currency.defaultCurrency，未配置回退基准币种）。"""
    raw = await app_settings_service.get_setting(db, CURRENCY_SETTING_KEY, None)
    if not isinstance(raw, dict):
        return base_currency()
    value = str(raw.get("defaultCurrency") or raw.get("default_currency") or "").strip().upper()
    if not value:
        return base_currency()
    try:
        return normalize_currency(value)
    except APIError:
        return base_currency()


async def resolve_settlement(db: AsyncSession, currency: str | None = None) -> tuple[str, RateSnapshot]:
    """严格解析结算币种 + 汇率快照：汇率缺失直接抛错（资金链路专用）。"""
    target = normalize_currency(currency) if currency else await get_default_currency(db)
    snapshot = await resolve_rate(db, base_currency(), target)
    return target, snapshot


async def resolve_settlement_lenient(db: AsyncSession, currency: str | None = None) -> tuple[str, RateSnapshot, bool]:
    """宽松解析结算币种：汇率缺失时回退基准币种并标记 ``rate_missing``。

    仅用于购物车等只读展示；下单 / 支付等资金链路必须用 :func:`resolve_settlement`,
    否则会按错误汇率收款。
    """
    target = normalize_currency(currency) if currency else await get_default_currency(db)
    snapshot = await get_rate(db, base_currency(), target)
    if snapshot is None:
        base = base_currency()
        return base, RateSnapshot(base=base, quote=base, rate=Decimal("1"), source="identity"), True
    return target, snapshot, False


async def get_currency_settings(db: AsyncSession) -> dict[str, Any]:
    """站点币种配置（基准币种 + 默认结算币种 + 自动换算开关）。"""
    raw = await app_settings_service.get_setting(db, CURRENCY_SETTING_KEY, None)
    data: dict[str, Any] = dict(raw) if isinstance(raw, dict) else {}
    return {
        "baseCurrency": base_currency(),
        "defaultCurrency": await get_default_currency(db),
        "autoConvert": bool(data.get("autoConvert", data.get("auto_convert", True))),
    }


async def save_currency_settings(
    db: AsyncSession,
    *,
    default_currency: str | None = None,
    auto_convert: bool | None = None,
    updated_by: str | None = None,
) -> dict[str, Any]:
    """更新站点币种配置（只写 app_settings，不触碰商品价格口径）。"""
    raw = await app_settings_service.get_setting(db, CURRENCY_SETTING_KEY, None)
    data: dict[str, Any] = dict(raw) if isinstance(raw, dict) else {}
    if default_currency is not None:
        target = normalize_currency(default_currency)
        # 默认结算币种必须有可用汇率，否则 C 端汇总会立即报错
        await resolve_rate(db, base_currency(), target)
        data["defaultCurrency"] = target
    if auto_convert is not None:
        data["autoConvert"] = bool(auto_convert)
    data["updatedAt"] = datetime.now(UTC).replace(tzinfo=None, microsecond=0).isoformat()
    await app_settings_service.set_setting(db, CURRENCY_SETTING_KEY, data, updated_by=updated_by)
    return await get_currency_settings(db)


async def list_rates(db: AsyncSession, base: str | None = None) -> list[dict[str, Any]]:
    """列出汇率（默认只列当前定价基准币种的出向汇率），按目标币种排序。"""
    base_code = normalize_currency(base) if base else base_currency()
    rows = (
        (
            await db.execute(
                select(ORMCurrencyExchangeRate)
                .where(ORMCurrencyExchangeRate.base_currency == base_code)
                .order_by(ORMCurrencyExchangeRate.quote_currency)
            )
        )
        .scalars()
        .all()
    )
    return [_rate_to_dict(row) for row in rows]


def _rate_to_dict(row: ORMCurrencyExchangeRate) -> dict[str, Any]:
    return {
        "base_currency": row.base_currency,
        "quote_currency": row.quote_currency,
        "rate": str(row.rate),
        "source": row.source,
        "effective_from": row.effective_from.isoformat() if row.effective_from else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


async def upsert_rate(
    db: AsyncSession,
    quote_currency: str,
    rate: Decimal | str | float,
    *,
    base: str | None = None,
    source: str = "manual",
) -> dict[str, Any]:
    """写入/更新一条汇率（同币种对拒绝，避免自反噪声数据）。"""
    base_code = normalize_currency(base) if base else base_currency()
    quote_code = normalize_currency(quote_currency)
    if base_code == quote_code:
        raise APIError(ErrorCode.CURRENCY_UNSUPPORTED, message="Base and quote currency must differ.")
    try:
        value = Decimal(str(rate)).quantize(RATE_QUANT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError) as exc:
        raise APIError(ErrorCode.VALIDATION_ERROR, message="Exchange rate must be a positive decimal.") from exc
    if value <= 0:
        raise APIError(ErrorCode.VALIDATION_ERROR, message="Exchange rate must be greater than 0.")

    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    row = (
        await db.execute(
            select(ORMCurrencyExchangeRate).where(
                ORMCurrencyExchangeRate.base_currency == base_code,
                ORMCurrencyExchangeRate.quote_currency == quote_code,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = ORMCurrencyExchangeRate(
            base_currency=base_code,
            quote_currency=quote_code,
            rate=cast(Any, value),
            source=source,
            effective_from=cast(Any, now),
            created_at=cast(Any, now),
            updated_at=cast(Any, now),
        )
        db.add(row)
    else:
        row.rate = cast(Any, value)
        row.source = cast(Any, source)
        row.effective_from = cast(Any, now)
        row.updated_at = cast(Any, now)
    await db.flush()
    return _rate_to_dict(row)


async def delete_rate(db: AsyncSession, quote_currency: str, base: str | None = None) -> bool:
    """删除一条汇率（默认结算币种对应的汇率不允许删除，避免 C 端汇总直接报错）。"""
    base_code = normalize_currency(base) if base else base_currency()
    quote_code = normalize_currency(quote_currency)
    if quote_code == await get_default_currency(db):
        raise APIError(
            ErrorCode.CONFLICT_ERROR,
            message=f"Currency '{quote_code}' is the site default currency and cannot be removed.",
        )
    row = (
        await db.execute(
            select(ORMCurrencyExchangeRate).where(
                ORMCurrencyExchangeRate.base_currency == base_code,
                ORMCurrencyExchangeRate.quote_currency == quote_code,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        return False
    await db.delete(row)
    await db.flush()
    return True
