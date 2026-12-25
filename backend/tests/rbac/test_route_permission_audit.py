"""路由级权限绑定审计（TM-08 / EXECUTION-PLAN-RBAC 阶段 4 安全审计部分）。

三个断言层面：
1. 覆盖性：除登记的三个认证端点外，每条 admin 路由都必须显式声明权限码，
   防止新增接口漏挂 require_permission 造成越权面。
2. 可用性：路由声明的权限码必须存在于角色种子矩阵（或明确登记为超管专属），
   防止拼错资源名/动作名导致接口对非超管角色永久 403。
3. 棘轮（ratchet）：已存在的缺口（孤儿权限码、未登记模块名、种子死码）以
   显式常量钉住，缺口扩大即失败，修复后需同步收窄常量并更新审计文档。
"""

from __future__ import annotations

import pytest
from route_matrix import (
    UNGUARDED_ENDPOINTS,
    full_path,
    module_prefixes,
    permission_codes,
    scan_routes,
)

from forge.main.rbac import MODULE_NAMES, ROLE_PERMISSIONS, seed_role_permissions

ROUTES = scan_routes()
ROUTE_CODES = permission_codes(ROUTES)

# 明确只对 super_admin 开放（通配放行、不入角色矩阵）的权限码
SUPER_ADMIN_ONLY_CODES: frozenset[str] = frozenset(
    {
        "content:manage",
        "exchange_rate:view",
        "exchange_rate:manage",
        "orders:manage",
        "resources:manage",
    }
)

# 棘轮基线：静态矩阵中存在但当前没有任何路由引用的权限码（多为规划中能力）
UNUSED_SEED_CODES: frozenset[str] = frozenset(
    {
        "admin_roles:view",
        "admin_users:view",
        "chat_requests:manage",
        "mcp_keys:view",
        "orders:detail",
        "orders:logistics",
        "orders:procure",
        "orders:refund",
        "orders:review",
        "settings:view",
        "shipments:manage",
        "site_config:view",
        "site_profile:view",
        "suppliers:view",
    }
)

# 棘轮基线：路由在用但未登记中文模块名（权限树展示为裸资源名）
UNREGISTERED_MODULES: frozenset[str] = frozenset({"exchange_rate"})

ROLE_CODES = {role: set(seed_role_permissions(role)) for role in ROLE_PERMISSIONS}


def test_scan_covers_all_admin_modules() -> None:
    """扫描器必须覆盖全部 admin v1 子模块，防止文件漏扫导致审计假绿。"""
    prefixes = module_prefixes()
    scanned = {route.module for route in ROUTES}
    missing = {module for module in prefixes if module not in scanned and module not in {"router"}}
    assert not missing, f"以下挂载模块未被扫描到路由：{sorted(missing)}"
    assert len(ROUTES) >= 170, f"路由数量异常（{len(ROUTES)}），扫描逻辑可能失效"


def test_every_route_declares_permission() -> None:
    """除登记端点外，所有 admin 路由必须绑定 require_permission。"""
    unguarded = {route.key for route in ROUTES if route.permission is None}
    unexpected = unguarded - set(UNGUARDED_ENDPOINTS)
    assert not unexpected, "存在未声明权限的 admin 路由（越权风险）：" + ", ".join(
        f"{full_path(next(r for r in ROUTES if r.key == key))} [{key[0]}:{key[1]}]" for key in sorted(unexpected)
    )
    assert unguarded == set(UNGUARDED_ENDPOINTS), "登记的无门控端点已与实际不一致，请同步审计基线"


def test_unguarded_endpoints_are_auth_only() -> None:
    """无门控端点的正当性说明必须完整，避免基线被随意扩充。"""
    for key, reason in UNGUARDED_ENDPOINTS.items():
        assert reason.strip(), f"端点 {key} 缺少正当性说明"


def test_route_permission_codes_are_reachable() -> None:
    """路由权限码必须落在角色矩阵或超管专属清单内，否则非超管角色必然 403。"""
    known = set().union(*ROLE_CODES.values()) | set(SUPER_ADMIN_ONLY_CODES)
    unknown = ROUTE_CODES - known
    assert not unknown, f"以下权限码未被任何角色持有，接口将对 non-super_admin 永久 403：{sorted(unknown)}"


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        ("admin", 47),
        ("operator", 21),
        ("support", 5),
    ],
)
def test_role_matrix_size_ratchet(role: str, expected: int) -> None:
    """角色权限矩阵规模棘轮：扩缩权必须显式改动（并同步需求文档）。"""
    assert len(ROLE_CODES[role]) == expected, (
        f"{role} 权限码数量变化（{len(ROLE_CODES[role])} != {expected}），请确认权责变更并同步 "
        "docs/REQUIREMENT-ADMIN.md §7.1"
    )


def test_support_role_is_order_centric() -> None:
    """support 角色的职责边界：订单查询/退款/沟通 + 看板，不含配置类权限。"""
    codes = ROLE_CODES["support"]
    assert codes == {
        "dashboard:view",
        "orders:view",
        "orders:detail",
        "orders:refund",
        "chat_requests:view",
    }
    assert not {code for code in codes if code.split(":")[0] in MODULE_NAMES and code.endswith(":manage")}


def test_operator_role_excludes_system_configuration() -> None:
    """operator 不得持有系统配置、账号权限、归档类权限。"""
    codes = ROLE_CODES["operator"]
    forbidden = {
        "settings:manage",
        "settings:view",
        "site_config:manage",
        "admin_roles:manage",
        "admin_users:manage",
        "orders:archive",
        "shipments:archive",
        "payment_config:manage",
    }
    assert not (codes & forbidden), f"operator 越权持有：{sorted(codes & forbidden)}"


def test_seed_codes_without_routes_are_ratcheted() -> None:
    """种子中的死码（无路由引用）必须等于棘轮基线；新增死码需显式登记。"""
    all_seed = set().union(*ROLE_CODES.values())
    current = all_seed - ROUTE_CODES
    assert current == set(UNUSED_SEED_CODES), (
        "无路由引用的权限码基线发生变化：新增="
        f"{sorted(current - UNUSED_SEED_CODES)}，已修复={sorted(UNUSED_SEED_CODES - current)}；"
        "请同步 docs/RBAC-PERMISSION-AUDIT.md"
    )


def test_permission_modules_register_display_name() -> None:
    """权限码资源名必须在 MODULE_NAMES 中登记中文名，否则权限树展示为裸串。"""
    used_modules = {code.split(":")[0] for code in ROUTE_CODES}
    missing = used_modules - set(MODULE_NAMES)
    assert missing == set(UNREGISTERED_MODULES), (
        f"未登记中文名的权限模块：{sorted(missing)}；请补 MODULE_NAMES 并收窄测试基线"
    )
