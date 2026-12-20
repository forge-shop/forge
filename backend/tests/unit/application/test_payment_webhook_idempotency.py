"""支付 Webhook 事件级幂等（TM-03）单元测试。

覆盖三层：
1. 去重键生成：事件 ID 优先 / 请求体指纹兜底 / 超长截断；
2. 认领 SQL：必须是 PostgreSQL 原子 upsert（ON CONFLICT + WHERE 可重试 + RETURNING）；
3. 路由编排：重复事件短路、成功落 processed、异常落 failed 并继续抛出让渠道重投。
全程不触真实数据库：用最小 FakeSession 捕获语句与状态。
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from sqlalchemy.dialects import postgresql
from starlette.requests import Request

from forge.api.v1 import webhooks as webhooks_module
from forge.application.services import payment_webhook_idempotency as idem
from forge.application.services.payment_gateway import WebhookEvent
from forge.application.services.payment_stripe import StripeChannel

WEBHOOK_SECRET = "whsec_test_secret"


# ---------------------------------------------------------------------------
# fixtures / fakes
# ---------------------------------------------------------------------------


class _FakeResult:
    def __init__(self, value: Any) -> None:
        self._value = value

    def scalar_one_or_none(self) -> Any:
        return self._value


class _FakeSession:
    """只实现幂等服务用到的 execute/get/flush/commit/rollback。"""

    def __init__(self, claim_result: Any = None) -> None:
        self.claim_result = claim_result
        self.statements: list[Any] = []
        self.records: dict[Any, Any] = {}
        self.commits = 0
        self.rollbacks = 0
        self.flushes = 0

    async def execute(self, stmt: Any) -> _FakeResult:
        self.statements.append(stmt)
        return _FakeResult(self.claim_result)

    async def get(self, _model: Any, pk: Any) -> Any:
        return self.records.get(pk)

    async def flush(self) -> None:
        self.flushes += 1

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1


@dataclass
class _FakeRecord:
    status: str = idem.STATUS_PROCESSING
    processed_at: Any = None
    last_error: str | None = None
    order_id: Any = None


class _FakeChannel:
    def __init__(self, event: WebhookEvent) -> None:
        self._event = event

    async def handle_webhook(
        self, headers: dict[str, Any], body: dict[str, Any], raw_body: bytes | None = None
    ) -> WebhookEvent:
        return self._event


class _FakeRegistry:
    def __init__(self, channel: _FakeChannel) -> None:
        self._channel = channel

    def get(self, _name: str) -> _FakeChannel:
        return self._channel


def _request(body: bytes) -> Request:
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/webhooks/stripe",
        "headers": [(b"content-type", b"application/json")],
    }

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": body, "more_body": False}

    return Request(scope, receive)


# ---------------------------------------------------------------------------
# 1. 去重键
# ---------------------------------------------------------------------------


def test_payload_fingerprint_is_stable_sha256() -> None:
    body = b'{"id":"evt_1"}'
    assert idem.payload_fingerprint(body) == hashlib.sha256(body).hexdigest()
    assert idem.payload_fingerprint(body) == idem.payload_fingerprint(body)
    assert idem.payload_fingerprint(body) != idem.payload_fingerprint(b'{"id":"evt_2"}')
    assert len(idem.payload_fingerprint(b"")) == 64


def test_event_key_prefers_channel_event_id() -> None:
    assert idem.event_key("evt_abc", "fingerprint") == "evt_abc"


def test_event_key_falls_back_to_fingerprint_and_truncates() -> None:
    assert idem.event_key(None, "deadbeef") == "sha256:deadbeef"
    assert idem.event_key("   ", "deadbeef") == "sha256:deadbeef"
    long_id = "evt_" + "x" * 400
    assert len(idem.event_key(long_id, "deadbeef")) == idem.EVENT_ID_MAX_LEN


# ---------------------------------------------------------------------------
# 2. 认领 SQL 与状态机
# ---------------------------------------------------------------------------


async def test_claim_event_uses_atomic_postgres_upsert() -> None:
    session = _FakeSession(claim_result="record-1")

    claim = await idem.claim_event(
        session,  # type: ignore[arg-type]
        channel="stripe",
        event_id="evt_1",
        event_type="payment.captured",
        payload_hash="hash1",
    )

    assert claim.claimed is True
    assert claim.record_id == "record-1"
    assert len(session.statements) == 1
    sql = str(session.statements[0].compile(dialect=postgresql.dialect()))
    # 冲突键必须落在 (channel, event_id) 唯一约束上
    assert "ON CONFLICT (channel, event_id) DO UPDATE" in sql
    # 只有 failed / 超时 processing 才允许重新认领
    assert "WHERE" in sql
    assert "payment_webhook_events.status = " in sql
    assert "RETURNING payment_webhook_events.id" in sql
    # 计数器自增（attempts = attempts + 1），保证可观测重投次数
    assert "attempts = (payment_webhook_events.attempts + " in sql


async def test_claim_event_reports_duplicate_when_no_row_returned() -> None:
    session = _FakeSession(claim_result=None)

    claim = await idem.claim_event(
        session,  # type: ignore[arg-type]
        channel="stripe",
        event_id="evt_dup",
        event_type="payment.captured",
        payload_hash="hash1",
    )

    assert claim.claimed is False
    assert claim.event_key == "evt_dup"


async def test_mark_processed_and_failed_update_status() -> None:
    session = _FakeSession()
    processed = _FakeRecord()
    failed = _FakeRecord()
    session.records = {"p1": processed, "f1": failed}

    await idem.mark_processed(session, "p1", order_id="order-1")  # type: ignore[arg-type]
    assert processed.status == idem.STATUS_PROCESSED
    assert processed.processed_at is not None
    assert processed.order_id == "order-1"

    await idem.mark_failed(session, "f1", error="x" * 900)  # type: ignore[arg-type]
    assert failed.status == idem.STATUS_FAILED
    assert failed.last_error is not None
    assert len(failed.last_error) == idem.LAST_ERROR_MAX_LEN


# ---------------------------------------------------------------------------
# 3. Stripe 事件 ID 提取
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _stripe_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_DUMMY")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", WEBHOOK_SECRET)
    monkeypatch.setenv("STRIPE_API_BASE", "https://api.stripe.test")


def _sign(raw: bytes, secret: str = WEBHOOK_SECRET, timestamp: int | None = None) -> str:
    ts = str(timestamp if timestamp is not None else int(time.time()))
    digest = hmac.new(secret.encode(), ts.encode() + b"." + raw, hashlib.sha256).hexdigest()
    return f"t={ts},v1={digest}"


async def _no_call(request: httpx.Request) -> httpx.Response:  # pragma: no cover - guard
    raise AssertionError(f"unexpected network call: {request.method} {request.url}")


async def test_stripe_webhook_exposes_event_id() -> None:
    payload = {
        "id": "evt_123",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_test_1",
                "payment_intent": "pi_test_1",
                "payment_status": "paid",
                "amount_total": 1999,
                "currency": "usd",
            }
        },
    }
    raw = json.dumps(payload).encode()
    channel = StripeChannel(transport=httpx.MockTransport(_no_call))

    event = await channel.handle_webhook({"stripe-signature": _sign(raw)}, payload, raw)

    assert event.event_id == "evt_123"
    assert event.event_type == "payment.captured"
    assert event.session_id == "cs_test_1"


def test_webhook_event_event_id_defaults_to_none() -> None:
    event = WebhookEvent(channel="paypal", event_type="payment.captured")
    assert event.event_id is None


# ---------------------------------------------------------------------------
# 4. 路由编排：短路 / 成功 / 失败
# ---------------------------------------------------------------------------


def _patch_router(
    monkeypatch: pytest.MonkeyPatch,
    *,
    event: WebhookEvent,
    claim: idem.EventClaim,
) -> dict[str, Any]:
    calls: dict[str, Any] = {"applied": 0, "processed": None, "failed": None}

    monkeypatch.setattr(webhooks_module.payment_config_service, "refresh", _async_noop)
    monkeypatch.setattr(
        webhooks_module,
        "get_payment_registry",
        lambda: _FakeRegistry(_FakeChannel(event)),
    )
    monkeypatch.setattr(webhooks_module, "claim_event", _make_claim(claim))

    async def _apply(db: Any, channel: str, ev: WebhookEvent) -> Any:
        calls["applied"] += 1
        return _FakeOrder()

    async def _mark_processed(db: Any, record_id: Any, *, order_id: Any = None) -> None:
        calls["processed"] = order_id

    async def _mark_failed(db: Any, record_id: Any, *, error: str) -> None:
        calls["failed"] = error

    monkeypatch.setattr(webhooks_module, "_apply_event", _apply)
    monkeypatch.setattr(webhooks_module, "mark_processed", _mark_processed)
    monkeypatch.setattr(webhooks_module, "mark_failed", _mark_failed)
    return calls


class _FakeOrder:
    id = "order-1"


async def _async_noop(_db: Any = None) -> None:
    return None


def _make_claim(claim: idem.EventClaim) -> Any:
    def _claim(db: Any, **kwargs: Any) -> Any:
        async def _coro() -> idem.EventClaim:
            return claim

        return _coro()

    return _claim


async def test_router_short_circuits_duplicate_event(monkeypatch: pytest.MonkeyPatch) -> None:
    body = b'{"id":"evt_dup","type":"checkout.session.completed","data":{"object":{"id":"cs_1"}}}'
    calls = _patch_router(
        monkeypatch,
        event=WebhookEvent(channel="stripe", event_type="payment.captured", event_id="evt_dup"),
        claim=idem.EventClaim(claimed=False, event_key="evt_dup"),
    )
    session = _FakeSession()

    result = await webhooks_module.receive_webhook("stripe", _request(body), session)  # type: ignore[arg-type]

    assert result == {"received": "true", "duplicate": "true"}
    assert calls["applied"] == 0
    assert calls["processed"] is None
    assert session.commits == 1  # 仅提交认领结果（无变更）


async def test_router_marks_processed_after_success(monkeypatch: pytest.MonkeyPatch) -> None:
    body = b'{"id":"evt_ok","type":"checkout.session.completed","data":{"object":{"id":"cs_1"}}}'
    calls = _patch_router(
        monkeypatch,
        event=WebhookEvent(channel="stripe", event_type="payment.captured", event_id="evt_ok"),
        claim=idem.EventClaim(claimed=True, record_id="rec-1", event_key="evt_ok"),
    )
    session = _FakeSession()

    result = await webhooks_module.receive_webhook("stripe", _request(body), session)  # type: ignore[arg-type]

    assert result == {"received": "true", "duplicate": "false"}
    assert calls["applied"] == 1
    assert calls["processed"] == "order-1"
    assert session.commits == 2  # 认领事务 +（业务+processed）事务


async def test_router_marks_failed_and_reraises(monkeypatch: pytest.MonkeyPatch) -> None:
    body = b'{"id":"evt_bad","type":"checkout.session.completed","data":{"object":{"id":"cs_1"}}}'
    calls = _patch_router(
        monkeypatch,
        event=WebhookEvent(channel="stripe", event_type="payment.captured", event_id="evt_bad"),
        claim=idem.EventClaim(claimed=True, record_id="rec-2", event_key="evt_bad"),
    )

    async def _boom(db: Any, channel: str, ev: WebhookEvent) -> Any:
        raise RuntimeError("db down")

    monkeypatch.setattr(webhooks_module, "_apply_event", _boom)
    session = _FakeSession()

    with pytest.raises(RuntimeError):
        await webhooks_module.receive_webhook("stripe", _request(body), session)  # type: ignore[arg-type]

    assert calls["processed"] is None
    assert calls["failed"] is not None and "db down" in calls["failed"]
    assert session.rollbacks == 1
    assert session.commits == 2  # 认领事务 + failed 落库事务
