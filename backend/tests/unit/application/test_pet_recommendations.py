"""宠物推荐服务单测（TM-09：C 端 ``GET /pets/{id}/recommendations`` 真实实现）。

覆盖点：
- 只取上架商品（``status="active"``），与 C 端商品列表口径一致；
- 物种一致性过滤（不跨物种凑数）；
- 过敏源硬排除（命中即剔除，不参与打分）；
- ``limit`` 边界与多取后过滤的截断；
- 空目录 / pet 为 None 的退化返回；
- 画像 → 查询词、过敏源 → 排除词两个纯函数的展开规则。
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from forge.application.services import ai_chat_service as svc


def _item(
    product_id: str,
    name: str,
    *,
    category: str = "dog-food",
    species: list[str] | None = None,
    tags: list[str] | None = None,
    sales: int = 0,
    breed_groups: list[str] | None = None,
) -> dict[str, Any]:
    """构造与 ``_catalog_snapshot`` 同构的商品快照条目。"""
    return {
        "id": product_id,
        "name": name,
        "category": category,
        "price": "$10.00",
        "slug": product_id,
        "image": None,
        "sales": sales,
        "species": species if species is not None else ["dog"],
        "tags": tags or [],
        "breed_groups": breed_groups or [],
    }


def _pet(**overrides: Any) -> SimpleNamespace:
    base: dict[str, Any] = {
        "name": "Buddy",
        "breed": "GOLDEN_RETRIEVER",
        "breed_custom": "",
        "lifecycle": "ADULT",
        "allergies": [],
        "health_notes": [],
    }
    base.update(overrides)
    return SimpleNamespace(**base)


class _CatalogSpy:
    """记录 ``_catalog_snapshot`` 的调用参数，并返回固定快照。"""

    def __init__(self, catalog: list[dict[str, Any]]) -> None:
        self.catalog = catalog
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, db: Any, status: str | None = None) -> list[dict[str, Any]]:
        self.calls.append({"db": db, "status": status})
        return self.catalog


class TestRecommendForPet:
    async def test_uses_active_catalog_only(self, monkeypatch: pytest.MonkeyPatch) -> None:
        spy = _CatalogSpy([_item("p1", "Adult Dog Food")])
        monkeypatch.setattr(svc, "_catalog_snapshot", spy)

        await svc.recommend_for_pet(object(), _pet(), limit=4)

        assert spy.calls, "应调用目录快照"
        assert spy.calls[0]["status"] == "active", "推荐只允许使用上架商品"

    async def test_excludes_other_species(self, monkeypatch: pytest.MonkeyPatch) -> None:
        catalog = [
            _item("dog-1", "Adult Dog Dry Food", species=["dog"], sales=10),
            _item("cat-1", "Adult Cat Wet Food", category="cat-food", species=["cat"], sales=99),
        ]
        monkeypatch.setattr(svc, "_catalog_snapshot", _CatalogSpy(catalog))

        items = await svc.recommend_for_pet(object(), _pet(), limit=8)

        ids = {row["product_id"] for row in items}
        assert "dog-1" in ids
        assert "cat-1" not in ids, "宠物为犬时不得推荐猫用商品"

    async def test_allergy_is_hard_excluded(self, monkeypatch: pytest.MonkeyPatch) -> None:
        catalog = [
            _item("chicken-1", "Adult Dog Chicken Dry Food", tags=["chicken"], sales=50),
            _item("salmon-1", "Adult Dog Salmon Dry Food", tags=["salmon"], sales=5),
        ]
        monkeypatch.setattr(svc, "_catalog_snapshot", _CatalogSpy(catalog))

        items = await svc.recommend_for_pet(object(), _pet(allergies=["chicken"]), limit=8)

        ids = {row["product_id"] for row in items}
        assert "chicken-1" not in ids, "过敏源命中商品必须硬排除"
        assert "salmon-1" in ids, "未命中过敏源的商品应保留"

    async def test_alias_allergy_excluded_by_chinese_name(self, monkeypatch: pytest.MonkeyPatch) -> None:
        catalog = [
            _item("beef-1", "成犬牛肉干粮", category="犬粮", species=["dog"], sales=50),
            _item("lamb-1", "成犬羊肉干粮", category="犬粮", species=["dog"], sales=5),
        ]
        monkeypatch.setattr(svc, "_catalog_snapshot", _CatalogSpy(catalog))

        items = await svc.recommend_for_pet(object(), _pet(allergies=["beef"]), limit=8)

        ids = {row["product_id"] for row in items}
        assert "beef-1" not in ids, "英文过敏源应能通过别名命中中文商品名"
        assert "lamb-1" in ids

    async def test_allergy_excluded_by_tags_only(self, monkeypatch: pytest.MonkeyPatch) -> None:
        catalog = [
            _item("grain-1", "Adult Dog Dry Food A", tags=["with-chicken"], sales=50),
            _item("grain-2", "Adult Dog Dry Food B", tags=["salmon"], sales=5),
        ]
        monkeypatch.setattr(svc, "_catalog_snapshot", _CatalogSpy(catalog))

        items = await svc.recommend_for_pet(object(), _pet(allergies=["chicken"]), limit=8)

        ids = {row["product_id"] for row in items}
        assert "grain-1" not in ids, "过敏原只在标签中声明时也必须排除"
        assert "grain-2" in ids

    async def test_limit_is_respected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        catalog = [_item(f"dog-{index}", f"Adult Dog Food No{index}", sales=100 - index) for index in range(6)]
        monkeypatch.setattr(svc, "_catalog_snapshot", _CatalogSpy(catalog))

        items = await svc.recommend_for_pet(object(), _pet(), limit=2)

        assert len(items) == 2

    async def test_empty_catalog_returns_empty(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(svc, "_catalog_snapshot", _CatalogSpy([]))

        assert await svc.recommend_for_pet(object(), _pet(), limit=8) == []

    async def test_none_pet_returns_empty(self, monkeypatch: pytest.MonkeyPatch) -> None:
        spy = _CatalogSpy([_item("p1", "Adult Dog Food")])
        monkeypatch.setattr(svc, "_catalog_snapshot", spy)

        assert await svc.recommend_for_pet(object(), None, limit=8) == []
        assert spy.calls == [], "pet 为空时不应查询商品目录"

    async def test_response_keeps_frontend_contract(self, monkeypatch: pytest.MonkeyPatch) -> None:
        catalog = [_item("dog-1", "Adult Dog Dry Food", sales=10)]
        monkeypatch.setattr(svc, "_catalog_snapshot", _CatalogSpy(catalog))

        items = await svc.recommend_for_pet(object(), _pet(), limit=8)

        assert items, "应至少返回一条推荐"
        row = items[0]
        for key in ("product_id", "product_name", "confidence", "reason", "id", "name", "price"):
            assert key in row, f"前端契约字段缺失：{key}"


class TestPetRecommendQuery:
    def test_enum_breed_is_split(self) -> None:
        query = svc._pet_recommend_query(_pet(), {"dog"})
        assert "golden retriever" in query

    def test_lifecycle_terms_added(self) -> None:
        senior = svc._pet_recommend_query(_pet(lifecycle="SENIOR"), {"dog"})
        assert "senior" in senior

    def test_health_notes_included(self) -> None:
        query = svc._pet_recommend_query(_pet(health_notes=["关节护理"]), {"dog"})
        assert "关节护理" in query

    def test_blank_fields_do_not_add_sections(self) -> None:
        query = svc._pet_recommend_query(_pet(breed="", breed_custom="", lifecycle="", health_notes=[]), set())
        assert query == ""


class TestPetAllergenTerms:
    def test_alias_expanded(self) -> None:
        terms = svc._pet_allergen_terms(["chicken"])
        assert {"chicken", "poultry", "鸡肉"} <= terms

    def test_unknown_allergen_kept_verbatim(self) -> None:
        assert "zinc" in svc._pet_allergen_terms(["Zinc"])

    def test_empty_and_none(self) -> None:
        assert svc._pet_allergen_terms([]) == set()
        assert svc._pet_allergen_terms(None) == set()


class TestItemHitsTerms:
    def test_matches_name_category_tags(self) -> None:
        item = _item("p1", "Grain Free Dry Food", category="dog-food", tags=["chicken"])
        assert svc._item_hits_terms(item, {"chicken"})
        assert svc._item_hits_terms(item, {"grain free"})
        assert svc._item_hits_terms(item, {"dog-food"})

    def test_no_false_positive(self) -> None:
        item = _item("p1", "Adult Dog Dry Food", tags=["salmon"])
        assert not svc._item_hits_terms(item, {"chicken", "beef"})
        assert not svc._item_hits_terms(item, {""})
