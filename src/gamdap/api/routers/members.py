"""회원 SaaS API — 인증·포인트·제휴계정·빌더·공개 사이트 렌더."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field

from gamdap.api.visitor import client_ip, is_bot
from gamdap.config import get_settings
from gamdap.db import transaction
from gamdap.members import links, network_catalog, orders, points, service
from gamdap.members.points import InsufficientPoints

router = APIRouter(prefix="/api/v1", tags=["members"])


# ── 인증 의존성 ──
def _token(authorization: str | None, x_member_token: str | None) -> str | None:
    if x_member_token:
        return x_member_token
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:]
    return None


def require_member(authorization: str | None = Header(default=None),
                   x_member_token: str | None = Header(default=None)) -> dict:
    token = _token(authorization, x_member_token)
    if not token:
        raise HTTPException(401, "로그인이 필요합니다")
    with transaction() as conn:
        m = service.authenticate(conn, token)
    if m is None:
        raise HTTPException(401, "로그인이 만료되었습니다. 다시 로그인해 주세요")
    m["token"] = token
    return m


# ── 시도 횟수 제한 — 비밀번호 대입·대량 가입 차단(서버가 여러 개여도 DB 로 함께 센다) ──
def _throttle(bucket: str, limit: int, minutes: int) -> None:
    with transaction() as conn:
        n = conn.execute("SELECT count(*) n FROM core.auth_failures WHERE bucket=%s "
                         "AND at > now()-make_interval(mins => %s)", (bucket, minutes)).fetchone()["n"]
    if n >= limit:
        raise HTTPException(429, f"시도가 너무 많습니다. {minutes}분 뒤에 다시 해 주세요")


def _count(*buckets: str) -> None:
    with transaction() as conn:
        for b in buckets:
            conn.execute("INSERT INTO core.auth_failures (bucket) VALUES (%s)", (b,))


# ── 요청 스키마 ──
class SignupIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=200)
    display_name: str | None = Field(None, max_length=60)
    ref: str | None = Field(None, max_length=20)


class SubscribeIn(BaseModel):
    plan: str


class PasswordIn(BaseModel):
    current: str = Field(max_length=200)
    new: str = Field(min_length=8, max_length=200)


class LoginIn(BaseModel):
    email: str
    password: str


class AffiliateIn(BaseModel):
    network_code: str
    tracking: dict
    secret: str | None = None


class ClaimIn(BaseModel):
    template_code: str
    title: str
    affiliate_network_code: str | None = None
    filter: dict = {}
    owner_info: dict = {}
    config: dict = {}


# ── 공개(랜딩·가입) ──
@router.get("/affiliate-networks")
def affiliate_networks() -> dict:
    """글로벌 제휴 네트워크 카탈로그 + 데이터 추출 요구사항(가입만/API/피드/수동 · 자격증명 미포함)."""
    return {"networks": network_catalog.list_networks(),
            "keyless_sources": network_catalog.KEYLESS_SOURCES,
            "common_cautions": network_catalog.COMMON_CAUTIONS,
            "summary": network_catalog.catalog_summary(),
            "extraction_summary": network_catalog.extraction_summary()}


@router.get("/plans")
def plans() -> list[dict]:
    with transaction() as conn:
        rows = conn.execute(
            "SELECT code, display_name, price_monthly_usd, tier, monthly_points, entitlements "
            "FROM core.plans WHERE tier IS NOT NULL ORDER BY price_monthly_usd"
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/auth/signup")
def signup(body: SignupIn, request: Request) -> dict:
    bucket = f"signup:{client_ip(request)}"
    _throttle(bucket, 10, 60)
    try:
        with transaction() as conn:
            out = service.signup(conn, body.email, body.password, body.display_name, body.ref)
    except service.AuthError as e:
        raise HTTPException(400, str(e)) from e
    _count(bucket)
    return out


@router.post("/auth/login")
def login(body: LoginIn, request: Request) -> dict:
    by_mail = f"login:{service.normalize_email(body.email)[:200]}"
    by_ip = f"login-ip:{client_ip(request)}"
    _throttle(by_mail, 8, 15)
    _throttle(by_ip, 30, 15)
    try:
        with transaction() as conn:
            return service.login(conn, body.email, body.password)
    except service.AuthError as e:
        _count(by_mail, by_ip)
        raise HTTPException(401, str(e)) from e


@router.post("/auth/logout")
def logout(m: dict = Depends(require_member)) -> dict:
    with transaction() as conn:
        service.logout(conn, m["token"])
    return {"ok": True}


# ── 회원 전용 ──
@router.get("/me")
def me(m: dict = Depends(require_member)) -> dict:
    with transaction() as conn:
        pending = orders.current_order(conn, m["tenant_id"])
    return {"email": m["email"], "display_name": m.get("display_name"),
            "plan": m.get("plan_code") or "free",
            "tier": m.get("tier") or m.get("plan_code") or "free",
            "period_end": m.get("current_period_end"),
            "is_operator": bool(m.get("is_operator")),
            "entitlements": m.get("entitlements") or {},
            "pending_order": pending, "payment_guide": get_settings().payment_guide,
            "points": m["points"],
            "referral_code": m.get("referral_code"),
            "referral_count": m.get("referral_count", 0),
            "referral_points": m.get("referral_points", 0)}


@router.post("/me/password")
def change_password(body: PasswordIn, m: dict = Depends(require_member)) -> dict:
    bucket = f"password:{m['user_id']}"
    _throttle(bucket, 8, 15)
    try:
        with transaction() as conn:
            service.change_password(conn, m["user_id"], m["tenant_id"], body.current, body.new,
                                    m["token"])
    except service.AuthError as e:
        _count(bucket)
        raise HTTPException(400, str(e)) from e
    return {"ok": True}


@router.post("/me/subscribe")
def subscribe(body: SubscribeIn, m: dict = Depends(require_member)) -> dict:
    """구독 신청. 결제가 확인되기 전에는 등급도 포인트도 바뀌지 않는다."""
    try:
        with transaction() as conn:
            order = orders.create_order(conn, m["tenant_id"], body.plan)
    except orders.OrderError as e:
        raise HTTPException(400, str(e)) from e
    return {"order": order, "payment_guide": get_settings().payment_guide}


@router.delete("/me/subscribe/{order_id}")
def cancel_subscribe(order_id: int, m: dict = Depends(require_member)) -> dict:
    with transaction() as conn:
        if not orders.cancel_order(conn, order_id, m["tenant_id"]):
            raise HTTPException(404, "대기 중인 신청이 없습니다")
    return {"ok": True}


@router.get("/me/performance")
def performance(days: int = Query(30, ge=1, le=90), m: dict = Depends(require_member)) -> dict:
    with transaction() as conn:
        return service.performance(conn, m["tenant_id"], days)


@router.get("/connectable-networks")
def connectable_networks() -> list[dict]:
    """제휴코드 연결 양식 — 네트워크마다 무엇을 적어야 수익이 회원에게 가는지."""
    with transaction() as conn:
        rows = {r["code"]: r for r in conn.execute(
            "SELECT n.code, n.display_name, count(o.id) FILTER (WHERE o.is_active) AS products "
            "FROM core.networks n LEFT JOIN core.offers o ON o.network_id=n.id "
            "WHERE n.is_active GROUP BY 1,2").fetchall()}
    return [{**c, "name": rows[c["network_code"]]["display_name"],
             "products": rows[c["network_code"]]["products"]}
            for c in links.connectable() if c["network_code"] in rows]


@router.get("/me/points")
def my_points(m: dict = Depends(require_member)) -> dict:
    with transaction() as conn:
        return {"balance": points.balance(conn, m["tenant_id"]),
                "ledger": points.ledger(conn, m["tenant_id"])}


@router.get("/me/affiliate-accounts")
def my_affiliates(m: dict = Depends(require_member)) -> list[dict]:
    with transaction() as conn:
        return service.list_affiliate_accounts(conn, m["tenant_id"])


@router.post("/me/affiliate-accounts")
def connect_affiliate(body: AffiliateIn, m: dict = Depends(require_member)) -> dict:
    try:
        with transaction() as conn:
            aid = service.connect_affiliate(conn, m["tenant_id"], body.network_code,
                                            body.tracking, body.secret)
        return {"account_id": aid, "network": body.network_code}
    except service.BuilderError as e:
        raise HTTPException(400, str(e)) from e


@router.delete("/me/affiliate-accounts/{account_id}")
def disconnect_affiliate(account_id: int, m: dict = Depends(require_member)) -> dict:
    with transaction() as conn:
        if not service.disconnect_affiliate(conn, m["tenant_id"], account_id):
            raise HTTPException(404, "연결된 계정이 없습니다")
    return {"ok": True}


@router.get("/builders")
def builders() -> list[dict]:
    with transaction() as conn:
        return service.list_builders(conn)


@router.post("/builders/claim")
def claim(body: ClaimIn, m: dict = Depends(require_member)) -> dict:
    try:
        with transaction() as conn:
            return service.claim_builder(conn, m["tenant_id"], body.template_code, body.title,
                                         body.affiliate_network_code, body.filter, body.owner_info,
                                         body.config)
    except InsufficientPoints as e:
        raise HTTPException(402, str(e)) from e
    except service.BuilderError as e:
        raise HTTPException(400, str(e)) from e


class SiteUpdateIn(BaseModel):
    title: str | None = None
    owner_info: dict | None = None
    filter: dict | None = None
    config: dict | None = None
    status: str | None = None


@router.get("/me/sites")
def my_sites(m: dict = Depends(require_member)) -> list[dict]:
    with transaction() as conn:
        return service.list_sites(conn, m["tenant_id"])


@router.get("/me/sites/{site_id}")
def get_site(site_id: int, m: dict = Depends(require_member)) -> dict:
    with transaction() as conn:
        s = service.get_site(conn, m["tenant_id"], site_id)
    if s is None:
        raise HTTPException(404, "사이트를 찾을 수 없습니다")
    return s


def _base_url(request: Request) -> str:
    return (get_settings().public_base_url or str(request.base_url)).rstrip("/")


@router.get("/me/sites/{site_id}/export")
def export_site(site_id: int, request: Request, site_url: str | None = None,
                m: dict = Depends(require_member)) -> dict:
    """구매한 사이트의 SEO·AI검색 최적화 HTML 코드 공개(소유자 전용, 미리보기)."""
    base = _base_url(request)
    try:
        with transaction() as conn:
            return service.export_site(conn, m["tenant_id"], site_id, base_url=base,
                                       site_url=site_url or None)
    except service.BuilderError as e:
        raise HTTPException(404, str(e)) from e


@router.get("/me/sites/{site_id}/export.zip")
def export_zip(site_id: int, request: Request, site_url: str | None = None,
               m: dict = Depends(require_member)) -> Response:
    """다중 페이지(상품 상세 포함) 배포 번들 zip 다운로드(소유자 전용)."""
    base = _base_url(request)
    try:
        with transaction() as conn:
            _fn, blob, count = service.export_zip(conn, m["tenant_id"], site_id,
                                                  base_url=base, site_url=site_url or None)
    except service.BuilderError as e:
        raise HTTPException(404, str(e)) from e
    return Response(
        content=blob, media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="tburn-site-{site_id}.zip"',
                 "X-File-Count": str(count)},
    )


@router.patch("/me/sites/{site_id}")
def update_site(site_id: int, body: SiteUpdateIn, m: dict = Depends(require_member)) -> dict:
    try:
        with transaction() as conn:
            s = service.update_site(conn, m["tenant_id"], site_id, title=body.title,
                                    owner_info=body.owner_info, filter=body.filter,
                                    config=body.config, status=body.status)
        return s or {}
    except service.BuilderError as e:
        raise HTTPException(404, str(e)) from e


# ── 공개 사이트 렌더 ──
@router.get("/site/{slug}")
def public_site(slug: str, request: Request, sort: str = "score") -> dict:
    # 정렬을 바꾸거나 로봇이 읽은 것은 방문으로 세지 않는다
    track = sort == "score" and not is_bot(request.headers.get("user-agent"))
    with transaction() as conn:
        data = service.render_site(conn, slug, sort=sort, track=track)
    if data is None:
        raise HTTPException(404, "사이트를 찾을 수 없습니다")
    return data


@router.get("/site/{slug}/product/{offer_id}")
def public_product(slug: str, offer_id: int) -> dict:
    with transaction() as conn:
        data = service.render_product(conn, slug, offer_id)
    if data is None:
        raise HTTPException(404, "상품을 찾을 수 없습니다")
    return data
