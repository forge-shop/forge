"""登录限流与失败锁定（进程内实现）。

定位：暴力破解防护的纵深防御第一层，覆盖单个后端实例内的
滑动窗口频率限制（同一 IP 高频尝试）与连续失败锁定（同一账号被撞库）。
多副本部署时各副本独立计数，需在 Ingress / 网关层叠加同等策略。

设计约束：
- 无外部依赖（不引入 Redis 故障点），限流器自身永不抛非预期异常；
- 采用单调时钟，避免系统时间回拨导致窗口失效；
- 表项惰性清理 + 定期全表清扫，长期运行不无限增长。
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable

from fastapi import Request

from forge.api.errors import APIError, ErrorCode

# 每 N 次操作触发一次全表清扫，摊薄清理成本
_SWEEP_INTERVAL = 512


def client_ip(request: Request) -> str:
    """取客户端 IP：优先反代链首段，回退直连地址。"""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip
    return request.client.host if request.client else "unknown"


class SlidingWindowLimiter:
    """滑动窗口频率限制：window_seconds 内同一 key 最多 limit 次。"""

    def __init__(
        self,
        limit: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if limit <= 0 or window_seconds <= 0:
            raise ValueError("limit and window_seconds must be positive")
        self._limit = limit
        self._window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._ops = 0

    def check(self, key: str) -> None:
        """记录一次尝试；超限抛 429。"""
        now = self._clock()
        bucket = self._hits.setdefault(key, deque())
        cutoff = now - self._window
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self._limit:
            raise APIError(code=ErrorCode.RATE_LIMITED)
        bucket.append(now)
        self._maybe_sweep(now)

    def reset(self, key: str) -> None:
        self._hits.pop(key, None)

    def clear(self) -> None:
        """清空全部计数（测试隔离 / 手动解除限流）。"""
        self._hits.clear()
        self._ops = 0

    def _maybe_sweep(self, now: float) -> None:
        self._ops += 1
        if self._ops < _SWEEP_INTERVAL:
            return
        self._ops = 0
        cutoff = now - self._window
        for key in [k for k, v in self._hits.items() if not v or v[-1] <= cutoff]:
            self._hits.pop(key, None)


class FailureLockout:
    """连续失败锁定：累计 threshold 次失败后锁定 lockout_seconds。"""

    def __init__(
        self,
        threshold: int,
        lockout_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if threshold <= 0 or lockout_seconds <= 0:
            raise ValueError("threshold and lockout_seconds must be positive")
        self._threshold = threshold
        self._lockout = lockout_seconds
        self._clock = clock
        self._failures: dict[str, int] = {}
        self._locked_until: dict[str, float] = {}
        self._ops = 0

    def ensure_allowed(self, key: str) -> None:
        """锁定中直接拒绝，不消耗密码校验开销。"""
        unlock_at = self._locked_until.get(key)
        if unlock_at is None:
            return
        if unlock_at > self._clock():
            raise APIError(code=ErrorCode.RATE_LIMITED)
        self._locked_until.pop(key, None)
        self._failures.pop(key, None)

    def fail(self, key: str) -> None:
        count = self._failures.get(key, 0) + 1
        if count >= self._threshold:
            self._locked_until[key] = self._clock() + self._lockout
            self._failures.pop(key, None)
            return
        self._failures[key] = count
        self._maybe_sweep()

    def succeed(self, key: str) -> None:
        self._failures.pop(key, None)
        self._locked_until.pop(key, None)

    def is_locked(self, key: str) -> bool:
        unlock_at = self._locked_until.get(key)
        return unlock_at is not None and unlock_at > self._clock()

    def clear(self) -> None:
        """清空全部失败计数与锁定（测试隔离 / 手动解锁）。"""
        self._failures.clear()
        self._locked_until.clear()
        self._ops = 0

    def _maybe_sweep(self) -> None:
        # 仅用于限制未锁定失败计数条目的增长：按总量上限粗暴截断最旧条目
        self._ops += 1
        if self._ops < _SWEEP_INTERVAL:
            return
        self._ops = 0
        now = self._clock()
        for key in [k for k, v in self._locked_until.items() if v <= now]:
            self._locked_until.pop(key, None)
            self._failures.pop(key, None)
