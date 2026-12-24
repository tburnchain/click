"""가게 체험 — 가입도 로그인도 없이 13종 가게를 실제 상품으로 열어 본다.

회원 가게와 같은 화면·같은 상품 조회를 쓰므로 '체험에서 본 것'과 '세우면 나오는 것'이
다르지 않다. 조회수·클릭은 세지 않고, 아무것도 저장하지 않는다.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from gamdap.members.catalog import product_dict, query_products, related
from gamdap.members.labels import EXAMPLE_GOODS
from gamdap.members.links import build_outbound

if TYPE_CHECKING:
    from psycopg import Connection

SLUG_PREFIX = "preview-"
# 진열할 상품 묶음. goods 는 판매처가 없는 예시 상품(생활용품)이다.
SETS: dict[str, dict[str, Any]] = {
    "goods": {"label": "생활용품(예시)", "example": True, "filter": {}},
    "media": {"label": "음악·영화·책", "example": False,
              "filter": {"offer_type": "digital_product", "currency": "USD", "paid": True}},
    "apps": {"label": "앱", "example": False, "filter": {"offer_type": "app_install", "currency": "KRW"}},
    "travel": {"label": "항공권", "example": False, "filter": {"network": "travelpayouts"}},
}
_DEFAULT_SET = {"article": "media", "search": "media", "general": "apps", "directory": "goods"}


def available_sets(conn: Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT n.is_example, n.code, o.offer_type, o.price_currency, o.price_amount > 0 AS paid, count(*) AS c FROM core.offers o "
        "JOIN core.networks n ON n.id=o.network_id WHERE o.is_active GROUP BY 1,2,3,4,5").fetchall()
    out = []
    for key, s in SETS.items():
        f = s["filter"]
        cnt = sum(r["c"] for r in rows if r["is_example"] == s["example"]
                  and (not f.get("offer_type") or r["offer_type"] == f["offer_type"])
                  and (not f.get("network") or r["code"] == f["network"])
                  and (not f.get("currency") or r["price_currency"] == f["currency"])
                  and (not f.get("paid") or r["paid"]))
        if cnt and s["example"]:
            cnt = len(_goods(conn))
        if cnt:
            out.append({"key": key, "label": s["label"], "count": cnt,
                        "is_example": s["example"], "filter": None if s["example"] else f})
    return out


def _goods(conn: Connection, sort: str = "score") -> list[dict]:
    """예시 생활용품. 한국어 이름을 입히고, 기본 정렬은 고른 순서를 따른다."""
    rows = [{**r, "title": EXAMPLE_GOODS[r["title"]], "_at": list(EXAMPLE_GOODS).index(r["title"])}
            for r in query_products(conn, example=True, sort=sort, limit=500)
            if r["title"] in EXAMPLE_GOODS]
    return sorted(rows, key=lambda r: r["_at"]) if sort == "score" else rows


def _template(conn: Connection, kind: str) -> dict | None:
    row = conn.execute(
        "SELECT kind, code, name, point_cost, config FROM core.builder_templates "
        "WHERE kind=%s AND is_active ORDER BY id LIMIT 1", (kind,)).fetchone()
    return dict(row) if row else None


def render_preview(conn: Connection, kind: str, *, sort: str = "score",
                   product_set: str | None = None, limit: int = 40) -> dict[str, Any] | None:
    tpl = _template(conn, kind)
    if tpl is None:
        return None
    sets = available_sets(conn)
    keys = [s["key"] for s in sets]
    want = product_set if product_set in keys else _DEFAULT_SET.get(kind, "goods")
    chosen = want if want in keys else (keys[0] if keys else None)
    rows: list[dict] = []
    if chosen:
        s = SETS[chosen]
        rows = (_goods(conn, sort)[:limit] if s["example"] else
                query_products(conn, filter=s["filter"], example=False, sort=sort, limit=limit))
    return {
        "slug": SLUG_PREFIX + kind, "title": tpl["name"], "kind": kind, "builder_name": tpl["name"],
        "template_code": tpl["code"], "point_cost": tpl["point_cost"], "status": "active",
        "config": tpl["config"], "site_config": {}, "owner_info": {}, "owner_ref": None,
        "affiliate_applied": False, "product_count": len(rows), "preview": True,
        "product_set": chosen, "product_sets": sets,
        "products": [{**product_dict(r), "url": None} for r in rows],
    }


def preview_product(conn: Connection, kind: str, offer_id: int,
                    code: str | None = None) -> dict[str, Any] | None:
    """체험 상품 상세. code 를 주면 그 제휴코드가 붙은 실제 주소를 보여준다(저장하지 않음)."""
    tpl = _template(conn, kind)
    rows = query_products(conn, offer_id=offer_id, limit=1) if tpl else []
    if not rows:
        return None
    r = rows[0]
    if r["is_example"]:
        goods = _goods(conn)
        r = next((g for g in goods if g["id"] == r["id"]), r)
        others = sorted((g for g in goods if g["id"] != r["id"]),
                        key=lambda g: g["category"] != r["category"])
        near = [product_dict(g) for g in others[:4]]
    else:
        near = related(conn, r, within={"currency": r["price_currency"]})
    link = None
    if r["landing_url"]:
        from gamdap.members.links import SPECS
        spec = SPECS.get(r["net_code"])
        tracking = {spec.identity: code.strip()} if code and spec and spec.identity else None
        link = build_outbound(r["landing_url"], r["net_code"], tracking=tracking)
    return {
        **product_dict(r), "store": tpl["name"], "owner_info": {}, "owner_ref": None,
        "stock_status": r["stock_status"], "buy_url": link.url if link else None,
        "affiliate_applied": bool(link and link.mode == "direct"), "preview": True,
        "kind": kind, "site_config": {}, "related": near,
    }
