"""핵심 흐름 통합 시험 — 실제 PostgreSQL 에서 돈다(conftest 참고)."""

import secrets
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from gamdap.growth import ingest_conversions as ic
from gamdap.growth import service as gs
from gamdap.ingest import lifecycle as lc
from gamdap.members import links, orders, points, preview, service

D = Decimal


# ── 상품 수명주기 ─────────────────────────────────────────────
def _state(conn, oid):
    r = conn.execute("SELECT is_active, inactive_reason FROM core.offers WHERE id=%s", (oid,)).fetchone()
    return r["is_active"], r["inactive_reason"]


def test_same_track_in_three_stores_shows_once_and_hands_over(conn, offer):
    n = str(secrets.randbelow(10**12))
    kr, us, jp = offer("apple_media", n), offer("apple_media", n + "-US"), offer("apple_media", n + "-JP")
    lc.dedupe_storefronts(conn)
    assert _state(conn, kr) == (True, None)
    assert _state(conn, us) == _state(conn, jp) == (False, "duplicate")
    # 한국 판매가 끝나면 미국 상품이 이어받는다
    conn.execute("UPDATE core.offers SET is_active=FALSE, inactive_reason='stale' WHERE id=%s", (kr,))
    lc.dedupe_storefronts(conn)
    assert _state(conn, us) == (True, None) and _state(conn, jp) == (False, "duplicate")


def test_departed_flight_expires_and_returns_with_new_date(conn, offer):
    from gamdap.domain.schemas import NormalizedOffer
    from gamdap.ingest.upsert import bulk_upsert_offers
    ext = "SEL-" + secrets.token_hex(4)
    oid = offer("travelpayouts", ext, metric='{"departure_at":"2020-01-01T00:00:00Z"}')
    lc.expire_departed(conn)
    assert _state(conn, oid) == (False, "expired")
    net = conn.execute("SELECT network_id n FROM core.offers WHERE id=%s", (oid,)).fetchone()["n"]
    item = NormalizedOffer(network_id=net, external_product_id=ext, title="새 날짜",
                           native_metric_json={"departure_at": "2099-01-01"}, fetched_at=datetime.now(UTC))
    st = bulk_upsert_offers(conn, [item, item])     # 한 묶음 안 중복도 견딘다
    assert (st.inserted, st.updated) == (0, 1) and _state(conn, oid) == (True, None)
    assert bulk_upsert_offers(conn, [item]).unchanged == 1


def test_stale_only_when_source_was_healthy(conn, offer):
    code = "net_" + secrets.token_hex(3)
    old = offer(code, seen="now()-interval '10 days'")
    more = [offer(code, seen="now()-interval '10 days'") for _ in range(3)]
    fresh = offer(code)
    assert lc.mark_stale(conn, code) == 0            # 1/5 만 봤다 → 장애로 보고 그대로 둔다
    conn.execute("UPDATE core.offers SET last_seen_at=now() WHERE id=ANY(%s)", (more,))
    assert lc.mark_stale(conn, code) == 1
    assert _state(conn, old) == (False, "stale") and _state(conn, fresh) == (True, None)


# ── 주문·포인트 ───────────────────────────────────────────────
def test_order_grants_nothing_until_paid_and_only_once(conn, member):
    boss = member()
    code = conn.execute("SELECT referral_code c FROM core.tenants WHERE id=%s",
                        (boss["tenant_id"],)).fetchone()["c"]
    m = member(ref=code)
    t = m["tenant_id"]
    o = orders.create_order(conn, t, "pro")
    assert points.balance(conn, t) == 0 and service.authenticate(conn, m["token"])["plan_code"] == "free"
    assert orders.create_order(conn, t, "pro")["id"] == o["id"]
    assert not orders.confirm_order(conn, o["id"], actor="x")["already"]
    assert orders.confirm_order(conn, o["id"], actor="x")["already"]
    assert points.balance(conn, t) == 500 and points.balance(conn, boss["tenant_id"]) == 100
    first_end = service.authenticate(conn, m["token"])["current_period_end"]
    o2 = orders.create_order(conn, t, "pro")
    assert orders.confirm_order(conn, o2["id"], actor="x")["period_end"] > first_end + timedelta(days=27)
    assert points.balance(conn, boss["tenant_id"]) == 100      # 추천 보상은 첫 결제 한 번


def test_expired_plan_falls_back_to_free(conn, member):
    m = member()
    o = orders.create_order(conn, m["tenant_id"], "basic")
    orders.confirm_order(conn, o["id"], actor="x")
    conn.execute("UPDATE core.subscriptions SET current_period_end=now()-interval '1 minute' "
                 "WHERE tenant_id=%s AND status='active'", (m["tenant_id"],))
    assert service.authenticate(conn, m["token"])["plan_code"] is None
    assert orders.expire_due(conn) >= 1
    assert service.authenticate(conn, m["token"])["plan_code"] == "free"


def test_stripe_events_are_idempotent(conn, member):
    from gamdap.tenancy.stripe_webhook import handle_event
    m = member()
    o = orders.create_order(conn, m["tenant_id"], "basic")
    sub, inv = "sub_" + secrets.token_hex(4), "in_" + secrets.token_hex(4)
    done = {"type": "checkout.session.completed", "data": {"object": {
        "id": "cs_1", "payment_status": "paid", "subscription": sub, "invoice": inv,
        "metadata": {"order_id": str(o["id"])}}}}
    assert handle_event(conn, done) and handle_event(conn, done)
    cycle = {"type": "invoice.paid", "data": {"object": {
        "id": inv + "b", "subscription": sub, "billing_reason": "subscription_cycle"}}}
    assert handle_event(conn, cycle) and handle_event(conn, cycle)
    assert points.balance(conn, m["tenant_id"]) == 200


# ── 로그인 ────────────────────────────────────────────────────
def test_sessions_expire_logout_and_password_change(conn, member):
    m = member()
    mail = conn.execute("SELECT owner_email e FROM core.tenants WHERE id=%s", (m["tenant_id"],)).fetchone()["e"]
    other = service.login(conn, "  " + mail.upper() + " ", "password-1")["token"]
    with pytest.raises(service.AuthError):
        service.change_password(conn, m["user_id"], m["tenant_id"], "wrong", "password-2", m["token"])
    service.change_password(conn, m["user_id"], m["tenant_id"], "password-1", "password-2", m["token"])
    assert service.authenticate(conn, other) is None and service.authenticate(conn, m["token"])
    service.logout(conn, m["token"])
    assert service.authenticate(conn, m["token"]) is None
    late = service.login(conn, mail, "password-2")["token"]
    conn.execute("UPDATE core.api_keys SET expires_at=now()-interval '1 second' WHERE tenant_id=%s",
                 (m["tenant_id"],))
    assert service.authenticate(conn, late) is None


# ── 가게·링크·클릭 ───────────────────────────────────────────
def _shop(conn, m, network="travelpayouts"):
    points.grant(conn, m["tenant_id"], 100)
    return service.claim_builder(conn, m["tenant_id"], "general_basic", "시험 가게",
                                 filter={"network": network})


def test_click_uses_code_of_the_products_own_network(conn, member, offer):
    m = member()
    oid = offer("travelpayouts", url="https://www.aviasales.com/search/SEL0101TYO1")
    shop = _shop(conn, m)
    go = lambda: service.go(conn, shop["slug"], oid, visitor_id="v1", user_agent="Mozilla")  # noqa: E731
    assert "marker" not in go()
    service.connect_affiliate(conn, m["tenant_id"], "travelpayouts", {"marker": "55555"})
    url = go()
    tp = conn.execute("SELECT * FROM core.touchpoints WHERE site_id=%s ORDER BY id DESC LIMIT 1",
                      (shop["site_id"],)).fetchone()
    assert f"marker=55555.{tp['click_token']}" in url and tp["payout_mode"] == "direct"
    assert conn.execute("SELECT clicks c, views v FROM core.member_sites WHERE id=%s",
                        (shop["site_id"],)).fetchone() == {"c": 2, "v": 0}
    # 로봇은 세지 않고, 다른 가게 상품·내려간 상품은 열리지 않는다
    service.go(conn, shop["slug"], oid, visitor_id="v", is_bot=True)
    assert conn.execute("SELECT clicks c FROM core.member_sites WHERE id=%s",
                        (shop["site_id"],)).fetchone()["c"] == 2
    assert service.go(conn, shop["slug"], offer("apple_media"), visitor_id="v") is None
    conn.execute("UPDATE core.offers SET is_active=FALSE, inactive_reason='manual' WHERE id=%s", (oid,))
    assert service.render_product(conn, shop["slug"], oid) is None


def test_plan_limits_networks_and_secret_survives_update(conn, member):
    m = member()
    t = m["tenant_id"]
    service.connect_affiliate(conn, t, "travelpayouts", {"marker": "11111"}, secret="s3")
    service.connect_affiliate(conn, t, "travelpayouts", {"marker": "22222"})
    assert service.list_affiliate_accounts(conn, t)[0]["has_secret"]
    with pytest.raises(service.BuilderError):
        service.connect_affiliate(conn, t, "amazon_assoc", {"tag": "me-20"})


def test_example_products_stay_out_of_real_shops(conn, member, offer):
    m = member()
    ex, real = offer("opendata", url=None), offer("apple_media")
    points.grant(conn, m["tenant_id"], 100)
    shop = service.claim_builder(conn, m["tenant_id"], "general_basic", "가게")
    ids = {p["id"] for p in service.render_site(conn, shop["slug"], limit=9999)["products"]}
    assert real in ids and ex not in ids


# ── 체험 ──────────────────────────────────────────────────────
def test_related_products_stay_inside_the_shop(conn, offer):
    from gamdap.members.catalog import query_products, related
    code = "net_" + secrets.token_hex(3)
    a, b, _outside = offer(code), offer(code), offer(code)
    shop = {"offer_ids": [a, b]}
    row = query_products(conn, filter=shop, offer_id=a, limit=1)[0]
    assert [p["id"] for p in related(conn, row, within=shop)] == [b]


def test_updating_a_shop_keeps_settings_it_did_not_mention(conn, member):
    me = member()
    tid = me["tenant_id"]
    points.grant(conn, tid, 1000)
    made = service.claim_builder(conn, tid, "general_basic", "가게", config={"primary_color": "#112233"})
    service.update_site(conn, tid, made["site_id"], config={"theme": "light"})
    cfg = conn.execute("SELECT config FROM core.member_sites WHERE id=%s", (made["site_id"],)).fetchone()["config"]
    assert (cfg["primary_color"], cfg["theme"]) == ("#112233", "light")


def test_adult_genres_never_enter_the_catalog():
    from gamdap.connectors.itunes import ITunesConnector
    body = {"results": [{"trackId": i, "trackViewUrl": "https://x", "trackName": "t", "primaryGenreName": g}
                        for i, g in enumerate(["Erotica", "Fiction"], 1)]}
    got = ITunesConnector.parse_results(body, None, datetime.now(UTC))
    assert [o.raw_category for o in got] == ["Fiction"]


def test_every_builder_can_be_previewed_without_login(conn, offer):
    offer("opendata", url=None, title="Table Lamp")
    offer("apple_media")
    offer("apple_media", offer_type="app_install")
    kinds = [b["kind"] for b in service.list_builders(conn)]
    assert len(kinds) == 13
    before = conn.execute("SELECT count(*) c FROM core.touchpoints").fetchone()["c"]
    for k in kinds:
        d = preview.render_preview(conn, k)
        assert d["preview"] and d["kind"] == k and d["products"], k
        assert preview.preview_product(conn, k, d["products"][0]["id"])["preview"]
    assert conn.execute("SELECT count(*) c FROM core.touchpoints").fetchone()["c"] == before
    assert preview.render_preview(conn, "nope") is None


def test_preview_shows_visitors_own_code_in_link(conn, offer):
    oid = offer("travelpayouts", url="https://www.aviasales.com/search/SEL0101TYO1")
    p = preview.preview_product(conn, "shopping", oid, code="77777")
    assert "marker=77777" in p["buy_url"] and p["affiliate_applied"]
    assert not preview.preview_product(conn, "shopping", oid, code="a&b=c")["affiliate_applied"]


# ── 전환·정산 ─────────────────────────────────────────────────
@pytest.fixture()
def sale(conn, member, offer):
    """위탁 판매 한 건을 만드는 함수: 클릭 → 포스트백."""
    code = "tn_" + secrets.token_hex(3)
    oid = offer(code)
    net = conn.execute("SELECT network_id n FROM core.offers WHERE id=%s", (oid,)).fetchone()["n"]
    ic.upsert_source(conn, network_code=code, network_id=net, signature_algo="none",
                     allow_ips=["1.2.3.4"])
    m = member()
    pid = gs.ensure_partner(conn, m["tenant_id"])

    def make(amount, ref=None, *, status="approved", mode="consigned", day=None, token=None):
        ref = ref or secrets.token_hex(5)
        raw = {"order_id": ref, "commission": str(amount), "status": status}
        if token is None:
            token = "tb" + secrets.token_hex(16)
            gs.record_touchpoint(conn, visitor_id="v" + ref, partner_id=pid, offer_id=oid,
                                 network_id=net, click_token=token, payout_mode=mode)
            raw["subid"] = token
        res = ic.handle_postback(conn, network_code=code, raw=raw, source_ip="1.2.3.4")
        if day:
            conn.execute("UPDATE core.touchpoints SET occurred_at=%s WHERE click_token=%s",
                         (day - timedelta(hours=1), token))
            conn.execute("UPDATE core.conversions SET occurred_at=%s WHERE id=%s", (day, res.conversion_id))
        gs.run_attribution(conn, limit=5000)
        return ref, res
    make.partner = pid
    make.code = code
    return make


def _settle(conn, pid, start, end, *, action="confirm"):
    gs.build_settlement(conn, period_start=start, period_end=end)
    st = conn.execute("SELECT * FROM core.settlements WHERE partner_id=%s AND period_start=%s "
                      "AND period_end=%s", (pid, start, end)).fetchone()
    if st and action:
        gs.transition_settlement(conn, st["id"], action)
    return st


P1, P2, P3 = ((date(2031, m, 1), date(2031, m, 28)) for m in (1, 2, 3))
DAY1 = datetime(2031, 1, 10, tzinfo=UTC)


def _check(st):
    assert st["share_krw"] + st["override_krw"] - st["holdback_krw"] + st["adjust_krw"] \
        == st["payable_krw"] + st["carried_krw"]


def test_only_approved_consigned_sales_are_settled(conn, sale):
    sale(100000, day=DAY1)
    sale(70000, status="pending", day=DAY1)
    sale(90000, mode="direct", day=DAY1)
    st = _settle(conn, sale.partner, *P1)
    assert st["share_krw"] == D("50000") and st["holdback_krw"] == D("5000")
    assert st["payable_krw"] == D("45000")
    _check(st)


def test_overlapping_periods_never_pay_twice_and_confirmed_is_frozen(conn, sale):
    sale(100000, day=DAY1)
    _settle(conn, sale.partner, *P1)
    with pytest.raises(gs.SettlementError):
        gs.build_settlement(conn, period_start=P1[0], period_end=P1[1])
    assert _settle(conn, sale.partner, date(2031, 1, 5), date(2031, 1, 27)) is None


def test_late_approval_lands_in_next_settlement(conn, sale):
    ref, _ = sale(100000, status="pending", day=DAY1)
    assert _settle(conn, sale.partner, *P1) is None
    assert sale(100000, ref, token="x")[1].outcome == "updated"
    assert _settle(conn, sale.partner, *P2)["share_krw"] == D("50000")


def test_refund_after_payment_is_clawed_back_then_reinstated(conn, sale):
    ref, _ = sale(100000, day=DAY1)
    _settle(conn, sale.partner, *P1)
    assert sale(100000, ref, status="refunded", token="x")[1].outcome == "updated"
    st = _settle(conn, sale.partner, *P2)
    # 환수 5만 − 보류 해제 5천 = 45,000 을 다음에 차감
    assert st["payable_krw"] == 0 and st["carried_krw"] == D("-45000")
    _check(st)
    sale(100000, ref, token="x")
    st3 = _settle(conn, sale.partner, *P3)
    assert st3["share_krw"] == D("50000") and st3["payable_krw"] == 0
    _check(st3)


def test_amount_revision_books_only_the_difference(conn, sale):
    ref, _ = sale(100000, day=DAY1)
    _settle(conn, sale.partner, *P1)
    sale(140000, ref, token="x")
    st = _settle(conn, sale.partner, *P2)
    assert st["share_krw"] + st["adjust_krw"] - D("5000") == D("20000")   # 5천은 보류 해제분
    _check(st)


def test_small_payout_carries_over_and_holdback_matures(conn, sale):
    sale(10000, day=DAY1)
    first = _settle(conn, sale.partner, *P1)
    assert first["payable_krw"] == 0 and first["carried_krw"] == D("4500")
    sale(100000, day=datetime(2031, 2, 3, tzinfo=UTC))
    second = _settle(conn, sale.partner, *P2)
    # 45,000 + 이월 4,500 + 보류 해제 500(1/28 + 30일 = 2/27)
    assert second["payable_krw"] == D("50000")
    _check(second)


def test_ledger_total_equals_commission_total(conn, sale):
    sale("33333.3333", day=DAY1)
    sale("0.0007", day=DAY1)
    gs.build_settlement(conn, period_start=P1[0], period_end=P1[1])
    total = conn.execute(
        "SELECT sum(l.amount_krw) t FROM core.settlement_lines l JOIN core.settlements s ON "
        "s.id=l.settlement_id JOIN core.conversions c ON c.id=l.ref_id JOIN core.conversion_sources cs "
        "ON cs.network_id=c.network_id WHERE cs.network_code=%s", (sale.code,)).fetchone()["t"]
    assert total == D("33333.3340")


def test_payment_needs_reference_and_fraud_blocks_confirmation(conn, sale):
    sale(100000, day=DAY1)
    st = _settle(conn, sale.partner, *P1, action=None)
    sig = conn.execute("INSERT INTO core.fraud_signals (partner_id, kind, severity, score) "
                       "VALUES (%s,'click_burst','critical',1) RETURNING id", (sale.partner,)).fetchone()["id"]
    with pytest.raises(gs.SettlementError):
        gs.transition_settlement(conn, st["id"], "confirm")
    conn.execute("UPDATE core.fraud_signals SET resolved_at=now() WHERE id=%s", (sig,))
    gs.transition_settlement(conn, st["id"], "confirm")
    with pytest.raises(gs.SettlementError):
        gs.transition_settlement(conn, st["id"], "pay")
    assert gs.transition_settlement(conn, st["id"], "pay", payment_ref="T-1")["status"] == "paid"
    with pytest.raises(gs.SettlementError):
        gs.transition_settlement(conn, st["id"], "void")


def test_unsigned_unrestricted_postbacks_are_refused(conn):
    with pytest.raises(ValueError):
        ic.upsert_source(conn, network_code="x" + secrets.token_hex(3), signature_algo="none")


def test_registering_partner_twice_keeps_tree(conn, member):
    a, b = member()["tenant_id"], member()["tenant_id"]
    top = gs.register_partner(conn, tenant_id=a, display_name="상위")
    kid = gs.register_partner(conn, tenant_id=b, display_name="하위", parent_id=top["id"])
    assert gs.register_partner(conn, tenant_id=b, display_name="새 이름")["path"] == kid["path"]


def test_link_specs_cover_seeded_networks(conn):
    seeded = {r["code"] for r in conn.execute("SELECT code FROM core.networks WHERE NOT is_example "
                                              "AND adapter IS NOT NULL AND is_active").fetchall()}
    assert {"coupang_partners", "cj_affiliate", "impact", "amazon_assoc", "clickbank"} <= seeded
    assert seeded & set(links.SPECS) >= {"coupang_partners", "amazon_assoc"}
