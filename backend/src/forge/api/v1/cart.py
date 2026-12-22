"""C-end Cart API - 购物车（列表/加购/改数量/删除/清空）。

- 依赖 C 端 JWT（auth.get_current_user），owner 由 token 内 email 反查 users.id
- 前端契约（portal-web useApi / stores/cart）：
  GET    /cart/items          -> {items: [...]}
  POST   /cart/items          -> cart item（同商品重复加购自动合并数量）
  PUT    /cart/items/{id}     -> cart item（quantity 1..999）
  DELETE /cart/items/{id}     -> 204
  DELETE /cart/items          -> 204（清空）
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from forge.api.errors import APIError, ErrorCode
from forge.api.v1.auth import get_current_user
from forge.application.services import currency_service, tax_service
from forge.infrastructure.persistence.models import ORMCartItem, ORMProduct
from forge.infrastructure.persistence.repositories.cart_repo import SQLAlchemyCartRepository
from forge.infrastructure.persistence.repositories.product_repo import SQLAlchemyProductRepository
from forge.infrastructure.persistence.repositories.user_repo import SQLAlchemyUserRepository
from forge.infrastructure.site_config_service import get_free_shipping_threshold
from forge.main.dependencies import get_db

router = APIRouter(prefix="/cart", tags=["C-end Cart"])

FREE_SHIPPING_THRESHOLD = 50  # 保留常量仅作类型引用/文档，实际值由 get_free_shipping_threshold 读取（app_settings）
FLAT_SHIPPING = 5
MAX_QUANTITY = 999


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class CartItemIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    product_id: int = Field(gt=0)
    quantity: int = Field(default=1, ge=1, le=MAX_QUANTITY)
    name: str | None = Field(default=None, max_length=500)
    price: float | None = None
    image: str | None = Field(default=None, max_length=1000)


class CartItemUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    quantity: int = Field(ge=1, le=MAX_QUANTITY)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _current_owner_id(
    claims: dict[str, object],
    db: AsyncSession,
) -> UUID:
    """按 token email 反查 users.id；用户不存在视为未授权。"""
    email = str(claims.get("sub") or "")
    if not email:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="UNAUTHORIZED")
    user = await SQLAlchemyUserRepository.get_by_email(db, email)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="UNAUTHORIZED")
    return cast(UUID, user.id)


def _product_image(product: ORMProduct) -> str | None:
    images: list[Any] = cast(list[Any], product.images or [])
    if not images:
        return None
    first = images[0]
    if isinstance(first, dict):
        return str(first.get("url") or "")
    return str(first)


def _cart_item_dict(
    item: ORMCartItem,
    snapshot: currency_service.RateSnapshot | None = None,
) -> dict[str, Any]:
    """购物车行结构。``snapshot`` 为空时按定价基准币种原样返回。"""
    base_price = Decimal(str(item.price))
    quantity = int(item.quantity)
    base_subtotal = base_price * quantity
    if snapshot is None:
        price, subtotal = base_price, base_subtotal
    else:
        price = currency_service.convert_amount(base_price, snapshot)
        subtotal = currency_service.convert_amount(base_subtotal, snapshot)
    return {
        "id": str(item.id),
        "product_id": int(item.product_id),
        "name": item.name,
        "price": float(price),
        "quantity": quantity,
        "image": item.image,
        "subtotal": float(subtotal),
        "base_price": float(base_price),
        "base_subtotal": float(base_subtotal),
    }


async def _product_categories(db: AsyncSession, items: list[ORMCartItem]) -> dict[int, str]:
    """取购物车商品的类目，用于匹配税率档（类目粒度税率）。"""
    ids = [int(i.product_id) for i in items if i.product_id is not None]
    if not ids:
        return {}
    rows = (await db.execute(select(ORMProduct.id, ORMProduct.category).where(ORMProduct.id.in_(ids)))).all()
    return {int(r[0]): str(r[1] or "") for r in rows}


async def _cart_summary(
    db: AsyncSession,
    items: list[ORMCartItem],
    free_shipping_threshold: Decimal | None,
    *,
    country: str | None = None,
    region: str | None = None,
    currency: str | None = None,
) -> dict[str, Any]:
    """购物车金额汇总（多币种）。

    口径：**先按定价基准币种计算，再逐项换算到结算币种**——运费阈值、税率表、
    商品价格都锚定基准币种，换算只发生在展示层；总额由换算后的分项相加得出，
    保证明细可加总一致。
    """
    settlement_currency, snapshot, rate_missing = await currency_service.resolve_settlement_lenient(db, currency)
    base_subtotal = sum((Decimal(str(i.price)) * Decimal(int(i.quantity)) for i in items), Decimal("0"))
    threshold = Decimal(str(free_shipping_threshold)) if free_shipping_threshold is not None else None
    free_shipping = threshold is not None and threshold > 0 and base_subtotal > threshold
    base_shipping = Decimal("0") if free_shipping else Decimal(str(FLAT_SHIPPING))
    # 税费按辖区（国家/州省）+ 商品类目命中静态税率表；下单时以收货地址再精算并落快照
    categories = await _product_categories(db, items)
    tax_lines = [(categories.get(int(i.product_id)), Decimal(str(i.price)) * Decimal(int(i.quantity))) for i in items]
    tax_result = await tax_service.calculate_tax(
        db,
        country=country,
        region=region,
        lines=tax_lines,
        shipping=base_shipping,
    )
    base_tax = Decimal(str(tax_result.tax_amount))
    subtotal = currency_service.convert_amount(base_subtotal, snapshot)
    shipping_cost = currency_service.convert_amount(base_shipping, snapshot)
    tax_amount = currency_service.convert_amount(base_tax, snapshot)
    total = subtotal + shipping_cost if tax_result.inclusive else subtotal + shipping_cost + tax_amount
    total = currency_service.quantize_amount(total, settlement_currency)
    return {
        "items": [_cart_item_dict(i, snapshot) for i in items],
        "subtotal": float(subtotal),
        "shipping_cost": float(shipping_cost),
        "tax": float(tax_amount),
        "tax_rate": float(tax_result.rate),
        "tax_name": tax_result.name,
        "tax_label": tax_result.label,
        "tax_jurisdiction": tax_result.jurisdiction,
        "tax_inclusive": tax_result.inclusive,
        "total": float(total),
        "currency": settlement_currency,
        "base_currency": snapshot.base,
        "exchange_rate": float(snapshot.rate),
        "exchange_rate_source": snapshot.source,
        "exchange_rate_missing": rate_missing,
        "base_subtotal": float(base_subtotal),
        "base_shipping_cost": float(base_shipping),
        "base_tax": float(base_tax),
        "item_count": sum(int(i.quantity) for i in items),
    }


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/items")
async def get_cart(
    country: str | None = Query(default=None, max_length=2, description="收货国家 ISO-2，用于计税"),
    region: str | None = Query(default=None, max_length=50, description="州/省代码，用于计税"),
    currency: str | None = Query(default=None, max_length=3, description="结算币种 ISO-3，缺省取站点默认"),
    user_claims: dict[str, object] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """当前用户购物车内容与金额汇总（含按辖区计算的税费，按结算币种换算）。"""
    owner_id = await _current_owner_id(user_claims, db)
    items = await SQLAlchemyCartRepository.list_by_user(db, owner_id)
    free_shipping_threshold = await get_free_shipping_threshold(db)
    return await _cart_summary(db, items, free_shipping_threshold, country=country, region=region, currency=currency)


@router.post("/items")
async def add_cart_item(
    payload: CartItemIn,
    user_claims: dict[str, object] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """加购：价格/名称/主图以服务端商品快照为准，重复商品自动累加数量。"""
    owner_id = await _current_owner_id(user_claims, db)
    product = await SQLAlchemyProductRepository.get_by_id(db, payload.product_id)
    if product is None or (product.status or "").lower() != "active":
        raise APIError(ErrorCode.PRODUCT_UNAVAILABLE, message="Product is not available for purchase.")
    item = await SQLAlchemyCartRepository.add_item(
        db,
        owner_id,
        {
            "id": int(product.id),
            "name": product.name,
            "price": float(product.price),
            "image": _product_image(product),
        },
        payload.quantity,
    )
    await db.commit()
    return _cart_item_dict(item)


@router.put("/items/{item_id}")
async def update_cart_item(
    item_id: str,
    payload: CartItemUpdate,
    user_claims: dict[str, object] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    owner_id = await _current_owner_id(user_claims, db)
    try:
        parsed = UUID(item_id)
    except ValueError:
        raise APIError(ErrorCode.CART_ITEM_NOT_FOUND, message="Cart item does not exist.") from None
    item = await SQLAlchemyCartRepository.get_for_user(db, owner_id, parsed)
    if item is None:
        raise APIError(ErrorCode.CART_ITEM_NOT_FOUND, message="Cart item does not exist.")
    updated = await SQLAlchemyCartRepository.update_quantity(db, owner_id, parsed, payload.quantity)
    if updated is None:
        raise APIError(ErrorCode.CART_ITEM_NOT_FOUND, message="Cart item does not exist.")
    await db.commit()
    return _cart_item_dict(updated)


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_cart_item(
    item_id: str,
    user_claims: dict[str, object] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    owner_id = await _current_owner_id(user_claims, db)
    try:
        parsed = UUID(item_id)
    except ValueError:
        raise APIError(ErrorCode.CART_ITEM_NOT_FOUND, message="Cart item does not exist.") from None
    item = await SQLAlchemyCartRepository.get_for_user(db, owner_id, parsed)
    if item is None:
        raise APIError(ErrorCode.CART_ITEM_NOT_FOUND, message="Cart item does not exist.")
    await SQLAlchemyCartRepository.remove(db, owner_id, parsed)
    await db.commit()


@router.delete("/items", status_code=status.HTTP_204_NO_CONTENT)
async def clear_cart(
    user_claims: dict[str, object] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    owner_id = await _current_owner_id(user_claims, db)
    await SQLAlchemyCartRepository.clear_for_user(db, owner_id)
    await db.commit()
