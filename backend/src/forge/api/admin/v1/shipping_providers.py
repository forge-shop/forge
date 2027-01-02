"""Admin 物流渠道管理 API（TM-12）。

- GET    /api/admin/v1/shipping-providers            渠道列表（凭证脱敏）+ 可选实现清单
- POST   /api/admin/v1/shipping-providers            新建渠道（或对已存在 code 做 upsert）
- PATCH  /api/admin/v1/shipping-providers/{code}     改名称 / 启停 / 优先级 / 凭证 / 配置
- POST   /api/admin/v1/shipping-providers/{code}/probe   只读探活 + 刷新配额快照
- DELETE /api/admin/v1/shipping-providers/{code}     软禁用（不物理删除，保留历史运单溯源）

权限：读走 ``shipments:view``，写走 ``shipments:manage``。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from forge.api.errors import APIError, ErrorCode
from forge.application.services.shipping import service
from forge.application.services.shipping.registry import get_shipping_registry
from forge.main.dependencies import get_db
from forge.main.rbac import require_permission

router = APIRouter()


class ProviderCreateRequest(BaseModel):
    """新建渠道：``code`` 必须对应一个已注册的适配器实现。"""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    name: str | None = Field(default=None, max_length=128)
    kind: str | None = Field(default=None, max_length=32)
    enabled: bool | None = None
    priority: int | None = Field(default=None, ge=1, le=1000)
    credentials: dict[str, str] | None = None
    config: dict[str, Any] | None = None


class ProviderUpdateRequest(BaseModel):
    """更新渠道：未传字段保持原值；``credentials`` 里空字符串表示"不修改"。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=128)
    kind: str | None = Field(default=None, max_length=32)
    enabled: bool | None = None
    priority: int | None = Field(default=None, ge=1, le=1000)
    credentials: dict[str, str] | None = None
    config: dict[str, Any] | None = None


def _registry_snapshot() -> dict[str, Any]:
    """已注册的实现清单，供后台「新增渠道」下拉使用。"""

    registry = get_shipping_registry()
    implementations: list[dict[str, Any]] = []
    for spec in registry.all_specs():
        implementation = registry.try_get(spec.code)
        implementations.append(
            {
                "code": spec.code,
                "name": spec.name,
                "kind": spec.kind,
                "description": spec.description,
                "docs_url": spec.docs_url,
                "capabilities": implementation.capabilities.to_dict() if implementation is not None else {},
            }
        )
    return {"implementations": implementations}


@router.get("/")
async def list_providers(
    admin: dict[str, object] = Depends(require_permission("shipments", "view")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """渠道列表：凭证只回显 ``is_set`` 与脱敏值，另附服务商声明的配置字段。"""

    registry = get_shipping_registry()
    rows = await service.list_provider_rows(db)
    items = [service.provider_row_to_dict(row, provider=registry.try_get(str(row.code))) for row in rows]
    payload = _registry_snapshot()
    payload["items"] = items
    payload["quota_warning_threshold"] = service.QUOTA_WARN_THRESHOLD
    payload["quota_stop_threshold"] = service.QUOTA_STOP_THRESHOLD
    return payload


@router.post("/")
async def create_provider(
    payload: ProviderCreateRequest,
    admin: dict[str, object] = Depends(require_permission("shipments", "manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """新建渠道；``code`` 没有对应适配器时直接拒绝（避免建出永远不可用的渠道）。"""

    registry = get_shipping_registry()
    provider = registry.try_get(payload.code)
    if provider is None:
        raise APIError(
            ErrorCode.VALIDATION_ERROR,
            message=f"No shipping adapter registered for code: {payload.code}",
        )
    row = await service.save_provider(
        db,
        code=payload.code,
        name=payload.name or provider.spec.name,
        kind=payload.kind or provider.spec.kind,
        enabled=payload.enabled,
        priority=payload.priority,
        credentials=payload.credentials,
        config=payload.config,
    )
    result = service.provider_row_to_dict(row, provider=provider)
    # 显式提交：get_db teardown 的 commit 在响应之后，写后立即读会读不到（§29）。
    await db.commit()
    return result


@router.patch("/{code}")
async def update_provider(
    code: str,
    payload: ProviderUpdateRequest,
    admin: dict[str, object] = Depends(require_permission("shipments", "manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """更新渠道配置；启用前会校验必填凭证是否齐全。"""

    registry = get_shipping_registry()
    provider = registry.try_get(code)
    if provider is None:
        raise APIError(ErrorCode.NOT_FOUND, message=f"Unknown shipping provider: {code}")
    row = await service.load_provider_row(db, code)
    if row is None:
        raise APIError(ErrorCode.NOT_FOUND, message=f"Shipping provider not registered: {code}")

    row = await service.save_provider(
        db,
        code=code,
        name=payload.name,
        kind=payload.kind,
        enabled=payload.enabled,
        priority=payload.priority,
        credentials=payload.credentials,
        config=payload.config,
    )
    if payload.enabled and not provider.configured(service.build_context(row)):
        missing = [key for key in provider.spec.configured_when if not service.build_context(row).credential(key)]
        raise APIError(
            ErrorCode.VALIDATION_ERROR,
            message=f"Cannot enable {code}: missing credentials {', '.join(missing) or 'unknown'}",
        )
    result = service.provider_row_to_dict(row, provider=provider)
    await db.commit()
    return result


@router.post("/{code}/probe")
async def probe_provider(
    code: str,
    admin: dict[str, object] = Depends(require_permission("shipments", "manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """只读探活：查询配额并写回快照，不产生计费。"""

    row = await service.load_provider_row(db, code)
    if row is None:
        raise APIError(ErrorCode.NOT_FOUND, message=f"Shipping provider not registered: {code}")
    result = await service.probe_provider(db, row)
    await db.commit()
    return result


@router.delete("/{code}")
async def disable_provider(
    code: str,
    admin: dict[str, object] = Depends(require_permission("shipments", "manage")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """软禁用渠道（不物理删除）：历史运单的 ``provider_code`` 溯源不受影响。"""

    row = await service.load_provider_row(db, code)
    if row is None:
        raise APIError(ErrorCode.NOT_FOUND, message=f"Shipping provider not registered: {code}")
    row.enabled = False  # type: ignore[assignment]
    row.updated_at = service._now()  # type: ignore[assignment]  # noqa: SLF001 - 与仓储层共用同一 UTC naive 口径
    await db.flush()
    result = {"code": row.code, "enabled": False}
    await db.commit()
    return result
