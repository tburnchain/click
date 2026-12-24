"""회원 서비스 — 가입/로그인·제휴계정 연결·빌더 클레임·사이트 렌더링."""

from __future__ import annotations

import json
import re
import secrets
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from gamdap.members import links, points
from gamdap.members.catalog import product_dict, query_products, related
from gamdap.members.security import (
    encrypt,
    hash_password,
    new_token,
    token_hash,
    verify_password,
)

if TYPE_CHECKING:
    from psycopg import Connection


class AuthError(Exception):
    pass


class BuilderError(Exception):
    pass


def _slugify(text: str) -> str:
    s = re.sub(r"[^0-9a-z가-힣]+", "-", (text or "").lower()).strip("-")
    return (s or "site")[:40] + "-" + secrets.token_hex(3)


SESSION_DAYS = 30
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def _gen_referral_code() -> str:
    return secrets.token_hex(4).upper()


# ── 인증 ──
def _open_session(conn: Connection, tenant_id: int) -> str:
    token = new_token()
    conn.execute(
        "INSERT INTO core.api_keys (tenant_id, key_hash, label, expires_at) "
        "VALUES (%s,%s,'session', now() + make_interval(days => %s))",
        (tenant_id, token_hash(token), SESSION_DAYS))
    return token


def signup(conn: Connection, email: str, password: str, display_name: str | None = None,
           ref: str | None = None) -> dict:
    """무료 가입. 유료 등급은 가입 뒤 신청하고 결제가 확인되면 열린다(members/orders.py)."""
    email = normalize_email(email)
    if not _EMAIL_RE.match(email) or len(email) > 254:
        raise AuthError("이메일 주소를 확인해 주세요")
    if conn.execute("SELECT 1 FROM core.users WHERE lower(email)=%s", (email,)).fetchone():
        raise AuthError("이미 가입된 이메일입니다")

    referrer = None
    if ref:
        referrer = conn.execute(
            "SELECT id FROM core.tenants WHERE referral_code=%s AND status='active'",
            (ref.strip().upper(),)).fetchone()

    name = (display_name or "").strip()[:60] or email.split("@")[0]
    tid = conn.execute(
        "INSERT INTO core.tenants (name, owner_email, referral_code, referred_by) "
        "VALUES (%s,%s,%s,%s) RETURNING id",
        (name, email, _gen_referral_code(), referrer["id"] if referrer else None),
    ).fetchone()["id"]
    uid = conn.execute(
        "INSERT INTO core.users (tenant_id, email, role, password_hash, display_name) "
        "VALUES (%s,%s,'owner',%s,%s) RETURNING id",
        (tid, email, hash_password(password), name)).fetchone()["id"]
    conn.execute("INSERT INTO core.subscriptions (tenant_id, plan_code, status, billing_provider) "
                 "VALUES (%s,'free','active','none')", (tid,))
    return {"token": _open_session(conn, tid), "tenant_id": tid, "user_id": uid, "plan": "free",
            "referred": bool(referrer)}


_DUMMY_HASH = hash_password(secrets.token_hex(8))


def login(conn: Connection, email: str, password: str) -> dict:
    u = conn.execute(
        "SELECT u.id, u.tenant_id, u.password_hash FROM core.users u "
        "JOIN core.tenants t ON t.id=u.tenant_id AND t.status='active' WHERE lower(u.email)=%s",
        (normalize_email(email),)).fetchone()
    # 없는 계정도 같은 시간만큼 계산한다 → 응답 시간으로 가입 여부를 알아낼 수 없다
    ok = verify_password(password, (u and u["password_hash"]) or _DUMMY_HASH)
    if u is None or not ok:
        raise AuthError("이메일 또는 비밀번호가 올바르지 않습니다")
    return {"token": _open_session(conn, u["tenant_id"]), "tenant_id": u["tenant_id"],
            "user_id": u["id"]}


def logout(conn: Connection, token: str) -> None:
    conn.execute("UPDATE core.api_keys SET is_active=FALSE WHERE key_hash=%s AND label='session'",
                 (token_hash(token),))


def change_password(conn: Connection, user_id: int, tenant_id: int, current: str, new: str,
                    keep_token: str) -> None:
    """비밀번호를 바꾸고, 지금 쓰는 기기를 뺀 모든 로그인을 끊는다."""
    u = conn.execute("SELECT password_hash FROM core.users WHERE id=%s", (user_id,)).fetchone()
    if u is None or not verify_password(current, u["password_hash"] or ""):
        raise AuthError("지금 비밀번호가 올바르지 않습니다")
    conn.execute("UPDATE core.users SET password_hash=%s WHERE id=%s", (hash_password(new), user_id))
    conn.execute("UPDATE core.api_keys SET is_active=FALSE WHERE tenant_id=%s AND label='session' "
                 "AND key_hash<>%s", (tenant_id, token_hash(keep_token)))


def authenticate(conn: Connection, token: str) -> dict | None:
    row = conn.execute(
        """
        SELECT k.id AS key_id, t.id AS tenant_id, u.id AS user_id, u.email, u.display_name,
               t.referral_code, t.is_operator, s.plan_code, s.current_period_end,
               p.tier, p.monthly_points, p.entitlements
        FROM core.api_keys k
        JOIN core.tenants t ON t.id=k.tenant_id AND t.status='active'
        JOIN core.users u ON u.tenant_id=t.id
        LEFT JOIN core.subscriptions s ON s.tenant_id=t.id AND s.status IN ('active','trialing')
             AND (s.current_period_end IS NULL OR s.current_period_end > now())
        LEFT JOIN core.plans p ON p.code=s.plan_code
        WHERE k.key_hash=%s AND k.is_active AND k.label='session'
          AND (k.expires_at IS NULL OR k.expires_at > now())
        ORDER BY u.id LIMIT 1
        """,
        (token_hash(token),),
    ).fetchone()
    if row is None:
        return None
    # 쓰는 동안은 로그인이 끊기지 않게 하루 한 번만 연장한다
    conn.execute(
        "UPDATE core.api_keys SET last_used_at=now(), expires_at=now()+make_interval(days => %s) "
        "WHERE id=%s AND (last_used_at IS NULL OR last_used_at < now()-interval '1 day')",
        (SESSION_DAYS, row["key_id"]))
    d = dict(row)
    d["points"] = points.balance(conn, d["tenant_id"])
    stat = conn.execute(
        "SELECT count(*) AS n, COALESCE(sum(reward_points),0) AS pts "
        "FROM core.referrals WHERE referrer_tenant_id=%s", (d["tenant_id"],),
    ).fetchone()
    d["referral_count"] = int(stat["n"])
    d["referral_points"] = int(stat["pts"])
    return d


# ── 제휴 계정 연결 ──
def _entitlements(conn: Connection, tenant_id: int) -> dict:
    row = conn.execute(
        "SELECT p.entitlements FROM core.subscriptions s JOIN core.plans p ON p.code=s.plan_code "
        "WHERE s.tenant_id=%s AND s.status IN ('active','trialing') "
        "AND (s.current_period_end IS NULL OR s.current_period_end > now()) "
        "ORDER BY s.id DESC LIMIT 1", (tenant_id,)).fetchone()
    return dict(row["entitlements"]) if row else {}


def _over_limit(limit: Any, used: int) -> bool:
    return limit not in (-1, "*") and used >= int(limit)


def connect_affiliate(conn: Connection, tenant_id: int, network_code: str,
                      tracking: dict, secret: str | None = None) -> int:
    net = conn.execute("SELECT id FROM core.networks WHERE code=%s AND is_active",
                       (network_code,)).fetchone()
    if net is None:
        raise BuilderError(f"네트워크 없음: {network_code}")
    try:
        clean = links.validate_tracking(network_code, tracking)
    except ValueError as exc:
        raise BuilderError(str(exc)) from exc
    points.lock_tenant(conn, tenant_id)
    used = conn.execute(
        "SELECT count(*) FILTER (WHERE network_id<>%s) AS others, "
        "       count(*) FILTER (WHERE network_id=%s) AS same "
        "FROM core.member_affiliate_accounts WHERE tenant_id=%s",
        (net["id"], net["id"], tenant_id)).fetchone()
    limit = _entitlements(conn, tenant_id).get("networks", 1)
    if not used["same"] and _over_limit(limit, int(used["others"])):
        raise BuilderError(f"지금 등급에서는 제휴처를 {limit}곳까지 연결할 수 있습니다")
    row = conn.execute(
        "INSERT INTO core.member_affiliate_accounts (tenant_id, network_id, tracking, secret_enc) "
        "VALUES (%s,%s,%s,%s) "
        "ON CONFLICT (tenant_id, network_id) DO UPDATE SET tracking=EXCLUDED.tracking, "
        "secret_enc=COALESCE(EXCLUDED.secret_enc, core.member_affiliate_accounts.secret_enc), "
        "status='active' RETURNING id",
        (tenant_id, net["id"], json.dumps(clean, ensure_ascii=False),
         encrypt(secret) if secret else None),
    ).fetchone()
    return int(row["id"])


def disconnect_affiliate(conn: Connection, tenant_id: int, account_id: int) -> bool:
    conn.execute("UPDATE core.member_sites SET affiliate_account_id=NULL "
                 "WHERE tenant_id=%s AND affiliate_account_id=%s", (tenant_id, account_id))
    return conn.execute("DELETE FROM core.member_affiliate_accounts WHERE id=%s AND tenant_id=%s",
                        (account_id, tenant_id)).rowcount > 0


def _tracking_by_network(conn: Connection, tenant_id: int) -> dict[str, dict]:
    """네트워크별 회원 코드. 상품이 속한 네트워크의 코드만 그 상품에 쓴다."""
    return {r["code"]: r["tracking"] for r in conn.execute(
        "SELECT n.code, a.tracking FROM core.member_affiliate_accounts a "
        "JOIN core.networks n ON n.id=a.network_id WHERE a.tenant_id=%s AND a.status='active'",
        (tenant_id,)).fetchall()}


def list_affiliate_accounts(conn: Connection, tenant_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT a.id, n.code AS network_code, n.display_name AS network_name, a.tracking, "
        "(a.secret_enc IS NOT NULL) AS has_secret, a.status "
        "FROM core.member_affiliate_accounts a JOIN core.networks n ON n.id=a.network_id "
        "WHERE a.tenant_id=%s ORDER BY a.id",
        (tenant_id,),
    ).fetchall()
    return [dict(r) for r in rows]


# ── 빌더 ──
def list_builders(conn: Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT id, code, name, kind, point_cost, complexity, description, config "
        "FROM core.builder_templates WHERE is_active ORDER BY point_cost",
    ).fetchall()
    return [dict(r) for r in rows]


def claim_builder(conn: Connection, tenant_id: int, template_code: str, title: str,
                  affiliate_network_code: str | None = None, filter: dict | None = None,
                  owner_info: dict | None = None, config: dict | None = None) -> dict:
    from gamdap.members import seo_unique

    tpl = conn.execute(
        "SELECT id, point_cost, name, kind FROM core.builder_templates WHERE code=%s AND is_active",
        (template_code,),
    ).fetchone()
    if tpl is None:
        raise BuilderError("빌더 템플릿 없음")

    # 회원 단위 잠금 안에서 한도·잔액을 함께 확인한다(동시 클릭으로 한도를 넘지 못하게)
    points.lock_tenant(conn, tenant_id)
    max_sites = _entitlements(conn, tenant_id).get("max_sites", 1)
    cur = conn.execute("SELECT count(*) AS c FROM core.member_sites WHERE tenant_id=%s",
                       (tenant_id,)).fetchone()["c"]
    if _over_limit(max_sites, int(cur)):
        raise BuilderError(f"지금 등급에서는 페이지를 {max_sites}개까지 만들 수 있습니다")

    # 제휴 계정 바인딩(선택)
    aff_id = None
    if affiliate_network_code:
        a = conn.execute(
            "SELECT a.id FROM core.member_affiliate_accounts a JOIN core.networks n ON n.id=a.network_id "
            "WHERE a.tenant_id=%s AND n.code=%s", (tenant_id, affiliate_network_code)
        ).fetchone()
        aff_id = a["id"] if a else None

    title = (title or "").strip()[:80]
    if not title:
        raise BuilderError("페이지 이름을 적어 주세요")
    # 포인트 차감(부족 시 InsufficientPoints)
    new_balance = points.spend(conn, tenant_id, int(tpl["point_cost"]),
                               reason="builder_claim", ref=template_code)
    slug = _slugify(title)
    # 생성 시점에 사이트별 독창적 SEO 자동 생성(중복 콘텐츠 회피). slug의 랜덤해시가 시드.
    seo_cfg = seo_unique.generate_profile(slug, title, tpl["kind"])
    site = conn.execute(
        "INSERT INTO core.member_sites (tenant_id, template_id, affiliate_account_id, slug, title, "
        "owner_info, filter, config, points_spent) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
        "RETURNING id, slug",
        (tenant_id, tpl["id"], aff_id, slug, title,
         json.dumps(owner_info or {}, ensure_ascii=False),
         json.dumps(filter or {}, ensure_ascii=False),
         json.dumps({**seo_cfg, **(config or {})}, ensure_ascii=False), int(tpl["point_cost"])),
    ).fetchone()
    # 가게를 가진 회원은 곧 위탁 파트너다 — 플랫폼 코드로 나간 판매의 정산 대상이 된다
    from gamdap.growth.service import ensure_partner
    ensure_partner(conn, tenant_id)
    return {"site_id": site["id"], "slug": site["slug"], "points_spent": int(tpl["point_cost"]),
            "balance": new_balance}


def list_sites(conn: Connection, tenant_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT s.id, s.slug, s.title, s.status, s.views, s.clicks, s.points_spent, s.created_at, "
        "t.name AS builder_name, t.kind FROM core.member_sites s "
        "JOIN core.builder_templates t ON t.id=s.template_id "
        "WHERE s.tenant_id=%s ORDER BY s.id DESC", (tenant_id,)
    ).fetchall()
    return [dict(r) for r in rows]


def get_site(conn: Connection, tenant_id: int, site_id: int) -> dict | None:
    """편집용 단일 사이트(소유자 전용)."""
    row = conn.execute(
        "SELECT s.id, s.slug, s.title, s.owner_info, s.filter, s.config, s.status, "
        "t.kind, t.name AS builder_name FROM core.member_sites s "
        "JOIN core.builder_templates t ON t.id=s.template_id "
        "WHERE s.id=%s AND s.tenant_id=%s", (site_id, tenant_id)
    ).fetchone()
    return dict(row) if row else None


def update_site(conn: Connection, tenant_id: int, site_id: int, *,
                title: str | None = None, owner_info: dict | None = None,
                filter: dict | None = None, config: dict | None = None,
                status: str | None = None) -> dict | None:
    """사이트 커스터마이즈 저장(소유자 전용). 부분 업데이트."""
    own = conn.execute("SELECT 1 FROM core.member_sites WHERE id=%s AND tenant_id=%s",
                       (site_id, tenant_id)).fetchone()
    if own is None:
        raise BuilderError("사이트를 찾을 수 없습니다")
    sets: list[str] = []
    params: dict = {"id": site_id}
    if title is not None and title.strip():
        sets.append("title=%(title)s")
        params["title"] = title.strip()
    if owner_info is not None:
        sets.append("owner_info=%(owner_info)s")
        params["owner_info"] = json.dumps(owner_info, ensure_ascii=False)
    if filter is not None:
        sets.append("filter=%(filter)s")
        params["filter"] = json.dumps(filter, ensure_ascii=False)
    if config is not None:
        # 화면이 모르는 설정(자동 생성한 검색 문구 등)을 지우지 않도록 합친다
        sets.append("config=COALESCE(config,'{}'::jsonb) || %(config)s::jsonb")
        params["config"] = json.dumps(config, ensure_ascii=False)
    if status in ("active", "paused"):
        sets.append("status=%(status)s")
        params["status"] = status
    if sets:
        conn.execute(f"UPDATE core.member_sites SET {', '.join(sets)} WHERE id=%(id)s", params)
    return get_site(conn, tenant_id, site_id)


# ── 사이트 렌더링(공개) ──
_SITE_SQL = """
    SELECT s.id, s.tenant_id, s.slug, s.title, s.owner_info, s.filter, s.config AS member_config,
           s.status, t.kind, t.name AS builder_name, t.config, tn.referral_code AS owner_ref
    FROM core.member_sites s
    JOIN core.builder_templates t ON t.id=s.template_id
    JOIN core.tenants tn ON tn.id=s.tenant_id AND tn.status='active'
    WHERE s.slug=%s
"""


def go_path(slug: str, offer_id: int) -> str:
    return f"/go/{quote(slug)}/{offer_id}"


def _public_link(slug: str, row: dict) -> str | None:
    """공개 화면에는 실제 제휴 주소 대신 우리 이동 주소를 준다(클릭 기록 + 코드 최신 유지)."""
    return go_path(slug, row["id"]) if row["landing_url"] else None


def render_site(conn: Connection, slug: str, limit: int = 40,
                sort: str = "score", *, track: bool = True,
                require_active: bool = True) -> dict[str, Any] | None:
    site = conn.execute(_SITE_SQL, (slug,)).fetchone()
    if site is None or (require_active and site["status"] != "active"):
        return None
    rows = query_products(conn, filter=site["filter"], sort=sort, limit=limit)
    codes = _tracking_by_network(conn, site["tenant_id"])
    if track:
        conn.execute("UPDATE core.member_sites SET views=views+1 WHERE id=%s", (site["id"],))
    return {
        "slug": site["slug"], "title": site["title"], "kind": site["kind"],
        "builder_name": site["builder_name"], "status": site["status"],
        "config": site["config"], "site_config": site["member_config"] or {},
        "owner_info": site["owner_info"] or {}, "owner_ref": site["owner_ref"],
        "affiliate_applied": any(links.member_code(r["net_code"], codes.get(r["net_code"]))
                                 for r in rows),
        "product_count": len(rows),
        "products": [{**product_dict(r), "url": _public_link(slug, r)} for r in rows],
    }


def _owned_site_data(conn: Connection, tenant_id: int, site_id: int, base_url: str):
    """소유자 검증 후 사이트 렌더 데이터 반환. (slug, data)."""
    row = conn.execute(
        "SELECT slug FROM core.member_sites WHERE id=%s AND tenant_id=%s", (site_id, tenant_id),
    ).fetchone()
    if row is None:
        raise BuilderError("사이트를 찾을 수 없습니다")  # 소유자가 아니거나 미구매
    data = render_site(conn, row["slug"], limit=200, track=False, require_active=False)
    if data is None:
        raise BuilderError("사이트 데이터를 불러올 수 없습니다")
    # 내보낸 사이트는 다른 도메인에서 열린다 → 이동 주소를 절대주소로(클릭 기록이 이어진다)
    for prod in data["products"]:
        if prod["url"]:
            prod["url"] = base_url.rstrip("/") + prod["url"] + "?c=export"
    return row["slug"], data


def export_site(conn: Connection, tenant_id: int, site_id: int, *,
                base_url: str = "https://example.com",
                site_url: str | None = None) -> dict[str, Any]:
    """구매(소유)한 사이트를 SEO·AI검색 최적화 정적 HTML로 내보낸다(소유자 전용, 미리보기용)."""
    from gamdap.members import seo_export

    slug, data = _owned_site_data(conn, tenant_id, site_id, base_url)
    su = (site_url or base_url).rstrip("/")
    return {
        "slug": slug, "filename": f"{slug}.html", "title": data["title"],
        "product_count": data["product_count"], "total_pages": 1 + data["product_count"],
        "site_url": su,
        "html": seo_export.build_site_html(data, base_url=base_url, slug=slug),
        "robots_txt": seo_export.build_robots(su, slug),
        "sitemap_xml": seo_export.bundle_sitemap(su, [p["id"] for p in data["products"]]),
        "llms_txt": seo_export.build_llms_txt(data, su, slug),
        "seo": seo_export.seo_report(data),
    }


def export_zip(conn: Connection, tenant_id: int, site_id: int, *,
               base_url: str = "https://example.com",
               site_url: str | None = None) -> tuple[str, bytes, int]:
    """다중 페이지 배포 번들(zip) 생성(소유자 전용). (filename, bytes, file_count)."""
    from gamdap.members import seo_export

    slug, data = _owned_site_data(conn, tenant_id, site_id, base_url)
    files = seo_export.build_bundle(data, base_url=base_url, slug=slug, site_url=site_url)
    return f"{slug}.zip", seo_export.build_zip(files), len(files)


def _site_offer(conn: Connection, slug: str, offer_id: int) -> tuple[dict, dict] | None:
    """(가게, 상품). 그 가게에 진열될 수 있는 활성 상품만 — 아무 번호나 열리지 않는다."""
    site = conn.execute(_SITE_SQL, (slug,)).fetchone()
    if site is None or site["status"] != "active":
        return None
    rows = query_products(conn, filter=site["filter"], offer_id=offer_id, limit=1)
    return (dict(site), rows[0]) if rows else None


def render_product(conn: Connection, slug: str, offer_id: int) -> dict[str, Any] | None:
    """상품 상세. 보기만으로는 클릭을 세지 않는다(클릭은 판매처로 나갈 때 한 번)."""
    found = _site_offer(conn, slug, offer_id)
    if found is None:
        return None
    site, r = found
    code = links.member_code(r["net_code"], _tracking_by_network(conn, site["tenant_id"])
                             .get(r["net_code"]))
    return {
        **product_dict(r), "store": site["title"], "owner_info": site["owner_info"] or {},
        "owner_ref": site["owner_ref"], "stock_status": r["stock_status"],
        "buy_url": _public_link(slug, r), "affiliate_applied": bool(code),
        "site_config": {k: v for k, v in (site["member_config"] or {}).items() if k == "primary_color"},
        "kind": site["kind"], "related": related(conn, r, within=site["filter"]),
    }


def go(conn: Connection, slug: str, offer_id: int, *, visitor_id: str, ip: str | None = None,
       user_agent: str | None = None, channel: str = "site", is_bot: bool = False) -> str | None:
    """판매처로 내보내기 — 클릭을 기록하고 최종 제휴 주소를 만든다."""
    from gamdap.growth.postback import new_click_token
    from gamdap.growth.service import ensure_partner, record_touchpoint

    found = _site_offer(conn, slug, offer_id)
    if found is None or not found[1]["landing_url"]:
        return None
    site, r = found
    if is_bot:   # 검색 로봇·미리보기 봇은 보내주되 세지 않는다
        return r["landing_url"]
    src = conn.execute("SELECT click_param FROM core.conversion_sources WHERE network_code=%s "
                       "AND is_active", (r["net_code"],)).fetchone()
    token = new_click_token()
    out = links.build_outbound(
        r["landing_url"], r["net_code"], click_token=token,
        tracking=_tracking_by_network(conn, site["tenant_id"]).get(r["net_code"]),
        click_param=src["click_param"] if src else None, site_id=site["id"])
    record_touchpoint(
        conn, visitor_id=visitor_id, partner_id=ensure_partner(conn, site["tenant_id"]),
        site_id=site["id"], offer_id=r["id"], network_id=r["network_id"], channel=channel,
        ip=ip, user_agent=user_agent, click_token=token, payout_mode=out.mode)
    conn.execute("UPDATE core.member_sites SET clicks=clicks+1 WHERE id=%s", (site["id"],))
    return out.url


def performance(conn: Connection, tenant_id: int, days: int = 30) -> dict[str, Any]:
    """내 가게 실적 — 클릭이 어디로 나갔고, 누구 코드로 나갔는지."""
    since = "now() - make_interval(days => %(d)s)"
    p = {"t": tenant_id, "d": days}
    daily = conn.execute(
        f"SELECT (tp.occurred_at AT TIME ZONE 'Asia/Seoul')::date AS day, count(*) AS clicks "
        f"FROM core.touchpoints tp JOIN core.member_sites s ON s.id=tp.site_id "
        f"WHERE s.tenant_id=%(t)s AND NOT tp.is_bot AND tp.occurred_at >= {since} "
        f"GROUP BY 1 ORDER BY 1", p).fetchall()
    clicks = {r["code"]: dict(r) for r in conn.execute(
        f"SELECT n.code, count(*) AS clicks FROM core.touchpoints tp "
        f"JOIN core.member_sites s ON s.id=tp.site_id JOIN core.networks n ON n.id=tp.network_id "
        f"WHERE s.tenant_id=%(t)s AND NOT tp.is_bot AND tp.occurred_at >= {since} "
        f"GROUP BY 1", p).fetchall()}
    codes = _tracking_by_network(conn, tenant_id)
    networks = []
    for r in conn.execute(
            "SELECT n.code, n.display_name, count(*) AS products, "
            "(array_agg(o.landing_url ORDER BY o.id DESC) FILTER (WHERE o.landing_url IS NOT NULL))[1] AS sample "
            "FROM core.offers o JOIN core.networks n ON n.id=o.network_id "
            "WHERE o.is_active AND NOT n.is_example GROUP BY 1,2 ORDER BY 3 DESC").fetchall():
        mode = (links.build_outbound(r["sample"], r["code"], tracking=codes.get(r["code"])).mode
                if r["sample"] else "none")
        networks.append({"network_code": r["code"], "name": r["display_name"],
                         "products": r["products"], "mode": mode,
                         "clicks": clicks.get(r["code"], {}).get("clicks", 0)})
    conv = conn.execute(
        f"SELECT count(DISTINCT c.id) FILTER (WHERE c.status='pending') AS pending, "
        f"count(DISTINCT c.id) FILTER (WHERE c.status IN ('approved','paid')) AS approved "
        f"FROM core.conversions c JOIN core.touchpoints tp ON tp.click_token=c.click_token "
        f"JOIN core.member_sites s ON s.id=tp.site_id "
        f"WHERE s.tenant_id=%(t)s AND c.occurred_at >= {since}", p).fetchone()
    settlements = conn.execute(
        "SELECT st.period_start, st.period_end, st.share_krw, st.payable_krw, st.status "
        "FROM core.settlements st JOIN core.partners p ON p.id=st.partner_id "
        "WHERE p.tenant_id=%(t)s AND st.status<>'void' ORDER BY st.period_end DESC LIMIT 6",
        p).fetchall()
    return {"days": days, "clicks": sum(r["clicks"] for r in daily),
            "daily": [dict(r) for r in daily], "networks": networks,
            "conversions": dict(conv), "settlements": [dict(r) for r in settlements]}
