"""SQLAlchemy ORM models — auto-mapped tables.

实际表结构由 Alembic 迁移管理，此文件仅声明 SQLAlchemy 映射类。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

__all__ = [
    "Base",
    "ORMProduct",
    "ORMProductVariant",
    "ORMProductCategory",
    "ORMBrand",
    "ORMProductType",
    "ORMProductTypeSpec",
    "ORMProductSpecKey",
    "ORMProductSpecValue",
    "ORMVariantSpec",
    "ORMSupplier",
    "ORMSupplierCredential",
    "ORMSupplierSyncLog",
    "ORMUser",
    "ORMAdminUser",
    "ORMRole",
    "ORMCartItem",
    "ORMOrderItem",
    "ORMOrder",
    "ORMShipment",
    "ORMReturnRequest",
    "ORMReturnItem",
    "ORMSiteProfile",
    "ORMResource",
    "ORMResourceRef",
    "ORMAppSetting",
    "ORMCurrencyExchangeRate",
    "ORMAIConversation",
    "ORMAIMessage",
    "ORMAIUsageDaily",
    "ORMAIHandoffRequest",
]


class Base(DeclarativeBase):
    pass


class ORMProduct(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price > 0", name="ck_products_price_positive"),
        CheckConstraint("inventory >= 0", name="ck_products_inventory_nonneg"),
        CheckConstraint(
            "status IN ('draft','active','inactive','deleted')",
            name="ck_products_status",
        ),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    sku = Column(String(100), nullable=False, unique=True)
    slug = Column(String(500), nullable=False, unique=True)
    name = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    ai_description = Column(Text, nullable=True)
    name_translations = Column(JSONB, nullable=False, default=dict)
    description_translations = Column(JSONB, nullable=False, default=dict)
    price = Column(Numeric(12, 2), nullable=False)
    cost = Column(Numeric(12, 2), nullable=False)
    category = Column(String(50), nullable=False, index=True)
    category_id = Column(BigInteger, nullable=True, index=True)
    brand = Column(String(255), nullable=True)
    brand_id = Column(BigInteger, nullable=True, index=True)
    product_type_id = Column(BigInteger, nullable=True, index=True)
    breed_groups: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    suitable_for = Column(JSONB, nullable=False, default=dict)
    tags: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    inventory = Column(Integer, nullable=False, default=0)
    status = Column(String(20), nullable=False, default="draft", index=True)
    images = Column(JSONB, nullable=False, default=list)
    attributes = Column(JSONB, nullable=False, default=dict)
    is_new = Column(Boolean, nullable=False, default=False, server_default="false")
    is_recommend = Column(Boolean, nullable=False, default=False, server_default="false")
    sort_order = Column(Integer, nullable=False, default=0, server_default="0")
    sales = Column(Integer, nullable=False, default=0, server_default="0")
    audit_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", server_default="pending")
    audit_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    audit_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    audited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # 履约模式：self=自采购（下单扣减本地库存）/ dropship=一件代发（不占本地库存）
    fulfillment_mode = Column(String(20), nullable=False, default="self", server_default="self", index=True)
    supplier_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    supplier_sku = Column(String(100), nullable=True)
    supplier_product_id = Column(String(128), nullable=True, index=True)
    rating = Column(Float, nullable=False, default=0.0)
    review_count = Column(Integer, nullable=False, default=0)
    is_ai_generated = Column(Boolean, nullable=False, default=False)
    region_availability: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    seo_title = Column(String(500), nullable=True)
    seo_description = Column(Text, nullable=True)
    seo_keywords: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    # 商品详情块（结构化详情：图文块 / 富文本块 / 规格表 / FAQ），PRODUCT-DETAIL-BLOCKS
    detail_blocks = Column(JSONB, nullable=False, default=list, server_default="'[]'::jsonb")
    # 详情块多语言（Shopify 字段级模型）：detail_blocks 为基准语言块，本列为 {locale: [blocks]} 覆盖
    detail_blocks_translations = Column(JSONB, nullable=False, default=dict, server_default="'{}'::jsonb")
    # SEO 多语言：seo_* 为基准语言，本列为 {locale: {title, description, keywords[]}} 覆盖
    seo_translations = Column(JSONB, nullable=False, default=dict, server_default="'{}'::jsonb")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "sku": self.sku,
            "slug": self.slug,
            "name": self.name,
            "description": self.description,
            "ai_description": self.ai_description,
            "name_translations": self.name_translations or {},
            "description_translations": self.description_translations or {},
            "price": float(self.price) if self.price else 0,
            "cost": float(self.cost) if self.cost else 0,
            "category": self.category,
            "category_id": self.category_id,
            "brand": self.brand,
            "brand_id": self.brand_id,
            "product_type_id": self.product_type_id,
            "breed_groups": self.breed_groups or [],
            "suitable_for": self.suitable_for or {},
            "tags": self.tags or [],
            "inventory": self.inventory,
            "status": self.status or "draft",
            "images": self.images or [],
            "is_new": bool(self.is_new),
            "is_recommend": bool(self.is_recommend),
            "sort_order": self.sort_order or 0,
            "sales": self.sales or 0,
            "audit_status": self.audit_status or "pending",
            "audit_reason": self.audit_reason,
            "audit_by": self.audit_by,
            "audited_at": self.audited_at.isoformat() if self.audited_at else None,
            "attributes": self.attributes or {},
            "fulfillment_mode": self.fulfillment_mode or "self",
            "supplier_id": str(self.supplier_id) if self.supplier_id else None,
            "supplier_sku": self.supplier_sku,
            "supplier_product_id": self.supplier_product_id,
            "rating": self.rating or 0.0,
            "review_count": self.review_count or 0,
            "is_ai_generated": bool(self.is_ai_generated),
            "region_availability": self.region_availability or [],
            "seo_title": self.seo_title,
            "seo_description": self.seo_description,
            "seo_keywords": self.seo_keywords or [],
            "detail_blocks": self.detail_blocks or [],
            "detail_blocks_translations": self.detail_blocks_translations or {},
            "seo_translations": self.seo_translations or {},
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ORMProductVariant(Base):
    """商品变体表（P2-1 变体管理）。"""

    __tablename__ = "product_variants"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    product_id = Column(
        BigInteger,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sku = Column(String(100), nullable=False, unique=True)
    name = Column(String(255), nullable=False)
    # 变体展示名多语言（Shopify 字段级模型）：name 为基准语言，本列为 {locale: name} 覆盖
    name_translations = Column(JSONB, nullable=False, default=dict, server_default="'{}'::jsonb")
    attributes = Column(JSONB, nullable=False, default=dict)
    # 变体属性值多语言（Shopify 字段级模型）：attributes 为基准语言（key/value 均基准），
    # 本列为 {locale: {key: localized_value}} 覆盖属性值；属性键以基准语言录入
    attributes_translations = Column(JSONB, nullable=False, default=dict, server_default="'{}'::jsonb")
    price = Column(Numeric(12, 2), nullable=True)
    cost = Column(Numeric(12, 2), nullable=True)
    inventory = Column(Integer, nullable=False, default=0)
    low_stock_threshold = Column(Integer, nullable=True)
    status = Column(String(20), nullable=False, default="active", index=True)
    is_default = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "product_id": str(self.product_id) if self.product_id else None,
            "sku": self.sku,
            "name": self.name,
            "name_translations": self.name_translations or {},
            "attributes": self.attributes or {},
            "attributes_translations": self.attributes_translations or {},
            "price": float(self.price) if self.price else None,
            "cost": float(self.cost) if self.cost else None,
            "inventory": self.inventory or 0,
            "low_stock_threshold": self.low_stock_threshold,
            "status": self.status or "active",
            "is_default": bool(self.is_default),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ORMProductCategory(Base):
    """商品分类树（一级/二级，parent_id 自关联，预留三级）。"""

    __tablename__ = "product_categories"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    parent_id = Column(
        BigInteger,
        ForeignKey("product_categories.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    name = Column(String(100), nullable=False)
    slug = Column(String(150), nullable=False, unique=True)
    icon = Column(String(500), nullable=True)
    sort = Column(Integer, nullable=False, default=0)
    status = Column(String(20), nullable=False, default="active")
    level = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "parent_id": self.parent_id,
            "name": self.name,
            "slug": self.slug,
            "icon": self.icon,
            "sort": self.sort or 0,
            "status": self.status or "active",
            "level": self.level or 1,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ORMBrand(Base):
    """轻量品牌表。"""

    __tablename__ = "brands"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, unique=True)
    logo = Column(String(500), nullable=True)
    show_status = Column(Boolean, nullable=False, default=True)
    sort = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "logo": self.logo,
            "show_status": bool(self.show_status),
            "sort": self.sort or 0,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ORMProductType(Base):
    """商品类型（规格模板头）。"""

    __tablename__ = "product_types"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, unique=True)
    status = Column(String(20), nullable=False, default="active")
    sort = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "status": self.status or "active",
            "sort": self.sort or 0,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ORMProductTypeSpec(Base):
    """商品类型 → 规格键模板。"""

    __tablename__ = "product_type_specs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    product_type_id = Column(
        BigInteger,
        ForeignKey("product_types.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    spec_key = Column(String(50), nullable=False)
    sort = Column(Integer, nullable=False, default=0)
    __table_args__ = (UniqueConstraint("product_type_id", "spec_key", name="uq_product_type_specs_type_key"),)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "product_type_id": self.product_type_id,
            "spec_key": self.spec_key,
            "sort": self.sort or 0,
        }


class ORMProductSpecKey(Base):
    """SPU 实际使用的规格键（从类型模板带出，可增删）。"""

    __tablename__ = "product_spec_keys"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    product_id = Column(
        BigInteger,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    spec_key = Column(String(50), nullable=False)
    sort = Column(Integer, nullable=False, default=0)
    __table_args__ = (UniqueConstraint("product_id", "spec_key", name="uq_product_spec_keys_product_key"),)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "product_id": self.product_id,
            "spec_key": self.spec_key,
            "sort": self.sort or 0,
        }


class ORMProductSpecValue(Base):
    """规格键下的可选值。"""

    __tablename__ = "product_spec_values"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    spec_key_id = Column(
        BigInteger,
        ForeignKey("product_spec_keys.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    value = Column(String(100), nullable=False)
    sort = Column(Integer, nullable=False, default=0)
    __table_args__ = (UniqueConstraint("spec_key_id", "value", name="uq_product_spec_values_key_value"),)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "spec_key_id": self.spec_key_id,
            "value": self.value,
            "sort": self.sort or 0,
        }


class ORMVariantSpec(Base):
    """变体 ↔ 规格值关联（决定 SKU 组合）。"""

    __tablename__ = "variant_specs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    variant_id = Column(
        "variant_id",
        UUID(as_uuid=True),
        ForeignKey("product_variants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    spec_key_id = Column(
        BigInteger,
        ForeignKey("product_spec_keys.id", ondelete="CASCADE"),
        nullable=False,
    )
    spec_value_id = Column(
        BigInteger,
        ForeignKey("product_spec_values.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    __table_args__ = (UniqueConstraint("variant_id", "spec_key_id", name="uq_variant_specs_variant_key"),)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "variant_id": str(self.variant_id) if self.variant_id else None,
            "spec_key_id": self.spec_key_id,
            "spec_value_id": self.spec_value_id,
        }


class ORMSupplier(Base):
    """供应商表（P1 落地，products.supplier_id 届时补外键）。"""

    __tablename__ = "suppliers"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    name = Column(String(255), nullable=False, unique=True)
    contact_email = Column(String(320), nullable=True)
    contact_phone = Column(String(50), nullable=True)
    integration_type = Column(String(32), nullable=False, default="manual")
    provider_code = Column(String(64), nullable=True, index=True)
    config = Column(JSONB, nullable=False, default=dict)
    shipping_regions: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    default_currency = Column(String(10), nullable=False, default="USD")
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "name": self.name,
            "contact_email": self.contact_email,
            "contact_phone": self.contact_phone,
            "integration_type": self.integration_type or "manual",
            "provider_code": self.provider_code,
            "config": self.config or {},
            "shipping_regions": self.shipping_regions or [],
            "default_currency": self.default_currency or "USD",
            "is_active": bool(self.is_active),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ORMSupplierCredential(Base):
    """供应商凭据表（P2-5：Access Token / OAuth2.0 PKCE）。"""

    __tablename__ = "supplier_credentials"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    supplier_id = Column(
        UUID(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider_code = Column(String(64), nullable=False)
    auth_type = Column(String(16), nullable=False, default="token")
    access_token = Column(Text, nullable=True)
    refresh_token = Column(Text, nullable=True)
    token_type = Column(String(32), nullable=True)
    expires_at = Column(DateTime(timezone=False), nullable=True)
    oauth_state = Column(String(128), nullable=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "supplier_id": str(self.supplier_id) if self.supplier_id else None,
            "provider_code": self.provider_code,
            "auth_type": self.auth_type or "token",
            "has_access_token": bool(self.access_token),
            "has_refresh_token": bool(self.refresh_token),
            "token_type": self.token_type,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "oauth_state": self.oauth_state,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ORMSupplierSyncLog(Base):
    """供应商同步日志表（P2-5：手动/定时同步记录）。"""

    __tablename__ = "supplier_sync_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    supplier_id = Column(
        UUID(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider_code = Column(String(64), nullable=False)
    trigger_type = Column(String(16), nullable=False, default="manual")
    status = Column(String(16), nullable=False, default="running")
    items_total = Column(Integer, nullable=False, default=0)
    items_imported = Column(Integer, nullable=False, default=0)
    items_updated = Column(Integer, nullable=False, default=0)
    error = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    finished_at = Column(DateTime(timezone=False), nullable=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "supplier_id": str(self.supplier_id) if self.supplier_id else None,
            "provider_code": self.provider_code,
            "trigger_type": self.trigger_type or "manual",
            "status": self.status or "running",
            "items_total": self.items_total or 0,
            "items_imported": self.items_imported or 0,
            "items_updated": self.items_updated or 0,
            "error": self.error,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
        }


class ORMUser(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    email = Column(String(320), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    name = Column(String(200), nullable=False)
    phone = Column(String(50), nullable=True, index=True)
    role = Column(String(20), nullable=False, default="customer")
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")


class ORMAuthRefreshToken(Base):
    """C 端 refresh token 台账（TM-05）。

    仅保存 refresh token 的 ``jti`` 与元数据，不落令牌原文：
    - ``jti`` 唯一，配合 JWT 内的 ``jti`` 声明做白名单校验；
    - ``revoked_at`` 非空表示已轮换 / 已登出；再次使用即判定重放；
    - ``replaced_by`` 串联轮换链，便于审计会话族。
    """

    __tablename__ = "auth_refresh_tokens"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    jti = Column(String(64), nullable=False, unique=True, index=True)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    email = Column(String(320), nullable=False)
    role = Column(String(20), nullable=False, default="customer")
    expires_at = Column(DateTime(timezone=False), nullable=False)
    revoked_at = Column(DateTime(timezone=False), nullable=True)
    replaced_by = Column(String(64), nullable=True)
    user_agent = Column(String(300), nullable=True)
    ip = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")


class ORMPetProfile(Base):
    """C 端宠物档案（映射 pet_profiles 表，migration 已建）。"""

    __tablename__ = "pet_profiles"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    owner_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    breed = Column(String(100), nullable=False, default="UNKNOWN")
    breed_custom = Column(String(200), nullable=True)
    birthday = Column(DateTime(timezone=False), nullable=True)
    weight = Column(Float, nullable=True)
    gender = Column(String(20), nullable=False, default="UNKNOWN")
    spayed_neutered = Column(Boolean, nullable=False, default=False)
    health_notes: Mapped[list[str] | None] = mapped_column(ARRAY(Text), nullable=True)
    allergies: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    lifecycle = Column(String(50), nullable=False, default="UNKNOWN")
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "owner_id": str(self.owner_id),
            "name": self.name,
            "breed": self.breed,
            "breed_custom": self.breed_custom,
            "birthday": self.birthday.isoformat() if self.birthday else None,
            "weight": self.weight,
            "gender": self.gender,
            "spayed_neutered": self.spayed_neutered,
            "health_notes": self.health_notes or [],
            "allergies": self.allergies or [],
            "lifecycle": self.lifecycle,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ORMAdminUser(Base):
    __tablename__ = "admin_users"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    email = Column(String(320), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    display_name = Column(String(200), nullable=False)
    role = Column(String(64), nullable=False, default="super_admin", server_default="super_admin")
    # 兼容旧代码：新逻辑以 admin_user_roles 多对多为准，role 字段保留首个角色名
    # 列宽 64 覆盖 roles.name（VARCHAR(50)）并留余量，避免角色名回写时截断报错（TM-18）
    roles: Mapped[list[ORMRole]] = relationship(
        "ORMRole",
        secondary="admin_user_roles",
        lazy="selectin",
    )
    is_active = Column(Boolean, nullable=False, default=True)
    last_login_at = Column(DateTime(timezone=False), nullable=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")


class ORMRole(Base):
    __tablename__ = "roles"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    name = Column(String(50), nullable=False, unique=True)
    display_name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    is_system = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    permissions: Mapped[list[ORMPermission]] = relationship(
        "ORMPermission",
        secondary="role_permissions",
        lazy="selectin",
    )


class ORMPermission(Base):
    """权限点（code 形如 resource:action，如 products:view）。"""

    __tablename__ = "permissions"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    code = Column(String(100), nullable=False, unique=True)
    display_name = Column(String(200), nullable=False)
    module = Column(String(50), nullable=False)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")


class ORMRolePermission(Base):
    """角色-权限多对多关联。"""

    __tablename__ = "role_permissions"

    role_id = Column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="CASCADE"),
        primary_key=True,
    )
    permission_id = Column(
        UUID(as_uuid=True),
        ForeignKey("permissions.id", ondelete="CASCADE"),
        primary_key=True,
    )


class ORMAdminUserRole(Base):
    """管理员-角色多对多关联。"""

    __tablename__ = "admin_user_roles"

    admin_user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("admin_users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    role_id = Column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="CASCADE"),
        primary_key=True,
    )


class ORMCartItem(Base):
    __tablename__ = "cart_items"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    product_id = Column(BigInteger, ForeignKey("products.id"), nullable=False, index=True)
    name = Column(String(500), nullable=False)
    price = Column(Numeric(12, 2), nullable=False)
    quantity = Column(Integer, nullable=False)
    image = Column(String(1000), nullable=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")


class ORMOrderItem(Base):
    __tablename__ = "order_items"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    order_id = Column(UUID(as_uuid=True), ForeignKey("orders.id"), nullable=False)
    product_id = Column(BigInteger, ForeignKey("products.id"), nullable=False)
    name = Column(String(500), nullable=False)
    sku = Column(String(100), nullable=False)
    price = Column(Numeric(12, 2), nullable=False)
    # 定价基准币种原价（TM-04 多币种）：订单行 price 为结算币种金额，base_price 保留站点定价基准币种金额
    base_price = Column(Numeric(12, 2), nullable=True)
    quantity = Column(Integer, nullable=False)
    image = Column(String(1000), nullable=True)
    # 履约快照（下单时固化，商品后续改履约方式不影响历史订单）；supplier_id 不建外键，保留快照语义
    fulfillment_mode = Column(String(20), nullable=True)
    supplier_id = Column(UUID(as_uuid=True), nullable=True)
    supplier_sku = Column(String(255), nullable=True)
    # 退款（行级）：累计已退数量，配合 orders.refunded_amount 支撑部分/行级退款与幂等校验
    refunded_quantity = Column(Integer, nullable=False, server_default="0")
    # 采购（行级）：仅 dropship 行可采购；requested=已推送采购，received=已入库
    procurement_status = Column(String(20), nullable=True)
    procurement_requested_at = Column(DateTime(timezone=False), nullable=True)
    procurement_received_at = Column(DateTime(timezone=False), nullable=True)
    procurement_cost = Column(Numeric(12, 2), nullable=True)

    order: Mapped[ORMOrder] = relationship("ORMOrder", back_populates="items")


class ORMOrder(Base):
    __tablename__ = "orders"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    order_number = Column(String(50), nullable=False, unique=True)
    user_id = Column(UUID(as_uuid=True), nullable=False)
    subtotal = Column(Numeric(12, 2), nullable=False)
    tax = Column(Numeric(12, 2), nullable=False)
    # 税费快照：下单时的税率/税名/辖区，后续调税率不影响历史订单
    tax_rate = Column(Numeric(6, 4), nullable=True)
    tax_name = Column(String(100), nullable=True)
    tax_jurisdiction = Column(String(20), nullable=True)
    tax_inclusive = Column(Boolean, nullable=False, default=False, server_default="false")
    shipping_cost = Column(Numeric(12, 2), nullable=False)
    discount = Column(Numeric(12, 2), nullable=False)
    total = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(10), nullable=False, default="CNY")
    # 汇率快照（TM-04 多币种）：下单时固化「定价基准币种 -> 结算币种」汇率，后续改汇率不影响历史订单
    base_currency = Column(String(3), nullable=True)
    exchange_rate = Column(Numeric(20, 10), nullable=True)
    exchange_rate_source = Column(String(50), nullable=True)
    exchange_rate_at = Column(DateTime(timezone=False), nullable=True)
    status = Column(String(50), nullable=False)
    payment_method = Column(String(50), nullable=True)
    payment_status = Column(String(20), nullable=False, server_default="unpaid")
    payment_intent_id = Column(String(500), nullable=True)
    # 多渠道支付适配器（P0 框架）：渠道侧捕获流水号（PayPal capture id / Stripe charge id ...）与渠道扩展元数据
    payment_transaction_id = Column(String(500), nullable=True)
    payment_channel_meta = Column(JSONB, nullable=True)
    paid_at = Column(DateTime(timezone=False), nullable=True)
    confirmed_at = Column(DateTime(timezone=False), nullable=True)
    shipped_at = Column(DateTime(timezone=False), nullable=True)
    delivered_at = Column(DateTime(timezone=False), nullable=True)
    deleted_at = Column(DateTime(timezone=False), nullable=True)
    # Admin 归档（后台软删除）：仅影响后台列表/统计口径，与 C 端 deleted_at 相互独立
    admin_archived_at = Column(DateTime(timezone=False), nullable=True)
    tracking_number = Column(String(500), nullable=True)
    shipping_address = Column(JSONB, nullable=True)
    review_status = Column(JSONB, nullable=True)
    procurement_info = Column(JSONB, nullable=True)
    # 退款（订单级资金流水）：累计已退金额 + 逐笔退款记录，配合 items.refunded_quantity 支撑行级/部分退款
    refunded_amount = Column(Numeric(12, 2), nullable=False, server_default="0")
    refunds = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    items: Mapped[list[ORMOrderItem]] = relationship("ORMOrderItem", back_populates="order", lazy="selectin")


class ORMShipment(Base):
    __tablename__ = "shipments"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    order_id = Column(UUID(as_uuid=True), ForeignKey("orders.id"), nullable=False, index=True)
    supplier_id = Column(String(255), nullable=False)
    tracking_number = Column(String(500), nullable=False, index=True)
    carrier = Column(String(100), nullable=False)
    tracking_url = Column(String(1000), nullable=True)
    status = Column(String(50), nullable=False)
    estimated_delivery = Column(DateTime(timezone=False), nullable=True)
    actual_delivery = Column(DateTime(timezone=False), nullable=True)
    origin = Column(String(500), nullable=False)
    destination = Column(String(500), nullable=False)
    events = Column(JSONB, nullable=True)
    notes = Column(Text, nullable=True)
    # Admin 归档（后台软删除）：运单记录不物理删除，归档后从后台列表与统计中隐去
    admin_archived_at = Column(DateTime(timezone=False), nullable=True)
    # TM-12：物流渠道与归一轨迹状态（上层只用 canonical_status，provider_code 仅作溯源）
    provider_code = Column(String(64), nullable=True, index=True)
    carrier_code = Column(String(64), nullable=True)
    canonical_status = Column(String(32), nullable=True)
    last_tracked_at = Column(DateTime(timezone=False), nullable=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")


class ORMShippingProvider(Base):
    """物流渠道配置（TM-12）：code 决定使用哪个适配器，凭证加密存储、读回脱敏。"""

    __tablename__ = "shipping_providers"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    code = Column(String(64), nullable=False, unique=True)
    name = Column(String(128), nullable=False)
    kind = Column(String(32), nullable=False, server_default="aggregator")
    enabled = Column(Boolean, nullable=False, server_default="false")
    priority = Column(Integer, nullable=False, server_default="100")
    credentials = Column(JSONB, nullable=False, server_default="{}")
    config = Column(JSONB, nullable=False, server_default="{}")
    last_probe_at = Column(DateTime(timezone=False), nullable=True)
    last_probe_ok = Column(Boolean, nullable=True)
    last_probe_message = Column(Text, nullable=True)
    quota_total = Column(Integer, nullable=True)
    quota_used = Column(Integer, nullable=True)
    quota_remain = Column(Integer, nullable=True)
    quota_synced_at = Column(DateTime(timezone=False), nullable=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")


class ORMShipmentEvent(Base):
    """轨迹事件（TM-12）：服务商回调与轮询的落库副本，provider_code+dedupe_key 幂等。"""

    __tablename__ = "shipment_events"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    shipment_id = Column(
        UUID(as_uuid=True),
        ForeignKey("shipments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider_code = Column(String(64), nullable=False)
    canonical_status = Column(String(32), nullable=False)
    raw_status = Column(String(128), nullable=True)
    sub_status = Column(String(64), nullable=True)
    description = Column(Text, nullable=True)
    location = Column(String(255), nullable=True)
    occurred_at = Column(DateTime(timezone=False), nullable=True)
    dedupe_key = Column(String(255), nullable=False)
    payload = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    __table_args__ = (UniqueConstraint("provider_code", "dedupe_key", name="uq_shipment_events_dedupe"),)


class ORMReturnRequest(Base):
    """退货/退款申请单（RMA，行业对齐 Shopify Returns / 有赞退货单）。

    - 流程状态机：requested(待审) -> approved(已通过待寄回) -> received(已收货) -> refunded(已退款)
      旁支终态：rejected(驳回) / cancelled(客户撤销) / closed(超时关闭)
    - 资金动作不在此表实现：退款统一委托 order_repo.admin_refund_order，本表仅记录流程状态与关联 refund_id
    - deadline_at：审核通过后的寄回截止时间；到期未收货由调度任务自动 closed(expired)
    """

    __tablename__ = "return_requests"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    return_number = Column(String(50), nullable=False, unique=True)
    order_id = Column(UUID(as_uuid=True), ForeignKey("orders.id"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    status = Column(String(20), nullable=False, server_default="requested")
    # 客户侧：原因码 + 备注 + 期望退款方式（original=原路退回）
    reason = Column(String(100), nullable=False)
    note = Column(Text, nullable=True)
    refund_method = Column(String(20), nullable=False, server_default="original")
    # 审核时锁定的应退金额（商品+税+可选运费），执行退款时按此金额校验
    refund_amount = Column(Numeric(12, 2), nullable=False, server_default="0")
    refund_shipping = Column(Boolean, nullable=False, server_default="false")
    restock = Column(Boolean, nullable=False, server_default="true")
    # 时间线
    requested_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    deadline_at = Column(DateTime(timezone=False), nullable=True)
    reviewed_at = Column(DateTime(timezone=False), nullable=True)
    reviewed_by = Column(String(100), nullable=True)
    review_note = Column(Text, nullable=True)
    # 客户寄回物流（审核通过后由 C 端回填，供售后单内物流追踪）
    carrier = Column(String(100), nullable=True)
    tracking_number = Column(String(500), nullable=True)
    shipped_at = Column(DateTime(timezone=False), nullable=True)
    received_at = Column(DateTime(timezone=False), nullable=True)
    refunded_at = Column(DateTime(timezone=False), nullable=True)
    refund_id = Column(String(64), nullable=True)
    cancelled_at = Column(DateTime(timezone=False), nullable=True)
    closed_reason = Column(String(200), nullable=True)
    # Admin 归档（后台软删除）：售后单保留全量数据，归档后从后台列表与看板统计中隐去
    admin_archived_at = Column(DateTime(timezone=False), nullable=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    items: Mapped[list[ORMReturnItem]] = relationship(
        "ORMReturnItem", back_populates="return_request", lazy="selectin", cascade="all, delete-orphan"
    )


class ORMReturnItem(Base):
    """退货申请行（快照 order_items 的关键字段，避免订单行后续变更影响售后凭证）。"""

    __tablename__ = "return_items"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    return_id = Column(UUID(as_uuid=True), ForeignKey("return_requests.id"), nullable=False, index=True)
    order_item_id = Column(UUID(as_uuid=True), ForeignKey("order_items.id"), nullable=False, index=True)
    name = Column(String(500), nullable=False)
    sku = Column(String(100), nullable=False)
    unit_price = Column(Numeric(12, 2), nullable=False)
    quantity = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    return_request: Mapped[ORMReturnRequest] = relationship("ORMReturnRequest", back_populates="items")


class ORMProductReview(Base):
    """商品评价 - 客户对已完结订单(order delivered)内的商品项发表评价。

    - order_item_id 唯一约束：同一订单商品项至多一条评价，防止重复评价刷分
    - rating 1..5；images 存资源 key/url 列表；admin_reply 供运营后台回复
    """

    __tablename__ = "product_reviews"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    order_id = Column(UUID(as_uuid=True), ForeignKey("orders.id"), nullable=False, index=True)
    order_item_id = Column(UUID(as_uuid=True), ForeignKey("order_items.id"), nullable=False, unique=True)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    product_id = Column(BigInteger, ForeignKey("products.id"), nullable=False, index=True)
    rating = Column(Integer, nullable=False)
    title = Column(String(200), nullable=True)
    content = Column(Text, nullable=True)
    images = Column(JSONB, nullable=True)
    admin_reply = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")


class ORMSiteProfile(Base):
    __tablename__ = "site_profiles"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    name = Column(String(64), nullable=False, unique=True)
    label = Column(String(128), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    config = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")


class ORMResource(Base):
    """资源表 - 全站统一上传入口登记（软删，回收站式）。"""

    __tablename__ = "resource"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    site_id = Column(UUID(as_uuid=True), nullable=False)
    bucket = Column(String(128), nullable=False, default="")
    object_key = Column(String(512), nullable=False, default="")
    url = Column(String(1024), nullable=False, default="")
    file_type = Column(String(32), nullable=False, default="document")
    mime = Column(String(128), nullable=False, default="")
    file_size = Column(Integer, nullable=False, default=0)
    sha256 = Column(String(64), nullable=True)
    phash = Column(String(64), nullable=True, index=True)
    name = Column(String(255), nullable=False, default="")
    directory = Column(String(255), nullable=False, default="")
    created_by = Column(UUID(as_uuid=True), nullable=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    deleted_at = Column(DateTime(timezone=False), nullable=True)


class ORMResourceTag(Base):
    """资源标签表（全局标签，name 唯一）。"""

    __tablename__ = "resource_tag"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    name = Column(String(64), nullable=False, unique=True, index=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")


class ORMResourceTagMap(Base):
    """资源-标签关联表（多对多）。"""

    __tablename__ = "resource_tag_map"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    resource_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    tag_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")


class ORMResourceRef(Base):
    """资源引用关系表 - 用于"引用位置"追踪。"""

    __tablename__ = "resource_ref"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    resource_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    ref_type = Column(String(64), nullable=False, default="")
    ref_id = Column(String(128), nullable=False, default="")
    ref_label = Column(String(255), nullable=False, default="")
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")


class ORMResourceDownloadLog(Base):
    """资源下载日志表 - 原图下载溯源（隐写 payload 与下载人/时间对账，P4）。"""

    __tablename__ = "resource_download_log"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    resource_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    user_email = Column(String(255), nullable=False, default="")
    ip = Column(String(64), nullable=False, default="")
    user_agent = Column(String(512), nullable=False, default="")
    payload = Column(String(255), nullable=False, default="")
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")


class ORMPricingRule(Base):
    """定价规则表（P1：区域倍率 + 固定运费，按优先级匹配）。"""

    __tablename__ = "pricing_rules"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    name = Column(String(255), nullable=False)
    region = Column(String(16), nullable=False, default="GLOBAL", index=True)
    markup_multiplier = Column(Numeric(10, 4), nullable=False, default=1.4)
    fixed_shipping_fee = Column(Numeric(12, 2), nullable=False, default=0.0)
    priority = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True)
    is_default = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "name": self.name,
            "region": self.region or "GLOBAL",
            "markup_multiplier": float(self.markup_multiplier or 1.4),
            "fixed_shipping_fee": float(self.fixed_shipping_fee or 0.0),
            "priority": self.priority or 0,
            "is_active": bool(self.is_active),
            "is_default": bool(self.is_default),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ORMPromotion(Base):
    """促销活动表（P1：优惠券/折扣/捆绑）。"""

    __tablename__ = "promotions"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    name = Column(String(255), nullable=False)
    type = Column(String(32), nullable=False, default="COUPON")
    applicable_regions: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    applicable_categories: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    start_date = Column(DateTime(timezone=False), nullable=True)
    end_date = Column(DateTime(timezone=False), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    stackable = Column(Boolean, nullable=False, default=False)
    priority = Column(Integer, nullable=False, default=0)
    config = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "name": self.name,
            "type": self.type or "COUPON",
            "applicable_regions": self.applicable_regions or [],
            "applicable_categories": self.applicable_categories or [],
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "is_active": bool(self.is_active),
            "stackable": bool(self.stackable),
            "priority": self.priority or 0,
            "config": self.config or {},
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ORMMcpApiKey(Base):
    """对外 MCP Server 的 Agent API Key（P3）。"""

    __tablename__ = "mcp_api_keys"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    name = Column(String(128), nullable=False)
    key_prefix = Column(String(16), nullable=False)
    key_hash = Column(String(128), nullable=False, unique=True)
    scopes = Column(JSONB, nullable=False, default=list)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    last_used_at = Column(DateTime(timezone=False), nullable=True)
    revoked_at = Column(DateTime(timezone=False), nullable=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "name": self.name,
            "key_prefix": self.key_prefix,
            "scopes": self.scopes or [],
            "is_active": bool(self.is_active),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_used_at": self.last_used_at.isoformat() if self.last_used_at else None,
            "revoked_at": self.revoked_at.isoformat() if self.revoked_at else None,
        }


class ORMMcpAuditLog(Base):
    """MCP Tool 调用审计日志（P3）。"""

    __tablename__ = "mcp_audit_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    api_key_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    agent_name = Column(String(128), nullable=True)
    tool_name = Column(String(64), nullable=False)
    arguments = Column(JSONB, nullable=False, default=dict)
    result_status = Column(String(16), nullable=False, default="ok")
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "api_key_id": str(self.api_key_id) if self.api_key_id else None,
            "agent_name": self.agent_name,
            "tool_name": self.tool_name,
            "arguments": self.arguments or {},
            "result_status": self.result_status,
            "error": self.error,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ORMSystemConfig(Base):
    """系统运行期配置（KV）。

    用于存放可在 Admin 后台修改、且需持久化的系统级配置，如 AI/LLM 配置。

    - key: 配置键（如 ``ai.llm``），主键
    - value: 非敏感配置（base_url / model / temperature 等）的 JSON 值
    - secret_value: 敏感值（API Key 等）的 Fernet 密文，落库即加密，永不回显明文
    - is_secret: 是否已保存敏感值
    """

    __tablename__ = "system_configs"

    key = Column(String(100), primary_key=True)
    value = Column(JSONB, nullable=False, default=dict)
    secret_value = Column(Text, nullable=True)
    is_secret = Column(Boolean, nullable=False, default=False, server_default="false")
    updated_by = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "value": self.value or {},
            "is_secret": bool(self.is_secret),
            "updated_by": self.updated_by,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ORMAppSetting(Base):
    """应用级运行期设置（KV）。

    用于存放可在 Admin 后台修改、且需持久化的业务开关/配置，
    如商品审核开关（``product_audit_enabled``）。

    - key: 配置键（如 ``product_audit_enabled``），主键
    - value: 配置值（JSON 可序列化：布尔 / 数字 / 字符串 / 对象）
    """

    __tablename__ = "app_settings"

    key = Column(String(100), primary_key=True)
    value = Column(JSONB, nullable=False, default=dict)
    updated_by = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "value": self.value,
            "updated_by": self.updated_by,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ORMContent(Base):
    """CMS 内容表（轻量 CMS：slug 驱动的内容页渲染，独立于 site_profile）。"""

    __tablename__ = "content"
    __table_args__ = (UniqueConstraint("slug", "locale", name="uq_content_slug_locale"),)

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    slug = Column(String(128), nullable=False)
    locale = Column(String(16), nullable=False, default="en", server_default="en")
    title = Column(String(255), nullable=False)
    body = Column(Text, nullable=False, default="")
    seo_title = Column(String(255), nullable=True)
    seo_description = Column(String(500), nullable=True)
    status = Column(String(16), nullable=False, default="draft", server_default="draft")
    published_at = Column(DateTime(timezone=False), nullable=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "slug": self.slug,
            "locale": self.locale,
            "title": self.title,
            "body": self.body or "",
            "seo_title": self.seo_title,
            "seo_description": self.seo_description,
            "status": self.status or "draft",
            "published_at": self.published_at.isoformat() if self.published_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ORMAIConversation(Base):
    """AI 客服会话（C 端）。

    - user_id：登录用户的 users.id；游客会话为空，用 guest_key 归并
    - last_message / title：会话列表展示用摘要
    - provider_id：本会话最近一次命中的 AI 供应商（便于运营排查）
    """

    __tablename__ = "ai_conversations"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    user_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    guest_key = Column(String(128), nullable=True, index=True)
    title = Column(String(200), nullable=False, default="", server_default="")
    pet_id = Column(UUID(as_uuid=True), nullable=True)
    last_message = Column(Text, nullable=False, default="", server_default="")
    message_count = Column(Integer, nullable=False, default=0, server_default="0")
    provider_id = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "title": self.title or "",
            "last_message": self.last_message or "",
            "message_count": int(self.message_count or 0),
            "provider_id": self.provider_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ORMAIMessage(Base):
    """AI 客服消息明细（用户提问 / AI 回复 / 系统降级提示）。"""

    __tablename__ = "ai_messages"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    conversation_id = Column(
        UUID(as_uuid=True),
        ForeignKey("ai_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role = Column(String(16), nullable=False)
    content = Column(Text, nullable=False, default="", server_default="")
    provider_id = Column(String(64), nullable=True)
    provider_name = Column(String(100), nullable=True)
    model = Column(String(120), nullable=True)
    tokens_in = Column(Integer, nullable=False, default=0, server_default="0")
    tokens_out = Column(Integer, nullable=False, default=0, server_default="0")
    latency_ms = Column(Integer, nullable=False, default=0, server_default="0")
    status = Column(String(16), nullable=False, default="ok", server_default="ok")
    recommendations = Column(JSONB, nullable=False, default=list)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "role": self.role,
            "content": self.content or "",
            "provider_id": self.provider_id,
            "provider_name": self.provider_name,
            "model": self.model,
            "status": self.status,
            "recommendations": self.recommendations or [],
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ORMAIUsageDaily(Base):
    """供应商每日额度用量（额度治理 / 负载均衡依据）。

    - provider_id：供应商 id（聚合供应商记到供应商层级，不细分上游）
    - usage_date：YYYY-MM-DD（本地自然日，按 UTC+8 业务日归集）
    - requests / tokens / failures：当日累计调用次数、token 消耗、失败次数
    - quota_hits：因额度耗尽被跳过的次数（运营观察额度配置是否偏紧）
    """

    __tablename__ = "ai_usage_daily"
    __table_args__ = (UniqueConstraint("provider_id", "usage_date", name="uq_ai_usage_daily_provider_date"),)

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    provider_id = Column(String(64), nullable=False, index=True)
    usage_date = Column(String(10), nullable=False, index=True)
    requests = Column(Integer, nullable=False, default=0, server_default="0")
    tokens = Column(Integer, nullable=False, default=0, server_default="0")
    failures = Column(Integer, nullable=False, default=0, server_default="0")
    quota_hits = Column(Integer, nullable=False, default=0, server_default="0")
    last_error = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "usage_date": self.usage_date,
            "requests": int(self.requests or 0),
            "tokens": int(self.tokens or 0),
            "failures": int(self.failures or 0),
            "quota_hits": int(self.quota_hits or 0),
            "last_error": self.last_error,
        }


class ORMAIHandoffRequest(Base):
    """AI 客服转人工工单：所有 AI 供应商额度耗尽 / 全部失败时落库。"""

    __tablename__ = "ai_handoff_requests"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    conversation_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    user_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    guest_key = Column(String(128), nullable=True)
    message = Column(Text, nullable=False, default="", server_default="")
    reason = Column(String(32), nullable=False, default="quota_exhausted", server_default="quota_exhausted")
    detail = Column(Text, nullable=True)
    status = Column(String(16), nullable=False, default="pending", server_default="pending")
    handled_by = Column(String(128), nullable=True)
    handled_at = Column(DateTime(timezone=False), nullable=True)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "conversation_id": str(self.conversation_id) if self.conversation_id else None,
            "message": self.message or "",
            "reason": self.reason,
            "detail": self.detail,
            "status": self.status,
            "handled_by": self.handled_by,
            "handled_at": self.handled_at.isoformat() if self.handled_at else None,
            "note": self.note,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ORMCurrencyExchangeRate(Base):
    """汇率台账（TM-04 多币种）：1 base_currency = rate quote_currency。

    - ``(base_currency, quote_currency)`` 唯一，同币种对不落表（服务层按 1.0 处理）
    - 只保存「当前生效」汇率，历史汇率随订单快照留存（orders.exchange_rate）
    - source 记录来源（manual / 第三方 provider 标识），便于后续接入自动同步
    """

    __tablename__ = "currency_exchange_rates"
    __table_args__ = (
        UniqueConstraint("base_currency", "quote_currency", name="uq_currency_exchange_rates_pair"),
        CheckConstraint("rate > 0", name="ck_currency_exchange_rates_rate_positive"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    base_currency = Column(String(3), nullable=False, index=True)
    quote_currency = Column(String(3), nullable=False)
    rate = Column(Numeric(20, 10), nullable=False)
    source = Column(String(50), nullable=False, default="manual", server_default="manual")
    effective_from = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    created_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    updated_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")


class ORMPaymentWebhookEvent(Base):
    """支付渠道 Webhook 事件台账（TM-03 事件级幂等）。

    以 (channel, event_id) 唯一约束在数据库层去重：同一事件无论被渠道重投多少次，
    只有第一次能"认领"成功并驱动订单状态，其余全部走幂等短路。
    """

    __tablename__ = "payment_webhook_events"
    __table_args__ = (UniqueConstraint("channel", "event_id", name="uq_payment_webhook_events_channel_event"),)

    id = Column(UUID(as_uuid=True), primary_key=True, server_default="gen_random_uuid()")
    channel = Column(String(32), nullable=False)
    event_id = Column(String(191), nullable=False)
    event_type = Column(String(64), nullable=False)
    status = Column(String(16), nullable=False, default="processing", server_default="processing")
    payload_hash = Column(String(64), nullable=False)
    order_id = Column(UUID(as_uuid=True), nullable=True)
    attempts = Column(Integer, nullable=False, default=1, server_default="1")
    received_at = Column(DateTime(timezone=False), nullable=False, server_default="now()")
    processed_at = Column(DateTime(timezone=False), nullable=True)
    last_error = Column(String(500), nullable=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "channel": self.channel,
            "event_id": self.event_id,
            "event_type": self.event_type,
            "status": self.status,
            "payload_hash": self.payload_hash,
            "order_id": str(self.order_id) if self.order_id else None,
            "attempts": int(self.attempts or 0),
            "received_at": self.received_at.isoformat() if self.received_at else None,
            "processed_at": self.processed_at.isoformat() if self.processed_at else None,
            "last_error": self.last_error,
        }
