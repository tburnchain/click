"""운영자 화면 API — 결제 확인·수집 현황·정산. 운영자 로그인 또는 admin 키가 필요하다."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from gamdap.api.auth import require_scope
from gamdap.db import transaction
from gamdap.members import orders

router = APIRouter(prefix="/api/v1/ops", tags=["ops"])
OPERATOR = Depends(require_scope("admin"))


def audit(conn, ctx: dict, action: str, target: str, **detail) -> None:  # noqa: ANN001
    actor = f"tenant:{ctx['tenant_id']}" if ctx.get("tenant_id") else "dev"
    conn.execute("INSERT INTO core.audit_log (actor, action, target, detail) VALUES (%s,%s,%s,%s)",
                 (actor, action, target, json.dumps(detail, ensure_ascii=False, default=str)))


@router.get("/summary")
def summary(_=OPERATOR) -> dict:
    with transaction() as conn:
        members = conn.execute(
            "SELECT count(*) AS total, count(*) FILTER (WHERE s.plan_code<>'free') AS paid "
            "FROM core.tenants t LEFT JOIN core.subscriptions s ON s.tenant_id=t.id "
            "AND s.status IN ('active','trialing') "
            "WHERE EXISTS (SELECT 1 FROM core.users u WHERE u.tenant_id=t.id)").fetchone()
        pending = conn.execute("SELECT count(*) n FROM core.plan_orders WHERE status='pending'"
                               ).fetchone()["n"]
        products = conn.execute(
            "SELECT n.code, n.display_name AS name, n.is_example, "
            "count(*) FILTER (WHERE o.is_active) AS active, "
            "count(*) FILTER (WHERE o.inactive_reason='duplicate') AS duplicate, "
            "count(*) FILTER (WHERE o.inactive_reason='expired') AS expired, "
            "count(*) FILTER (WHERE o.inactive_reason='stale') AS stale, "
            "max(o.last_seen_at) AS last_seen_at FROM core.offers o "
            "JOIN core.networks n ON n.id=o.network_id GROUP BY 1,2,3 ORDER BY 4 DESC").fetchall()
        clicks = conn.execute(
            "SELECT count(*) AS total, count(*) FILTER (WHERE payout_mode='direct') AS direct, "
            "count(*) FILTER (WHERE payout_mode='consigned') AS consigned, "
            "count(*) FILTER (WHERE payout_mode='none') AS none FROM core.touchpoints "
            "WHERE NOT is_bot AND occurred_at >= now()-interval '30 days'").fetchone()
        runs = conn.execute("SELECT id, status, started_at, finished_at, steps FROM core.job_runs "
                            "WHERE job='daily' ORDER BY id DESC LIMIT 7").fetchall()
        signals = conn.execute(
            "SELECT f.id, f.kind, f.severity, f.score, f.detected_at, p.display_name AS partner "
            "FROM core.fraud_signals f JOIN core.partners p ON p.id=f.partner_id "
            "WHERE f.resolved_at IS NULL ORDER BY f.detected_at DESC LIMIT 20").fetchall()
    return {"members": dict(members), "pending_orders": pending,
            "products": [dict(r) for r in products], "clicks": dict(clicks),
            "runs": [dict(r) for r in runs], "signals": [dict(r) for r in signals]}


@router.get("/orders")
def list_orders(status: str | None = Query(None, pattern="^(pending|paid|canceled)$"),
                _=OPERATOR) -> list[dict]:
    with transaction() as conn:
        return orders.list_orders(conn, status)


class ConfirmIn(BaseModel):
    reference: str | None = Field(None, max_length=120)


@router.post("/orders/{order_id}/confirm")
def confirm(order_id: int, body: ConfirmIn, ctx: dict = OPERATOR) -> dict:
    """입금을 확인했을 때 누른다. 등급이 열리고 포인트가 한 번 지급된다."""
    try:
        with transaction() as conn:
            r = orders.confirm_order(conn, order_id, actor=f"tenant:{ctx['tenant_id']}",
                                     external_ref=(body.reference or "").strip() or None)
            if not r["already"]:
                audit(conn, ctx, "order.confirm", f"order:{order_id}", reference=body.reference)
        return r
    except orders.OrderError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/orders/{order_id}/cancel")
def cancel(order_id: int, ctx: dict = OPERATOR) -> dict:
    with transaction() as conn:
        if not orders.cancel_order(conn, order_id):
            raise HTTPException(400, "대기 중인 신청이 아닙니다")
        audit(conn, ctx, "order.cancel", f"order:{order_id}")
    return {"order_id": order_id, "status": "canceled"}


@router.post("/signals/{signal_id}/resolve")
def resolve_signal(signal_id: int, ctx: dict = OPERATOR) -> dict:
    with transaction() as conn:
        n = conn.execute("UPDATE core.fraud_signals SET resolved_at=now() WHERE id=%s "
                         "AND resolved_at IS NULL", (signal_id,)).rowcount
        if not n:
            raise HTTPException(404, "열려 있는 신호가 아닙니다")
        audit(conn, ctx, "fraud.resolve", f"signal:{signal_id}")
    return {"id": signal_id, "resolved": True}
