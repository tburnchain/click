"""공개 가게 — 체험(미리보기)과 판매처 이동."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import RedirectResponse

from gamdap.api import visitor as vs
from gamdap.db import transaction
from gamdap.members import preview, service

router = APIRouter(tags=["store"])


@router.get("/api/v1/preview/{kind}")
def preview_site(kind: str, sort: str = "score",
                 products: str | None = Query(None, max_length=20)) -> dict:
    """가입 없이 열어 보는 가게. 조회수도 클릭도 남기지 않는다."""
    with transaction() as conn:
        data = preview.render_preview(conn, kind, sort=sort, product_set=products)
    if data is None:
        raise HTTPException(404, "없는 페이지 종류입니다")
    return data


@router.get("/api/v1/preview/{kind}/product/{offer_id}")
def preview_product(kind: str, offer_id: int,
                    code: str | None = Query(None, max_length=64)) -> dict:
    with transaction() as conn:
        data = preview.preview_product(conn, kind, offer_id, code)
    if data is None:
        raise HTTPException(404, "상품을 찾을 수 없습니다")
    return data


@router.get("/go/{slug}/{offer_id}", include_in_schema=False)
def go(slug: str, offer_id: int, request: Request,
       c: str = Query("site", max_length=20, pattern="^[a-z_]+$")) -> RedirectResponse:
    """판매처로 이동 — 클릭을 기록하고 제휴코드가 실린 주소로 보낸다."""
    vid, _new = vs.visitor_id(request)
    ua = request.headers.get("user-agent")
    with transaction() as conn:
        url = service.go(conn, slug, offer_id, visitor_id=vid, ip=vs.client_ip(request),
                         user_agent=ua, channel=c, is_bot=vs.is_bot(ua))
    headers = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}
    if url is None or not url.startswith(("https://", "http://")):
        return RedirectResponse(f"/site/{service.quote(slug)}", status_code=302, headers=headers)
    resp = RedirectResponse(url, status_code=302, headers=headers)
    vs.remember_visitor(resp, vid, secure=request.headers.get("x-forwarded-proto") == "https"
                        or request.url.scheme == "https")
    return resp
