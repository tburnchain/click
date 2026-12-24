"""상품 수명주기 — 지난 상품·사라진 상품·겹친 상품을 화면에서 내린다.

삭제하지 않는다. is_active 를 끄고 사유(inactive_reason)를 남긴다.
  · expired   : 출발일이 지난 항공권
  · stale     : 공급원이 정상 응답했는데도 며칠째 보이지 않는 상품
  · duplicate : 같은 앱·콘텐츠가 다른 나라 스토어로 한 번 더 들어온 것
  · manual    : 운영자가 내린 것(자동으로 되살리지 않는다)

expired·stale 은 다시 수집되면 upsert 단계에서 되살아난다. duplicate 는 대표 상품이
내려가면 다음 순위가 자동으로 대표가 된다.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from gamdap.logging import get_logger

if TYPE_CHECKING:
    from psycopg import Connection

log = get_logger("ingest.lifecycle")

STALE_DAYS = 3
MIN_SEEN_SHARE = 0.5   # 최근 하루에 절반도 못 봤다면 공급원 장애로 보고 아무것도 내리지 않는다
RAW_RETENTION_DAYS = 14


def expire_departed(conn: Connection) -> int:
    """출발일이 지난 항공권을 내린다."""
    return conn.execute(
        "UPDATE core.offers o SET is_active=FALSE, inactive_reason='expired', delisted_at=now() "
        "FROM core.networks n WHERE n.id=o.network_id AND n.code='travelpayouts' AND o.is_active "
        "AND left(o.native_metric_json->>'departure_at',10) ~ '^\\d{4}-\\d{2}-\\d{2}$' "
        "AND left(o.native_metric_json->>'departure_at',10)::date < CURRENT_DATE").rowcount


def mark_stale(conn: Connection, network_code: str, *, days: int = STALE_DAYS) -> int:
    """며칠째 보이지 않는 상품을 내린다. 수집이 정상이었다는 증거가 있을 때만 움직인다."""
    row = conn.execute(
        "SELECT count(*) AS total, "
        "       count(*) FILTER (WHERE o.last_seen_at >= now() - interval '1 day') AS seen "
        "FROM core.offers o JOIN core.networks n ON n.id=o.network_id "
        "WHERE n.code=%s AND (o.is_active OR o.inactive_reason='duplicate')",
        (network_code,)).fetchone()
    total, seen = int(row["total"]), int(row["seen"])
    if total == 0 or seen / total < MIN_SEEN_SHARE:
        log.warning("lifecycle.stale_skipped", network=network_code, seen=seen, total=total)
        return 0
    return conn.execute(
        "UPDATE core.offers o SET is_active=FALSE, inactive_reason='stale', "
        "       delisted_at=COALESCE(o.delisted_at, now()) "
        "FROM core.networks n WHERE n.id=o.network_id AND n.code=%s "
        "AND (o.is_active OR o.inactive_reason='duplicate') "
        "AND o.last_seen_at < now() - make_interval(days => %s)",
        (network_code, days)).rowcount


def dedupe_storefronts(conn: Connection) -> dict[str, int]:
    """같은 Apple 콘텐츠는 한 건만 노출한다(한국 > 미국 > 일본). (숨김, 복귀) 건수 반환."""
    ranked = """
        WITH ranked AS (
            SELECT o.id, row_number() OVER (
                       PARTITION BY o.network_id, split_part(o.external_product_id,'-',1)
                       ORDER BY CASE split_part(o.external_product_id,'-',2)
                                  WHEN '' THEN 0 WHEN 'US' THEN 1 WHEN 'JP' THEN 2 ELSE 3 END,
                                o.id) AS rn
              FROM core.offers o JOIN core.networks n ON n.id=o.network_id
             WHERE n.code='apple_media' AND (o.is_active OR o.inactive_reason='duplicate'))
    """
    hidden = conn.execute(
        ranked + "UPDATE core.offers o SET is_active=FALSE, inactive_reason='duplicate', "
        "delisted_at=now() FROM ranked r WHERE r.id=o.id AND r.rn>1 AND o.is_active").rowcount
    restored = conn.execute(
        ranked + "UPDATE core.offers o SET is_active=TRUE, inactive_reason=NULL, delisted_at=NULL "
        "FROM ranked r WHERE r.id=o.id AND r.rn=1 AND NOT o.is_active").rowcount
    return {"hidden": hidden, "restored": restored}


def reprice(conn: Connection) -> int:
    """최신 환율로 원화·달러 환산가를 다시 계산한다(가격 자체가 그대로여도 환율은 움직인다)."""
    from gamdap.normalize.currency import CurrencyConverter

    conv = CurrencyConverter.load_latest(conn)
    if conv.as_of is None:
        return 0
    n = 0
    for r in conn.execute("SELECT DISTINCT price_currency AS c FROM core.offers "
                          "WHERE is_active AND price_currency IS NOT NULL").fetchall():
        from decimal import Decimal
        krw = conv.to_krw(Decimal(1000000), r["c"])
        usd = conv.to_usd(Decimal(1000000), r["c"])
        if krw is None and usd is None:
            continue
        n += conn.execute(
            "UPDATE core.offers SET price_krw=round(price_amount*%(k)s/1000000,4), "
            "price_usd=round(price_amount*%(u)s/1000000,4) "
            "WHERE is_active AND price_currency=%(c)s AND price_amount IS NOT NULL "
            "AND (price_krw IS DISTINCT FROM round(price_amount*%(k)s/1000000,4) "
            "  OR price_usd IS DISTINCT FROM round(price_amount*%(u)s/1000000,4))",
            {"k": krw, "u": usd, "c": r["c"]}).rowcount
    return n


def purge_raw(conn: Connection, days: int = RAW_RETENTION_DAYS) -> int:
    """원본 응답은 재처리용 임시 보관이다. 매일 쌓이므로 보존기간이 지나면 비운다."""
    return conn.execute("DELETE FROM bronze.raw_payloads WHERE fetched_at < now() - "
                        "make_interval(days => %s)", (days,)).rowcount
