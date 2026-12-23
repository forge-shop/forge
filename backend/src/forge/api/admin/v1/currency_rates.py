"""Admin 汇率与币种配置 API（TM-04 多币种，运行期生效）。

- ``GET    /api/admin/v1/currency-rates``                       币种配置 + 汇率台账
- ``PUT    /api/admin/v1/currency-rates/settings``              默认结算币种 / 自动换算开关
- ``PUT    /api/admin/v1/currency-rates/{quote_currency}``      新增或更新一条汇率
- ``DELETE /api/admin/v1/currency-rates/{quote_currency}``      删除一条汇率

汇率台账 ``currency_exchange_rates`` 语义为 ``1 基准币种 = rate 目标币种``；写入即时
生效，无需发布或重启容器。默认结算币种必须存在可用汇率，否则拒绝保存（避免 C 端
购物车汇总直接 400）。
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from forge.application.services import currency_service
from forge.main.dependencies import get_db
from forge.main.rbac import require_permission

logger = logging.getLogger(__name__)

router = APIRouter()


class CurrencySettingsPayload(BaseModel):
    """站点币种配置保存。"""

    default_currency: str | None = Field(default=None, alias="defaultCurrency", min_length=3, max_length=3)
    auto_convert: bool | None = Field(default=None, alias="autoConvert")

    model_config = {"populate_by_name": True}


class ExchangeRatePayload(BaseModel):
    """单条汇率写入。"""

    rate: str = Field(min_length=1, max_length=40)
    source: str = Field(default="manual", max_length=50)


def _actor_id(claims: dict[str, Any]) -> str | None:
    return str(claims.get("sub")) if claims.get("sub") else None


async def _snapshot(db: AsyncSession) -> dict[str, Any]:
    settings = await currency_service.get_currency_settings(db)
    rates = await currency_service.list_rates(db)
    return {
        "config": settings,
        "rates": rates,
        "note": "rate 语义为 1 基准币种 = rate 目标币种；保存即时生效，订单按下单时的汇率快照固化。",
    }


@router.get("")
async def get_currency_rates(
    db: AsyncSession = Depends(get_db),
    claims: dict[str, Any] = Depends(require_permission("exchange_rate", "view")),
) -> dict[str, Any]:
    """当前币种配置与汇率台账。"""
    return await _snapshot(db)


@router.put("/settings")
async def update_currency_settings(
    payload: CurrencySettingsPayload,
    db: AsyncSession = Depends(get_db),
    claims: dict[str, Any] = Depends(require_permission("exchange_rate", "manage")),
) -> dict[str, Any]:
    """保存默认结算币种 / 自动换算开关。"""
    await currency_service.save_currency_settings(
        db,
        default_currency=payload.default_currency,
        auto_convert=payload.auto_convert,
        updated_by=_actor_id(claims),
    )
    await db.commit()
    logger.info(
        "currency settings updated by %s (default=%s)",
        _actor_id(claims),
        payload.default_currency,
    )
    return await _snapshot(db)


@router.put("/{quote_currency}")
async def upsert_exchange_rate(
    quote_currency: str,
    payload: ExchangeRatePayload,
    db: AsyncSession = Depends(get_db),
    claims: dict[str, Any] = Depends(require_permission("exchange_rate", "manage")),
) -> dict[str, Any]:
    """新增或更新一条汇率（同币种对拒绝）。"""
    saved = await currency_service.upsert_rate(
        db,
        quote_currency,
        payload.rate,
        source=payload.source or "manual",
    )
    await db.commit()
    logger.info("exchange rate %s updated by %s: %s", quote_currency.upper(), _actor_id(claims), saved["rate"])
    return {"rate": saved, **_snapshot_keys(await _snapshot(db))}


@router.delete("/{quote_currency}")
async def delete_exchange_rate(
    quote_currency: str,
    db: AsyncSession = Depends(get_db),
    claims: dict[str, Any] = Depends(require_permission("exchange_rate", "manage")),
) -> dict[str, Any]:
    """删除一条汇率（默认结算币种对应的汇率不允许删除）。"""
    removed = await currency_service.delete_rate(db, quote_currency)
    await db.commit()
    logger.info("exchange rate %s deleted by %s: %s", quote_currency.upper(), _actor_id(claims), removed)
    return {"deleted": removed, **_snapshot_keys(await _snapshot(db))}


def _snapshot_keys(snapshot: dict[str, Any]) -> dict[str, Any]:
    """去掉重复的说明字段，避免响应里出现两段 note。"""
    return {"config": snapshot["config"], "rates": snapshot["rates"]}
