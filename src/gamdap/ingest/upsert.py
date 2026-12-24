"""멱등 UPSERT(설계 부록 A) — 변경분만 반영, 이력은 트리거가 적재.

RETURNING (xmax = 0) 로 INSERT/UPDATE 를 구분한다:
    xmax = 0  → 신규 INSERT
    xmax ≠ 0  → 실제 UPDATE(값 변경)
    반환 없음  → 충돌+무변경(값은 그대로, '확인 시각'만 갱신)
"""

from __future__ import annotations

from dataclasses import dataclass

from psycopg import Connection

from gamdap.domain.schemas import NormalizedOffer

_COLS = [
    "network_id", "external_product_id", "title", "landing_url", "thumbnail_url", "offer_type",
    "price_amount", "price_currency", "price_krw", "price_usd",
    "billing_type", "commission_kind", "commission_rate", "commission_fixed_amount",
    "commission_currency", "stock_status", "stock_quantity", "native_rank",
    "native_metric_json", "raw_category", "data_source", "fetched_at", "raw_ref", "needs_review",
]
# 갱신 대상(자연키·원본 참조 제외)
_SET_COLS = [c for c in _COLS if c not in ("network_id", "external_product_id", "data_source",
                                           "raw_ref", "native_rank")]
# 이 중 하나라도 달라지면 '바뀐 상품'으로 센다
_DIFF_COLS = ["price_amount", "price_krw", "commission_rate", "commission_fixed_amount",
              "stock_status", "stock_quantity", "title", "landing_url", "thumbnail_url",
              "offer_type", "native_metric_json"]
_CONFLICT_SQL = (
    " ON CONFLICT (network_id, external_product_id) DO UPDATE SET "
    + ", ".join(f"{c}=EXCLUDED.{c}" for c in _SET_COLS)
    # 개별 조회(lookup)는 순위를 모른다 → 있던 순위를 지우지 않는다
    + ", native_rank=COALESCE(EXCLUDED.native_rank, core.offers.native_rank)"
    + " WHERE "
    + " OR ".join(f"core.offers.{c} IS DISTINCT FROM EXCLUDED.{c}" for c in _DIFF_COLS)
    + " OR (EXCLUDED.native_rank IS NOT NULL"
      " AND core.offers.native_rank IS DISTINCT FROM EXCLUDED.native_rank)"
    + " RETURNING (xmax = 0) AS inserted"
)
# 값이 그대로여도 '오늘도 팔리고 있음'은 기록해야 한다. 지난/사라진 상품은 다시 보이면 되살린다.
_SEEN_SQL = (
    "UPDATE core.offers SET last_seen_at=%s, fetched_at=GREATEST(fetched_at, %s), "
    "is_active = is_active OR inactive_reason IN ('stale','expired'), "
    "inactive_reason = CASE WHEN inactive_reason IN ('stale','expired') THEN NULL "
    "                       ELSE inactive_reason END, "
    "delisted_at = CASE WHEN inactive_reason IN ('stale','expired') THEN NULL ELSE delisted_at END "
    "WHERE network_id=%s AND external_product_id = ANY(%s)"
)


@dataclass
class UpsertStats:
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0

    @property
    def upserted(self) -> int:
        return self.inserted + self.updated

    @property
    def changed(self) -> int:
        return self.inserted + self.updated


def _params(o: NormalizedOffer) -> dict:
    import json

    d = o.model_dump(mode="python")
    # enum → str, dict → json 문자열(psycopg jsonb 어댑터가 있으면 dict 그대로도 가능하나 안전하게)
    for k in ("offer_type", "billing_type", "commission_kind", "stock_status", "data_source"):
        v = d.get(k)
        d[k] = str(v) if v is not None else None
    d["native_metric_json"] = json.dumps(o.native_metric_json, ensure_ascii=False)
    return d


def _row_tuple(o: NormalizedOffer) -> tuple:
    p = _params(o)
    return tuple(p[c] for c in _COLS)


def upsert_offers(conn: Connection, offers: list[NormalizedOffer]) -> UpsertStats:
    """멱등 UPSERT. (행 단위 구현을 벌크로 통합 — 동작 차이가 생기지 않게 한 길로만 간다)"""
    return bulk_upsert_offers(conn, offers)


def bulk_upsert_offers(conn: Connection, offers: list[NormalizedOffer],
                       chunk: int = 500) -> UpsertStats:
    """다중 VALUES 단일 왕복 + 청킹. 파라미터 상한(65535) 안쪽으로 chunk 를 유지한다."""
    stats = UpsertStats()
    # 한 문장 안에 같은 자연키가 두 번 있으면 PostgreSQL 이 문장 전체를 거부한다 → 마지막 것만
    unique = list({(o.network_id, o.external_product_id): o for o in offers}.values())
    placeholder = "(" + ",".join(["%s"] * len(_COLS)) + ")"
    for i in range(0, len(unique), chunk):
        batch = unique[i:i + chunk]
        sql = (f"INSERT INTO core.offers ({', '.join(_COLS)}) VALUES "
               + ",".join([placeholder] * len(batch)) + _CONFLICT_SQL)
        rows = conn.execute(sql, [v for o in batch for v in _row_tuple(o)]).fetchall()
        ins = sum(1 for r in rows if r["inserted"])
        stats.inserted += ins
        stats.updated += len(rows) - ins
        stats.unchanged += len(batch) - len(rows)
        for net in {o.network_id for o in batch}:
            mine = [o for o in batch if o.network_id == net]
            seen_at = max(o.fetched_at for o in mine)
            conn.execute(_SEEN_SQL, (seen_at, seen_at, net,
                                     [o.external_product_id for o in mine]))
    return stats


def insert_raw_payload(
    conn: Connection, network_code: str, source: str,
    request: dict, response: dict | None, http_status: int | None, cost_usd: float,
) -> int:
    """Bronze 원본 적재. 응답은 zstd 압축(bytea)으로 저장 → 저장공간 대폭 절감. id 반환."""
    import json

    from gamdap.storage.compression import compress_json

    response_zstd = orig = comp = None
    if response is not None:
        raw = json.dumps(response, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        blob = compress_json(response)
        response_zstd, orig, comp = blob, len(raw), len(blob)

    row = conn.execute(
        """
        INSERT INTO bronze.raw_payloads
            (network_code, source, request, response_zstd, orig_bytes, comp_bytes,
             http_status, cost_usd)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (network_code, source, json.dumps(request, ensure_ascii=False),
         response_zstd, orig, comp, http_status, cost_usd),
    ).fetchone()
    return int(row["id"])
