"""구독 주문 — '신청'과 '결제 확인'을 나눈다.

신청만으로는 아무것도 지급하지 않는다. 결제가 확인된 순간에만
  기간 시작·연장 → 포인트 1회 지급 → 추천인 보상(첫 결제 1회)
이 한 트랜잭션으로 일어난다. 같은 주문을 두 번 확인해도 결과는 한 번이다.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from gamdap.members import points

if TYPE_CHECKING:
    from psycopg import Connection

# 추천한 사람이 받는 포인트(추천받은 회원의 첫 결제 때 한 번)
REFERRAL_REWARD = {"basic": 50, "pro": 100, "premium": 200, "vip": 300}
_LIVE = "status IN ('active','trialing')"


class OrderError(Exception):
    pass


def current_order(conn: Connection, tenant_id: int) -> dict | None:
    row = conn.execute(
        "SELECT o.id, o.plan_code, p.display_name AS plan_name, o.amount_usd, o.status, "
        "o.created_at FROM core.plan_orders o JOIN core.plans p ON p.code=o.plan_code "
        "WHERE o.tenant_id=%s AND o.status='pending'", (tenant_id,)).fetchone()
    return dict(row) if row else None


def create_order(conn: Connection, tenant_id: int, plan_code: str) -> dict:
    """구독 신청. 대기 중인 신청이 있으면 새 신청으로 바꾼다."""
    plan = conn.execute("SELECT code, price_monthly_usd FROM core.plans "
                        "WHERE code=%s AND tier IS NOT NULL", (plan_code,)).fetchone()
    if plan is None:
        raise OrderError("유효하지 않은 구독 등급입니다")
    points.lock_tenant(conn, tenant_id)
    pending = current_order(conn, tenant_id)
    if pending and pending["plan_code"] == plan_code:
        return pending
    conn.execute("UPDATE core.plan_orders SET status='canceled' "
                 "WHERE tenant_id=%s AND status='pending'", (tenant_id,))
    conn.execute("INSERT INTO core.plan_orders (tenant_id, plan_code, amount_usd) VALUES (%s,%s,%s)",
                 (tenant_id, plan_code, plan["price_monthly_usd"]))
    order = current_order(conn, tenant_id)
    assert order is not None
    return order


def cancel_order(conn: Connection, order_id: int, tenant_id: int | None = None) -> bool:
    return conn.execute(
        "UPDATE core.plan_orders SET status='canceled' WHERE id=%s AND status='pending' "
        "AND (%s::bigint IS NULL OR tenant_id=%s)", (order_id, tenant_id, tenant_id)).rowcount > 0


def _activate(conn: Connection, tenant_id: int, plan_code: str, *, provider: str,
              external_sub_id: str | None) -> dict:
    """한 달 구독을 시작하거나 잇는다. 같은 등급이면 남은 기간 뒤에 붙인다."""
    cur = conn.execute(
        f"SELECT id, plan_code, current_period_end FROM core.subscriptions "
        f"WHERE tenant_id=%s AND {_LIVE} ORDER BY id DESC LIMIT 1", (tenant_id,)).fetchone()
    if cur:
        return conn.execute(
            "UPDATE core.subscriptions SET plan_code=%(p)s, status='active', billing_provider=%(b)s, "
            "external_sub_id=COALESCE(%(x)s, external_sub_id), "
            "current_period_end = (CASE WHEN plan_code=%(p)s AND current_period_end > now() "
            "  THEN current_period_end ELSE now() END) + interval '1 month' "
            "WHERE id=%(id)s RETURNING current_period_end",
            {"p": plan_code, "b": provider, "x": external_sub_id, "id": cur["id"]}).fetchone()
    return conn.execute(
        "INSERT INTO core.subscriptions (tenant_id, plan_code, status, billing_provider, "
        "external_sub_id, current_period_end) VALUES (%s,%s,'active',%s,%s, now()+interval '1 month') "
        "RETURNING current_period_end", (tenant_id, plan_code, provider, external_sub_id)).fetchone()


def _reward_referrer(conn: Connection, tenant_id: int, plan_code: str, tier: str) -> None:
    t = conn.execute("SELECT referred_by FROM core.tenants WHERE id=%s", (tenant_id,)).fetchone()
    if not t or not t["referred_by"] or t["referred_by"] == tenant_id:
        return
    reward = REFERRAL_REWARD.get(tier, 50)
    first = conn.execute(
        "INSERT INTO core.referrals (referrer_tenant_id, referred_tenant_id, plan_code, reward_points) "
        "VALUES (%s,%s,%s,%s) ON CONFLICT (referred_tenant_id) DO NOTHING RETURNING id",
        (t["referred_by"], tenant_id, plan_code, reward)).fetchone()
    if first:
        points.grant(conn, t["referred_by"], reward, reason="referral_bonus",
                     ref=f"referral:{first['id']}")


def confirm_order(conn: Connection, order_id: int, *, actor: str, provider: str = "manual",
                  external_ref: str | None = None, external_sub_id: str | None = None) -> dict:
    """결제 확인. 이미 확인된 주문이면 그대로 돌려준다(두 번 지급하지 않는다)."""
    owner = conn.execute("SELECT tenant_id FROM core.plan_orders WHERE id=%s", (order_id,)).fetchone()
    if owner is None:
        raise OrderError("주문을 찾을 수 없습니다")
    points.lock_tenant(conn, owner["tenant_id"])   # 회원 → 주문 순서로 잠근다(교착 방지)
    o = conn.execute(
        "SELECT o.*, p.monthly_points, p.tier FROM core.plan_orders o "
        "JOIN core.plans p ON p.code=o.plan_code WHERE o.id=%s FOR UPDATE OF o",
        (order_id,)).fetchone()
    if o["status"] == "paid":
        return {"order_id": order_id, "status": "paid", "already": True,
                "tenant_id": o["tenant_id"], "period_end": o["period_end"]}
    # 결제사가 '돈을 받았다'고 알려온 주문은 회원이 그 사이 취소했더라도 유효하다
    if o["status"] != "pending" and provider != "stripe":
        raise OrderError("취소된 주문입니다")
    sub = _activate(conn, o["tenant_id"], o["plan_code"], provider=provider,
                    external_sub_id=external_sub_id)
    points.grant(conn, o["tenant_id"], int(o["monthly_points"]), reason="subscription_grant",
                 ref=f"order:{order_id}")
    _reward_referrer(conn, o["tenant_id"], o["plan_code"], o["tier"])
    conn.execute(
        "UPDATE core.plan_orders SET status='paid', paid_at=now(), confirmed_by=%s, provider=%s, "
        "external_ref=COALESCE(%s, external_ref), period_end=%s WHERE id=%s",
        (actor, provider, external_ref, sub["current_period_end"], order_id))
    return {"order_id": order_id, "status": "paid", "already": False,
            "tenant_id": o["tenant_id"], "period_end": sub["current_period_end"]}


def renew_from_invoice(conn: Connection, *, external_sub_id: str, invoice_id: str) -> bool:
    """결제사 정기결제 1회분 → 유료 주문을 만들어 같은 길로 처리한다."""
    sub = conn.execute(
        "SELECT s.tenant_id, s.plan_code, p.price_monthly_usd FROM core.subscriptions s "
        "JOIN core.plans p ON p.code=s.plan_code WHERE s.external_sub_id=%s "
        "ORDER BY s.id DESC LIMIT 1", (external_sub_id,)).fetchone()
    if sub is None:
        return False
    points.lock_tenant(conn, sub["tenant_id"])
    if conn.execute("SELECT 1 FROM core.plan_orders WHERE provider='stripe' AND external_ref=%s",
                    (invoice_id,)).fetchone():
        return True
    conn.execute("UPDATE core.plan_orders SET status='canceled' WHERE tenant_id=%s "
                 "AND status='pending'", (sub["tenant_id"],))
    oid = conn.execute(
        "INSERT INTO core.plan_orders (tenant_id, plan_code, amount_usd, provider, external_ref) "
        "VALUES (%s,%s,%s,'stripe',%s) RETURNING id",
        (sub["tenant_id"], sub["plan_code"], sub["price_monthly_usd"], invoice_id)).fetchone()["id"]
    confirm_order(conn, oid, actor="stripe", provider="stripe", external_ref=invoice_id,
                  external_sub_id=external_sub_id)
    return True


def expire_due(conn: Connection) -> int:
    """기간이 끝난 구독을 무료로 돌린다. 이미 세운 가게는 닫지 않는다(새로 세우는 것만 막힌다)."""
    rows = conn.execute(
        f"UPDATE core.subscriptions SET status='canceled' WHERE {_LIVE} AND plan_code<>'free' "
        "AND current_period_end < now() RETURNING tenant_id").fetchall()
    for r in rows:
        conn.execute("INSERT INTO core.subscriptions (tenant_id, plan_code, status, billing_provider) "
                     "VALUES (%s,'free','active','none')", (r["tenant_id"],))
    return len(rows)


def list_orders(conn: Connection, status: str | None = None, limit: int = 100) -> list[dict]:
    rows = conn.execute(
        "SELECT o.id, o.tenant_id, t.name AS member, t.owner_email AS email, o.plan_code, "
        "p.display_name AS plan_name, o.amount_usd, o.status, o.provider, o.created_at, o.paid_at, "
        "o.period_end, o.confirmed_by FROM core.plan_orders o "
        "JOIN core.tenants t ON t.id=o.tenant_id JOIN core.plans p ON p.code=o.plan_code "
        "WHERE (%s::text IS NULL OR o.status=%s) ORDER BY o.id DESC LIMIT %s",
        (status, status, limit)).fetchall()
    return [dict(r) for r in rows]
