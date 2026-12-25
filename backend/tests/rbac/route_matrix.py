"""Admin API 路由与权限绑定的静态扫描器（TM-08 安全审计）。

用途：让权限矩阵测试与源码保持同源，新增/删除路由时测试自动跟随，
避免维护一份会漂移的手写路由清单。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

ADMIN_V1_DIR = Path(__file__).resolve().parents[2] / "src" / "forge" / "api" / "admin" / "v1"
ROUTER_FILE = ADMIN_V1_DIR / "router.py"

_ROUTE_RE = re.compile(r'@router\.(get|post|put|patch|delete)\("([^"]*)"')
_PERM_RE = re.compile(r'require_permission\(\s*["\']([^"\']+)["\']\s*,\s*["\']([^"\']+)["\']')
_INCLUDE_RE = re.compile(r'_safe_include\("([^"]+)"(?:,\s*prefix="([^"]*)")?')

# 不绑定 require_permission 的端点及其正当性（审计基线，新增项必须在此登记）
UNGUARDED_ENDPOINTS: dict[tuple[str, str, str], str] = {
    ("auth", "POST", "/login"): "登录入口，认证前不可用权限门控",
    ("auth", "GET", "/me"): "当前身份自省，仅需认证",
    ("routes", "GET", "/getUserRoutes"): "菜单按角色过滤，仅需认证",
}


@dataclass(frozen=True)
class RouteSpec:
    module: str
    method: str
    path: str
    permission: tuple[str, str] | None
    line: int

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.module, self.method.upper(), self.path)

    @property
    def permission_code(self) -> str | None:
        if self.permission is None:
            return None
        return f"{self.permission[0]}:{self.permission[1]}"


def module_prefixes() -> dict[str, str]:
    """从 router.py 解析子模块挂载前缀，避免测试硬编码 URL。"""
    text = ROUTER_FILE.read_text(encoding="utf-8")
    prefixes: dict[str, str] = {}
    for module, prefix in _INCLUDE_RE.findall(text):
        prefixes[module] = prefix or ""
    return prefixes


def _blocks(text: str) -> list[tuple[re.Match[str], str]]:
    """把文件切成“路由装饰器块”，每块只覆盖该路由自身直到下一个路由装饰器。"""
    matches = list(_ROUTE_RE.finditer(text))
    blocks: list[tuple[re.Match[str], str]] = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        blocks.append((match, text[match.start() : end]))
    return blocks


def scan_routes(directory: Path | None = None) -> list[RouteSpec]:
    base = directory or ADMIN_V1_DIR
    routes: list[RouteSpec] = []
    for file in sorted(base.glob("*.py")):
        if file.name in {"router.py", "__init__.py"}:
            continue
        text = file.read_text(encoding="utf-8")
        for match, block in _blocks(text):
            perm = _PERM_RE.search(block)
            routes.append(
                RouteSpec(
                    module=file.stem,
                    method=match.group(1).upper(),
                    path=match.group(2),
                    permission=(perm.group(1), perm.group(2)) if perm else None,
                    line=text.count("\n", 0, match.start()) + 1,
                )
            )
    return routes


def full_path(spec: RouteSpec, prefixes: dict[str, str] | None = None) -> str:
    prefix = (prefixes if prefixes is not None else module_prefixes()).get(spec.module, "")
    if spec.path == "":
        tail = ""
    elif spec.path.startswith("/"):
        tail = spec.path
    else:
        tail = f"/{spec.path}"
    return f"/api/admin/v1{prefix}{tail}"


def unguarded(routes: list[RouteSpec]) -> list[RouteSpec]:
    return [r for r in routes if r.permission is None]


def permission_codes(routes: list[RouteSpec]) -> set[str]:
    return {r.permission_code for r in routes if r.permission_code is not None}
