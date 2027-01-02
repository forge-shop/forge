from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from forge.api.errors import APIError, ErrorCode
from forge.application.services.shipping import service as shipping_service
from forge.infrastructure.persistence.models import ORMShipment
from forge.infrastructure.persistence.repositories.shipment_repo import SQLAlchemyAdminShipmentRepository
from forge.main.dependencies import get_db
from forge.main.rbac import require_permission

router = APIRouter()


class AdminShipmentArchiveRequest(BaseModel):
    """批量归档（软删除）运单入参；单次上限 200，与订单/售后归档口径一致。"""

    model_config = ConfigDict(extra="forbid")

    shipment_ids: list[str] = Field(default_factory=list, max_length=200)


@router.get("/")
async def list_shipments(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = Query(default=None, alias="status"),
    keyword: str | None = Query(default=None, max_length=200),
    archived: bool = Query(default=False),
    admin: dict[str, object] = Depends(require_permission("shipments", "view")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """后台运单分页列表（默认剔除已归档；?archived=true 时只列已归档），支持状态与关键词筛选。"""
    repo = SQLAlchemyAdminShipmentRepository()
    return await repo.list_admin_shipments(
        db,
        status=status.strip().lower() if status and status.strip() else None,
        keyword=keyword.strip() if keyword and keyword.strip() else None,
        page=page,
        page_size=page_size,
        archived=archived,
    )


@router.post("/archive")
async def archive_shipments(
    payload: AdminShipmentArchiveRequest,
    admin: dict[str, object] = Depends(require_permission("shipments", "archive")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """批量归档（软删除）运单：从后台列表中隐去，不物理删除，可逆。"""
    ids = [s.strip() for s in payload.shipment_ids if s and s.strip()]
    if not ids:
        raise APIError(ErrorCode.VALIDATION_ERROR, message="shipment_ids cannot be empty.")
    repo = SQLAlchemyAdminShipmentRepository()
    result_data = await repo.archive_shipments(db, ids)
    # 显式提交：get_db 依赖的 commit 在响应发送之后才执行，写后立即读会读不到新值（§29）。
    await db.commit()
    return result_data


@router.delete("/{shipment_id}")
async def archive_shipment(
    shipment_id: str,
    admin: dict[str, object] = Depends(require_permission("shipments", "archive")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """单条归档（软删除）运单；运单不存在时返回 404。"""
    repo = SQLAlchemyAdminShipmentRepository()
    result = await repo.archive_shipments(db, [shipment_id])
    if result["archived"] == 0 and result["missing"]:
        raise APIError(ErrorCode.INVALID_ID, message="Shipment does not exist.")
    # 显式提交：get_db 依赖的 commit 在响应发送之后才执行，写后立即读会读不到新值（§29）。
    await db.commit()
    return result


@router.post("/unarchive")
async def unarchive_shipments(
    payload: AdminShipmentArchiveRequest,
    admin: dict[str, object] = Depends(require_permission("shipments", "archive")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """批量取消归档（恢复）运单：重新纳入后台列表；单条与批量同口径。"""
    ids = [s.strip() for s in payload.shipment_ids if s and s.strip()]
    if not ids:
        raise APIError(ErrorCode.VALIDATION_ERROR, message="shipment_ids cannot be empty.")
    repo = SQLAlchemyAdminShipmentRepository()
    result_data = await repo.unarchive_shipments(db, ids)
    # 显式提交：get_db 依赖的 commit 在响应发送之后才执行，写后立即读会读不到新值（§29）。
    await db.commit()
    return result_data


class AdminShipmentTrackRequest(BaseModel):
    """轨迹刷新入参：refresh=True 走实时查询（每单号扣 1 额度），默认只读缓存（免费）。"""

    model_config = ConfigDict(extra="forbid")

    refresh: bool = False


@router.post("/{shipment_id}/track")
async def track_shipment(
    shipment_id: str,
    payload: AdminShipmentTrackRequest | None = None,
    admin: dict[str, object] = Depends(require_permission("shipments", "view")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """手动刷新单条运单轨迹；渠道不可用时返回 degraded 而非报错。"""

    try:
        shipment_uuid = UUID(shipment_id)
    except (TypeError, ValueError) as exc:
        raise APIError(ErrorCode.INVALID_ID, message="Invalid shipment id.") from exc
    result = await db.execute(select(ORMShipment).where(ORMShipment.id == shipment_uuid))
    shipment = result.scalars().first()
    if shipment is None:
        raise APIError(ErrorCode.NOT_FOUND, message="Shipment does not exist.")
    outcome = await shipping_service.sync_shipment(
        db,
        shipment,
        refresh=bool(payload.refresh) if payload is not None else False,
    )
    outcome["shipment_id"] = str(shipment.id)
    # 显式提交：先取结果再提交，避免客户端读到旧值（§29）。
    await db.commit()
    return outcome
