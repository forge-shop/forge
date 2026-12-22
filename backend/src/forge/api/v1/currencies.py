"""多币种目录 API（TM-04）：给前端币种切换器提供基准币种、默认结算币种与可用汇率。

只读接口，不含任何资金计算：实际下单换算在 ``order_repo.create_order`` 内按严格汇率
（缺汇率直接拒绝）执行，本接口给前端做展示与选择用。
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from forge.application.services import currency_service
from forge.main.dependencies import get_db

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/currencies")
async def list_currencies(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """可用结算币种列表（基准币种恒在首位，其余按币种代码排序）。"""
    settings = await currency_service.get_currency_settings(db)
    rates = await currency_service.list_rates(db)
    base = str(settings["baseCurrency"])
    default = str(settings["defaultCurrency"])
    currencies: list[dict[str, Any]] = [
        {
            "code": base,
            "rate": "1",
            "decimals": currency_service.decimals_for(base),
            "isBase": True,
            "isDefault": default == base,
            "source": "base",
        }
    ]
    for row in rates:
        code = str(row["quote_currency"])
        currencies.append(
            {
                "code": code,
                "rate": str(row["rate"]),
                "decimals": currency_service.decimals_for(code),
                "isBase": False,
                "isDefault": default == code,
                "source": row["source"],
            }
        )
    return {
        "baseCurrency": base,
        "defaultCurrency": default,
        "autoConvert": settings["autoConvert"],
        "currencies": currencies,
        "note": "rate 语义为 1 基准币种 = rate 目标币种；下单按订单落库汇率快照换算并固化，后续调价不影响历史订单。",
    }
