"""物流轨迹回调统一入口（TM-12）。

为什么独立前缀
-------------
``api/v1/webhooks.py`` 已有 ``POST /api/v1/webhooks/{channel}``（支付渠道回调），
物流回调若放在 ``/webhooks/shipping/xxx`` 会被该路由把 ``shipping`` 当成 channel 抢走。
因此这里使用 ``/api/shipping-webhooks/{provider_code}``，互不干扰。

验签约定
-------
必须读取**原始字节**：17TRACK 的签名是 ``sha256(raw_body + "/" + api_key)``，
路由若声明 Pydantic body 模型，序列化往返会改变空白符导致验签永远失败。
因此签名只接收 ``Request``，验签在适配器内部完成。
"""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from forge.api.errors import APIError, ErrorCode
from forge.application.services.shipping import service
from forge.main.dependencies import get_db

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/shipping-webhooks", tags=["Shipping Webhooks"])


@router.post("/{provider_code}")
async def receive_shipping_webhook(
    provider_code: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """接收轨迹推送；验签失败返回 403（服务商会重试），未知渠道返回 404。"""

    raw_body = await request.body()
    headers = {key.lower(): value for key, value in request.headers.items()}
    payload: dict[str, Any] = {}
    if raw_body:
        try:
            parsed = json.loads(raw_body)
            if isinstance(parsed, dict):
                payload = parsed
        except (json.JSONDecodeError, UnicodeDecodeError):
            # 结构不认识也要返回 200，避免服务商无意义重试；验签已在适配器内先判定
            logger.warning("Shipping webhook from %s is not valid JSON", provider_code)
    try:
        result = await service.handle_webhook(
            db,
            provider_code,
            raw_body=raw_body,
            headers=headers,
            payload=payload,
        )
    except KeyError as exc:
        raise APIError(ErrorCode.NOT_FOUND, message=str(exc).strip("'\"")) from exc
    except PermissionError as exc:
        raise APIError(ErrorCode.FORBIDDEN, message=str(exc)) from exc
    # 显式提交：先取结果再提交，保证服务商重试时能读到已落库的事件（§29）。
    await db.commit()
    return {"code": 0, **result}
