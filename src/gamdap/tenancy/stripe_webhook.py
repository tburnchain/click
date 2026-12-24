"""Stripe 웹훅 처리(§19.3) — 서명 검증 + 구독 상태 동기화.

서명 검증은 Stripe 표준 스킴(t=timestamp,v1=hmac_sha256(secret, "t.payload")).
금전 행위는 Stripe UI에서, 시스템은 상태만 반영한다.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from psycopg import Connection

# Stripe 이벤트 → 내부 구독 상태
_STATUS_MAP = {
    "customer.subscription.created": "active",
    "customer.subscription.updated": None,       # data.object.status 사용
    "customer.subscription.deleted": "canceled",
    "invoice.payment_failed": "past_due",
    "invoice.paid": "active",
}


def verify_stripe_signature(payload: str, sig_header: str, secret: str,
                            timestamp: int | None = None, tolerance: int = 300) -> bool:
    """Stripe-Signature 헤더 검증. timestamp 주입 시 허용오차(tolerance) 체크."""
    parts = dict(p.split("=", 1) for p in sig_header.split(",") if "=" in p)
    t = parts.get("t")
    v1 = parts.get("v1")
    if not t or not v1:
        return False
    signed_payload = f"{t}.{payload}"
    expected = hmac.new(secret.encode(), signed_payload.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, v1):
        return False
    if timestamp is not None:
        try:
            if abs(timestamp - int(t)) > tolerance:
                return False
        except ValueError:
            return False
    return True


def apply_stripe_event(event: dict[str, Any]) -> dict | None:
    """Stripe 이벤트 → 구독 업데이트 필드. 무관 이벤트는 None."""
    etype = event.get("type", "")
    if etype not in _STATUS_MAP:
        return None
    obj = (event.get("data") or {}).get("object") or {}
    # invoice.* 의 id 는 청구서 번호다. 구독 번호는 subscription 칸에 있다.
    sub_id = obj.get("subscription") if etype.startswith("invoice.") else obj.get("id")
    if not sub_id:
        return None
    status = _STATUS_MAP[etype]
    if status is None:  # updated → 객체 상태 반영
        raw = obj.get("status", "active")
        status = {"active": "active", "trialing": "trialing",
                  "past_due": "past_due", "canceled": "canceled",
                  "unpaid": "past_due"}.get(raw, "active")
    period_end = obj.get("current_period_end")  # epoch seconds (있으면)
    return {"external_sub_id": sub_id, "status": status, "current_period_end_epoch": period_end}


def sync_subscription(conn: Connection, update: dict) -> bool:
    """external_sub_id 기준으로 구독 상태 동기화."""
    from datetime import UTC, datetime

    period_end = None
    if update.get("current_period_end_epoch"):
        period_end = datetime.fromtimestamp(int(update["current_period_end_epoch"]), tz=UTC)
    n = conn.execute(
        "UPDATE core.subscriptions SET status=%s, current_period_end=COALESCE(%s, current_period_end) "
        "WHERE external_sub_id=%s",
        (update["status"], period_end, update["external_sub_id"]),
    ).rowcount
    return n > 0


def handle_event(conn: Connection, event: dict[str, Any]) -> bool:
    """이벤트 1건 반영. 같은 이벤트가 다시 와도 결과는 같다.

    결제창 완료(checkout.session.completed)의 metadata.order_id 로 우리 주문을 찾는다.
    """
    from gamdap.members import orders

    etype = event.get("type", "")
    obj = (event.get("data") or {}).get("object") or {}
    if etype == "checkout.session.completed":
        order_id = str((obj.get("metadata") or {}).get("order_id") or "")
        if obj.get("payment_status") != "paid" or not order_id.isdigit():
            return False
        # 첫 청구서 번호로 기록해 두면 곧이어 오는 invoice.paid 가 두 번 처리되지 않는다
        orders.confirm_order(conn, int(order_id), actor="stripe", provider="stripe",
                             external_ref=obj.get("invoice") or obj.get("id"),
                             external_sub_id=obj.get("subscription"))
        return True
    if etype == "invoice.paid":
        sub_id = obj.get("subscription")
        if not sub_id or obj.get("billing_reason") != "subscription_cycle":
            return False
        return orders.renew_from_invoice(conn, external_sub_id=sub_id, invoice_id=obj["id"])
    update = apply_stripe_event(event)
    return sync_subscription(conn, update) if update else False


def parse_event(payload: str) -> dict:
    return json.loads(payload)
