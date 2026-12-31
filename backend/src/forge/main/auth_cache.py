"""管理员身份与角色权限码的进程内 TTL 缓存（TM-11）。

现状痛点（见 ``docs/AUTH-SECURITY-TODO.md`` §P2-5）：``get_current_admin`` 每个请求都查
``admin_users``（含 ``roles`` 关联），``require_permission`` 随后再查 ``roles`` + ``permissions``；
管理端列表 / 详情这类高频只读接口被同样的身份与权限查询反复打到数据库。

设计约束（安全优先，顺序即优先级）：

1. 只缓存「已确认存在且启用」的管理员身份，以及「角色集合 → 权限码」映射。
   不缓存「账号不存在」「已禁用」这类否定结果——否则停用后 TTL 窗口内会被旧值放行。
2. 所有会改变身份或权限的写操作必须显式失效：管理员启用/停用/删除、角色分配变更，
   以及角色本身的新增 / 改名 / 删除与权限配置变更。失效在进程内即时生效。
3. TTL 只作兜底（``AUTH_CACHE_TTL_SECONDS``，默认 300 秒；配 ``0`` 关闭缓存），
   防止将来新增写路径漏掉失效点时长期不一致，也方便排障时对照关闭缓存的表现。
4. 当前后端为 uvicorn 单进程（``backend/Dockerfile`` 的 CMD 没有 ``--workers``），
   进程内缓存足够；若将来改为多 worker，需换共享存储（Redis）或事件广播，
   否则各进程的失效不同步。
"""

from __future__ import annotations

import copy
import time
from collections.abc import Iterable
from typing import Any

from forge.main.config import settings

_ADMIN_PREFIX = "admin:"
_ROLE_PREFIX = "roles:"


def _now() -> float:
    """单调时钟：系统时间被回拨时不会让缓存条目永不失效。"""
    return time.monotonic()


def _ttl_seconds() -> int:
    """当前生效 TTL；非法或非正值一律视为关闭缓存。"""
    try:
        return max(0, int(settings.auth_cache_ttl_seconds))
    except (TypeError, ValueError):
        return 0


class _TTLCache:
    """极简 TTL 映射：按键读写、按键/前缀失效、全量清空。"""

    def __init__(self) -> None:
        self._items: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        entry = self._items.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if expires_at <= _now():
            self._items.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            return
        self._items[key] = (_now() + ttl_seconds, value)

    def drop(self, key: str) -> None:
        self._items.pop(key, None)

    def clear(self) -> None:
        self._items.clear()

    def __len__(self) -> int:
        return len(self._items)


_admin_cache = _TTLCache()
_role_cache = _TTLCache()


def admin_identity_key(email: str) -> str:
    """管理员身份缓存键：邮箱大小写不敏感（登录态以 email 为准）。"""
    return f"{_ADMIN_PREFIX}{email.strip().lower()}"


def role_permission_key(roles: Iterable[str]) -> str:
    """角色集合缓存键：去空、去重、排序，保证同一组合只占一个键。"""
    cleaned = sorted({str(role).strip() for role in roles if str(role).strip()})
    return f"{_ROLE_PREFIX}{'|'.join(cleaned)}"


def get_admin_identity(email: str) -> dict[str, Any] | None:
    """读取缓存的管理员 claims；返回深拷贝，调用方改不到缓存本体。

    ``claims`` 里的 ``roles`` 是列表，浅拷贝会让调用方的改动直接写回缓存条目，
    所以这里（以及写入侧）都用 ``deepcopy``；claims 结构扁平、开销可忽略。
    """
    cached = _admin_cache.get(admin_identity_key(email))
    return copy.deepcopy(cached) if cached is not None else None


def remember_admin_identity(email: str, claims: dict[str, Any]) -> None:
    _admin_cache.set(admin_identity_key(email), copy.deepcopy(claims), _ttl_seconds())


def forget_admin_identity(email: str | None) -> None:
    """停用 / 删除 / 重新分配角色后作废该管理员的身份缓存。"""
    if email:
        _admin_cache.drop(admin_identity_key(email))


def get_role_permissions(roles: Iterable[str]) -> set[str] | None:
    cached = _role_cache.get(role_permission_key(roles))
    return set(cached) if cached is not None else None


def remember_role_permissions(roles: Iterable[str], codes: set[str]) -> None:
    _role_cache.set(role_permission_key(roles), set(codes), _ttl_seconds())


def forget_all_role_permissions() -> None:
    """角色定义或权限配置变更后清空整类缓存（角色组合不可枚举）。"""
    _role_cache.clear()


def clear_all() -> None:
    """测试与排障用：清空所有认证缓存。"""
    _admin_cache.clear()
    _role_cache.clear()


def cache_stats() -> dict[str, int]:
    """当前缓存条目数，供排障与单测断言使用。"""
    return {"admin": len(_admin_cache), "roles": len(_role_cache)}
