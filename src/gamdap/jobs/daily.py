"""매일 한 번 도는 운영 작업 — 환율 → 수집 → 정리 → 점수 → 실적 → 구독.

원칙
  · 단계마다 따로 커밋한다. 한 공급원이 막혀도 나머지는 끝까지 간다.
  · 동시에 두 번 돌지 않는다(DB 자문 잠금).
  · 무엇이 됐고 무엇이 안 됐는지 core.job_runs 에 남긴다. 관리 화면이 그대로 보여준다.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

import psycopg

from gamdap.config import get_settings
from gamdap.db import transaction
from gamdap.logging import get_logger

log = get_logger("jobs.daily")

_LOCK_KEY = 7204025   # 임의 고정값 — 이 작업 전용 자문 잠금
_APPLE_COUNTRIES = ("KR", "US", "JP")


def _ingest(code: str, *, limit: int, connector: Any = None) -> dict:
    from gamdap.ingest import run_ingestion

    rep = run_ingestion(code, limit=limit, job_type="full", connector=connector)
    out = {"status": rep.status, "fetched": rep.fetched, "new": rep.stats.inserted,
           "changed": rep.stats.updated}
    if rep.errors:
        out["errors"] = rep.errors[:3]
    if rep.status == "failed":
        raise RuntimeError(json.dumps(out, ensure_ascii=False))
    return out


def _fx() -> dict:
    from gamdap.normalize.fx_source import sync_exchange_rates

    with transaction() as conn:
        return {"pairs": sync_exchange_rates(conn, provider="ecb")}


def _apple_discover(country: str) -> dict:
    from gamdap.connectors.itunes import ITunesConnector

    return _ingest("apple_media", limit=5000, connector=ITunesConnector(country=country))


def _apple_verify(country: str) -> dict:
    """오늘 검색에 안 걸린 상품을 번호로 조회해 가격·판매 여부를 확인한다."""
    from gamdap.connectors.itunes import ITunesConnector

    suffix = "" if country == "KR" else f"-{country}"
    with transaction() as conn:
        rows = conn.execute(
            "SELECT split_part(o.external_product_id,'-',1) AS id FROM core.offers o "
            "JOIN core.networks n ON n.id=o.network_id WHERE n.code='apple_media' "
            "AND (o.is_active OR o.inactive_reason='duplicate') "
            "AND o.external_product_id = split_part(o.external_product_id,'-',1) || %s "
            "AND o.last_seen_at < now() - interval '20 hours' ORDER BY o.last_seen_at",
            (suffix,)).fetchall()
    ids = [r["id"] for r in rows]
    if not ids:
        return {"checked": 0}
    out = _ingest("apple_media", limit=len(ids),
                  connector=ITunesConnector(country=country, lookup_ids=ids))
    return {"checked": len(ids), "still_sold": out["fetched"], **out}


def _travel() -> dict:
    if not get_settings().travelpayouts_token:
        return {"skipped": "API 토큰 없음"}
    return _ingest("travelpayouts", limit=5000)


def _lifecycle() -> dict:
    from gamdap.ingest import lifecycle as lc

    out: dict[str, Any] = {}
    with transaction() as conn:
        out["repriced"] = lc.reprice(conn)
        out["expired"] = lc.expire_departed(conn)
        for code in ("apple_media", "travelpayouts"):
            out[f"stale_{code}"] = lc.mark_stale(conn, code)
        out["duplicate"] = lc.dedupe_storefronts(conn)
        out["raw_purged"] = lc.purge_raw(conn)
        conn.execute("UPDATE core.ingestion_jobs SET status='failed', finished_at=now(), "
                     "error='중단됨' WHERE status='running' AND started_at < now()-interval '6 hours'")
    return out


def _resolve() -> dict:
    from gamdap.ingest.entity_resolution import resolve_products

    linked = created = review = 0
    for _ in range(20):
        with transaction() as conn:
            s = resolve_products(conn)
        linked, created, review = linked + s.linked, created + s.created, review + s.review
        if s.linked + s.created + s.review == 0:
            break
    return {"linked": linked, "created": created, "review": review}


def _analytics() -> dict:
    from gamdap.analytics import compute_scores
    from gamdap.analytics.classification import compute_classifications
    from gamdap.analytics.opportunities import scan_opportunities

    out = {}
    for name, fn in (("scored", compute_scores), ("classified", compute_classifications),
                     ("events", scan_opportunities)):
        with transaction() as conn:
            out[name] = fn(conn)
    return out


def _growth() -> dict:
    from gamdap.growth import service as gs

    return {k: v if isinstance(v, int) else {a: str(b) for a, b in v.items()}
            for k, v in gs.pipeline(transaction).items()}


def _subscriptions() -> dict:
    from gamdap.members import orders

    with transaction() as conn:
        return {"expired": orders.expire_due(conn)}


def _housekeeping() -> dict:
    from gamdap.db.partitions import ensure_month_partitions

    with transaction() as conn:
        made = ensure_month_partitions(conn, months_ahead=2)
        sessions = conn.execute("DELETE FROM core.api_keys WHERE label='session' "
                                "AND expires_at < now() - interval '7 days'").rowcount
        conn.execute("DELETE FROM core.partner_sessions WHERE expires_at < now() - interval '7 days'")
        conn.execute("DELETE FROM core.auth_failures WHERE at < now() - interval '1 day'")
    return {"partitions": len(made), "sessions_removed": sessions}


def steps(include_ingest: bool = True) -> list[tuple[str, Callable[[], dict]]]:
    ingest: list[tuple[str, Callable[[], dict]]] = []
    if include_ingest:
        ingest = [("환율", _fx)]
        ingest += [(f"Apple {c} 신상품", lambda c=c: _apple_discover(c)) for c in _APPLE_COUNTRIES]
        ingest += [(f"Apple {c} 판매 확인", lambda c=c: _apple_verify(c)) for c in _APPLE_COUNTRIES]
        ingest += [("항공권", _travel)]
    return [*ingest, ("상품 정리", _lifecycle), ("상품 묶기", _resolve), ("수익 점수", _analytics),
            ("실적 집계", _growth), ("구독 만료", _subscriptions), ("청소", _housekeeping)]


def run_daily(include_ingest: bool = True) -> dict:
    """전체 실행. {"status", "steps"} 반환. 이미 돌고 있으면 status='busy'."""
    lock = psycopg.connect(get_settings().db_dsn, autocommit=True)
    try:
        if not lock.execute("SELECT pg_try_advisory_lock(%s)", (_LOCK_KEY,)).fetchone()[0]:
            return {"status": "busy", "steps": []}
        # 잠금을 얻었다 = 이전 실행은 끝났거나 죽었다
        lock.execute("UPDATE core.job_runs SET status='failed', finished_at=now() "
                     "WHERE job='daily' AND status='running'")
        run_id = lock.execute("INSERT INTO core.job_runs (job) VALUES ('daily') RETURNING id"
                              ).fetchone()[0]
        done: list[dict] = []
        for name, fn in steps(include_ingest):
            t0 = time.monotonic()
            try:
                item = {"name": name, "ok": True, "result": fn()}
            except Exception as exc:  # noqa: BLE001 — 단계 격리: 하나가 죽어도 다음으로
                log.error("daily.step_failed", step=name, error=str(exc)[:300])
                item = {"name": name, "ok": False, "error": str(exc)[:500]}
            item["sec"] = round(time.monotonic() - t0, 1)
            done.append(item)
            lock.execute("UPDATE core.job_runs SET steps=%s WHERE id=%s",
                         (json.dumps(done, ensure_ascii=False, default=str), run_id))
        failed = sum(1 for d in done if not d["ok"])
        status = "success" if not failed else "failed" if failed == len(done) else "partial"
        lock.execute("UPDATE core.job_runs SET status=%s, finished_at=now() WHERE id=%s",
                     (status, run_id))
        log.info("daily.done", status=status, failed=failed)
        return {"status": status, "steps": done}
    finally:
        lock.close()
