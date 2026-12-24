"""가게 진열용 상품 조회 — 회원 가게와 공개 체험이 같은 길을 쓴다."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from gamdap.members.labels import category_label

if TYPE_CHECKING:
    from psycopg import Connection

SORTS = {
    "score": "ps.profitability_score DESC NULLS LAST",
    "best": "CASE WHEN jsonb_typeof(o.native_metric_json->'rating')='number' "
            "THEN (o.native_metric_json->>'rating')::numeric END DESC NULLS LAST, "
            "ps.profitability_score DESC NULLS LAST",
    "new": "o.created_at DESC",
    "deal": "NULLIF(COALESCE(o.price_krw, o.price_amount),0) ASC NULLS LAST",
}

_FROM = """
    FROM core.offers o JOIN core.networks n ON n.id=o.network_id
    LEFT JOIN core.products p ON p.id=o.product_id
    LEFT JOIN core.categories c ON c.id=p.category_id
    LEFT JOIN analytics.profitability_scores ps ON ps.offer_id=o.id
    LEFT JOIN analytics.product_classifications pc ON pc.offer_id=o.id
"""


def _num(v: Any) -> float | None:
    return float(v) if v is not None else None


def product_dict(r: dict) -> dict[str, Any]:
    """화면이 쓰는 상품 모양. 여기 없는 값(후기 수·재고·할인율 등)은 우리도 모르는 값이다."""
    m = r["metric"] or {}
    rating = m.get("rating")
    return {
        "id": r["id"], "title": r["title"], "thumbnail_url": r["thumbnail_url"],
        "network": r["net_name"], "network_code": r["net_code"], "is_example": r["is_example"],
        "price_krw": _num(r["price_krw"]), "price_amount": _num(r["price_amount"]),
        "currency": r["price_currency"], "segment": r["segment"], "category": category_label(r["category"]),
        "offer_type": r["offer_type"], "brand": m.get("brand") or m.get("seller") or None,
        "rating": round(float(rating), 1) if isinstance(rating, int | float) and rating > 0 else None,
        "rating_count": m.get("rating_count"),
        "departure_at": (m.get("departure_at") or "")[:10] or None,
        "return_at": (m.get("return_at") or "")[:10] or None,
        "seen_at": r["last_seen_at"],
    }


def query_products(conn: Connection, *, filter: dict | None = None, sort: str = "score",
                   limit: int = 40, example: bool | None = None,
                   offer_id: int | None = None) -> list[dict]:
    """활성 상품만. example=None 이면 예시·실제를 가리지 않는다."""
    f = filter or {}
    clauses, params = ["o.is_active"], {"_lim": limit}
    # 예시 상품은 회원이 일부러 고른 경우에만 진짜 가게에 나온다
    if example is not None:
        clauses.append("n.is_example" if example else "NOT n.is_example")
    elif f.get("network") != "opendata" and not f.get("offer_ids") and offer_id is None:
        clauses.append("NOT n.is_example")
    for key, col in (("network", "n.code"), ("category", "c.slug"), ("segment", "pc.segment"),
                     ("offer_type", "o.offer_type"), ("raw_category", "o.raw_category"), ("currency", "o.price_currency")):
        if f.get(key):
            clauses.append(f"{col}=%({key})s")
            params[key] = f[key]
    if f.get("paid"):          # 무료 상품은 팔려도 수수료가 없다
        clauses.append("o.price_amount > 0")
    if f.get("q"):
        clauses.append("o.title ILIKE %(q)s")
        params["q"] = "%" + str(f["q"]).replace("%", "").replace("_", "")[:60] + "%"
    ids = [int(i) for i in f.get("offer_ids") or [] if str(i).isdigit()][:200]
    if ids:
        clauses.append("o.id = ANY(%(ids)s)")
        params["ids"] = ids
    if offer_id is not None:
        clauses.append("o.id=%(oid)s")
        params["oid"] = offer_id
    return [dict(r) for r in conn.execute(
        "SELECT o.id, o.title, o.thumbnail_url, o.landing_url, o.price_krw, o.price_amount, "
        "o.price_currency, o.offer_type, o.network_id, o.last_seen_at, o.stock_status, "
        "o.native_metric_json AS metric, o.raw_category AS category, n.code AS net_code, "
        "n.display_name AS net_name, n.is_example, pc.segment"
        + _FROM + "WHERE " + " AND ".join(clauses)
        + f" ORDER BY {SORTS.get(sort, SORTS['score'])}, o.id DESC LIMIT %(_lim)s",
        params).fetchall()]


def related(conn: Connection, row: dict, limit: int = 4, *, within: dict | None = None) -> list[dict]:
    """같은 분류의 다른 상품(없으면 같은 공급원). within 은 가게의 진열 조건이다 —
    그 가게에 없는 상품을 권하면 눌렀을 때 열리지 않는다."""
    base = {k: v for k, v in (within or {}).items() if v}
    example = None if base.get("offer_ids") else row["is_example"]
    out = query_products(conn, filter={**base, "network": row["net_code"],
                                       "raw_category": row["category"]},
                         example=example, limit=limit + 1)
    if len(out) <= limit:
        out += query_products(conn, filter={"network": row["net_code"], **base},
                              example=example, limit=limit * 2 + 1)
    seen, picked = {row["id"]}, []
    for r in out:
        if r["id"] not in seen:
            seen.add(r["id"])
            picked.append(product_dict(r))
    return picked[:limit]
