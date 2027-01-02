"""物流轨迹状态归一（Canonical Status）。

Why this module
---------------
第三方物流服务（17TRACK / AfterShip / EasyPost / 各家承运商 API）的原始轨迹
状态编码互不相同，且会随服务商版本变化（17TRACK v2.4 就有 9 个主状态 + 30 个
子状态）。若让这些编码渗进 ``shipments.status``、Admin 列表筛选或 C 端展示，
换一个服务商就等于重做一遍业务层。

因此约定：**业务层只允许使用本模块的 ``CanonicalStatus``**，服务商原始编码
必须在其适配器内部完成映射（见 ``contracts.StatusMapping``）。

不变量（违反即破坏可插拔性）
--------------------------
1. 上层禁止出现服务商名判断（``if provider_code == "track17"``）；
2. 上层禁止直接写服务商原始字符串到 ``shipments.status``；
3. 状态流转**单调不回退**：``delivered`` 不会被之后到达的 ``in_transit`` 覆盖。
"""

from __future__ import annotations

from enum import StrEnum


class CanonicalStatus(StrEnum):
    """与 17TRACK 9 主状态对齐、并覆盖 AfterShip / EasyPost 语义的归一状态。"""

    NOT_FOUND = "not_found"
    INFO_RECEIVED = "info_received"
    IN_TRANSIT = "in_transit"
    EXPIRED = "expired"
    AVAILABLE_FOR_PICKUP = "available_for_pickup"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERY_FAILURE = "delivery_failure"
    DELIVERED = "delivered"
    EXCEPTION = "exception"
    # 派生态：17TRACK 用 Exception_Returned 子状态表达，AfterShip 有独立 Returned 主状态
    RETURNED = "returned"
    # 兜底：映射表未命中时使用，原始编码同时保留在 raw_status
    UNKNOWN = "unknown"


# 流转序（数值越大越"靠后"）。仅用于判断回退，不用于业务展示排序。
_STATUS_RANK: dict[CanonicalStatus, int] = {
    CanonicalStatus.UNKNOWN: 0,
    CanonicalStatus.NOT_FOUND: 0,
    CanonicalStatus.INFO_RECEIVED: 10,
    CanonicalStatus.IN_TRANSIT: 20,
    CanonicalStatus.OUT_FOR_DELIVERY: 30,
    CanonicalStatus.AVAILABLE_FOR_PICKUP: 30,
    CanonicalStatus.DELIVERY_FAILURE: 40,
    CanonicalStatus.EXCEPTION: 40,
    CanonicalStatus.RETURNED: 45,
    CanonicalStatus.DELIVERED: 50,
    CanonicalStatus.EXPIRED: 60,
}

# 终态：进入后不再接受自动更新（人工更正除外）
TERMINAL_STATUSES: frozenset[CanonicalStatus] = frozenset(
    {
        CanonicalStatus.DELIVERED,
        CanonicalStatus.RETURNED,
        CanonicalStatus.EXPIRED,
    }
)

# 仍在途、需要继续跟踪的状态（定时任务据此筛选）
IN_FLIGHT_STATUSES: frozenset[CanonicalStatus] = frozenset(
    {
        CanonicalStatus.UNKNOWN,
        CanonicalStatus.NOT_FOUND,
        CanonicalStatus.INFO_RECEIVED,
        CanonicalStatus.IN_TRANSIT,
        CanonicalStatus.OUT_FOR_DELIVERY,
        CanonicalStatus.AVAILABLE_FOR_PICKUP,
        CanonicalStatus.DELIVERY_FAILURE,
        CanonicalStatus.EXCEPTION,
    }
)


def parse_status(value: str | CanonicalStatus | None) -> CanonicalStatus:
    """把任意来源的状态值解析为 ``CanonicalStatus``；无法识别时返回 ``unknown``。"""

    if isinstance(value, CanonicalStatus):
        return value
    if not value:
        return CanonicalStatus.UNKNOWN
    text = str(value).strip().lower()
    for status in CanonicalStatus:
        if status.value == text:
            return status
    return CanonicalStatus.UNKNOWN


def is_terminal(status: CanonicalStatus) -> bool:
    return status in TERMINAL_STATUSES


def should_apply(
    current: CanonicalStatus | None,
    incoming: CanonicalStatus,
    *,
    manual: bool = False,
) -> bool:
    """判断是否允许用 ``incoming`` 覆盖 ``current``。

    - 无当前状态：始终允许；
    - ``manual=True``（运营人工更正）：始终允许，用于纠正服务商错误数据；
    - 当前状态已是终态：只接受同值（幂等）或更高序的终态，拒绝回退到在途；
    - 其余情况：``incoming`` 序数不低于 ``current`` 才允许写入。
    """

    if current is None:
        return True
    if manual:
        return True
    if current == incoming:
        return False
    if current in TERMINAL_STATUSES:
        return _STATUS_RANK.get(incoming, 0) > _STATUS_RANK.get(current, 0)
    return _STATUS_RANK.get(incoming, 0) >= _STATUS_RANK.get(current, 0)


def sort_for_display(statuses: list[CanonicalStatus]) -> list[CanonicalStatus]:
    """按流转序排序（C 端里程碑展示用），未知状态排末尾。"""

    return sorted(statuses, key=lambda s: _STATUS_RANK.get(s, -1))
