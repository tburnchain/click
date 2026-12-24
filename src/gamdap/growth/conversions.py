"""전환 상태 전이 — 포스트백·리포트·운영자 등록이 모두 같은 규칙을 따른다.

네트워크는 같은 주문을 여러 번 알려준다: 처음엔 '대기', 나중에 '승인' 또는 '반려(반품)'.
두 번째 알림을 '중복'이라고 버리면 승인도 환수도 영영 반영되지 않는다.

기여 배분(attributions)은 언제든 다시 계산할 수 있는 파생값이므로, 상태나 금액이 바뀌면
지운다. 다음 집계 때 새 값으로 다시 만들어지고, 이미 정산에 실린 금액과의 차이는
정산 원장이 자동으로 환수·보정한다(service.build_settlement).
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from psycopg import Connection

STATUSES = ("pending", "approved", "rejected", "paid")


def lock_order(conn: Connection, network_id: int | None, order_ref: str) -> None:
    """같은 주문 알림이 동시에 와도 한 줄로 세운다."""
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 7))",
                 (f"{network_id}:{order_ref}",))


def find_order(conn: Connection, network_id: int | None, order_ref: str) -> dict | None:
    row = conn.execute(
        "SELECT id, occurred_at, status, gross_amount, commission_amount, commission_krw, currency "
        "FROM core.conversions WHERE network_id IS NOT DISTINCT FROM %s AND order_ref=%s "
        "ORDER BY occurred_at LIMIT 1", (network_id, order_ref)).fetchone()
    return dict(row) if row else None


def apply_update(conn: Connection, cv: dict, *, status: str | None,
                 gross_amount: Decimal | None = None, commission_amount: Decimal | None = None,
                 commission_krw: Decimal | None = None) -> bool:
    """이미 있는 전환에 새 소식을 반영한다. 실제로 바뀐 게 있으면 True.

    승인된 주문이 뒤늦은 '대기' 알림으로 되돌아가지는 않는다(알림은 순서가 뒤바뀔 수 있다).
    """
    new_status = status or cv["status"]
    if new_status == "pending" and cv["status"] != "pending":
        new_status = cv["status"]

    def changed(new: Decimal | None, old: object) -> bool:
        return new is not None and (old is None or Decimal(str(old)) != new)

    status_changed = new_status != cv["status"]
    money_changed = changed(commission_amount, cv["commission_amount"]) or changed(
        commission_krw, cv["commission_krw"])
    if not status_changed and not money_changed and not changed(gross_amount, cv["gross_amount"]):
        return False
    conn.execute(
        "UPDATE core.conversions SET status=%s, gross_amount=COALESCE(%s, gross_amount), "
        "commission_amount=COALESCE(%s, commission_amount), "
        "commission_krw=COALESCE(%s, commission_krw), "
        "approved_at=CASE WHEN %s IN ('approved','paid') THEN COALESCE(approved_at, now()) END "
        "WHERE id=%s AND occurred_at=%s",
        (new_status, gross_amount, commission_amount, commission_krw, new_status,
         cv["id"], cv["occurred_at"]))
    if status_changed or money_changed:
        conn.execute("DELETE FROM core.attributions WHERE conversion_id=%s", (cv["id"],))
    return True


def backfill_krw(conn: Connection) -> int:
    """환율이 없어 원화 금액을 비워 둔 전환을 채운다."""
    rows = conn.execute(
        "UPDATE core.conversions c SET commission_krw = round(c.commission_amount * r.rate, 4) "
        "FROM (SELECT DISTINCT ON (base_currency) base_currency, rate FROM core.exchange_rates "
        "      WHERE quote_currency='KRW' ORDER BY base_currency, as_of DESC) r "
        "WHERE c.commission_krw IS NULL AND c.commission_amount IS NOT NULL "
        "AND c.currency=r.base_currency RETURNING c.id").fetchall()
    if rows:
        conn.execute("DELETE FROM core.attributions WHERE conversion_id = ANY(%s)",
                     ([r["id"] for r in rows],))
    return len(rows)
