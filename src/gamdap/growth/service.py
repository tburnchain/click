"""위탁 확장 오케스트레이션 — 엔진(순수함수)과 DB 를 연결한다.

운영 플로우
  1) record_touchpoint  : 방문자 클릭을 이벤트 원장에 적재(집계 아님)
  2) record_conversion  : 네트워크 전환 콜백을 멱등 적재
  3) run_attribution    : 전환의 방문자 경로를 되짚어 터치포인트에 기여 배분
  4) refresh_metrics    : 파트너 일별 집계 + 베이지안 보정 지표 갱신
  5) rescore_partners   : 종합 스코어·티어 재산정(히스테리시스)
  6) run_fraud_scan     : 부정 신호 탐지·적재
  7) build_settlement   : 정산 생성(다단계 배분·환수·보류 해제·이월) → 확정 → 지급 기록
각 단계는 멱등이며, 어트리뷰션 모델을 바꾸면 3)부터 소급 재계산할 수 있다.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from psycopg import Connection

from gamdap.config import get_settings
from gamdap.growth import conversions as cvs
from gamdap.growth import fraud as fr
from gamdap.growth import scoring as sc
from gamdap.growth.attribution import Touch, attribute, credit_amounts
from gamdap.growth.settlement import (
    QUANT,
    Contract,
    PartnerNode,
    apply_holdback,
    resolve_contract,
    split_commission,
)
from gamdap.logging import get_logger

log = get_logger("growth.service")

_ZERO = Decimal("0")
DEFAULT_MODEL = "time_decay"
LOOKBACK_DAYS = 30


def _hash(value: str | None) -> str | None:
    """개인정보(IP/UA)는 원문 대신 서버 비밀키로 만든 해시만 저장(사전 대입으로 못 되돌린다)."""
    if not value:
        return None
    return hmac.new(get_settings().app_secret.encode(), value.encode(),
                    hashlib.sha256).hexdigest()[:32]


# ─────────────────────────────────────────────────────────────
# 1. 파트너 등록 — 물질화 경로 유지
# ─────────────────────────────────────────────────────────────
def register_partner(conn: Connection, *, tenant_id: int, display_name: str,
                     parent_id: int | None = None, kind: str = "partner") -> dict:
    """파트너 생성. path/depth 를 부모로부터 유도해 하위트리 조회를 O(index) 로.

    이미 파트너인 회원이면 이름만 고친다. 상위 관계를 다시 쓰면 하위 트리의 경로가
    통째로 어긋나고 오버라이드가 엉뚱한 사람에게 간다.
    """
    existing = conn.execute("SELECT id, path, depth FROM core.partners WHERE tenant_id=%s",
                            (tenant_id,)).fetchone()
    if existing:
        conn.execute("UPDATE core.partners SET display_name=%s WHERE id=%s",
                     (display_name, existing["id"]))
        return dict(existing)
    parent_path, parent_depth = "/", -1
    if parent_id:
        row = conn.execute("SELECT path, depth FROM core.partners WHERE id=%s",
                           (parent_id,)).fetchone()
        if not row:
            raise ValueError(f"상위 파트너 없음: {parent_id}")
        parent_path, parent_depth = row["path"], row["depth"]

    new = conn.execute(
        "INSERT INTO core.partners (tenant_id, parent_id, path, depth, kind, display_name) "
        "VALUES (%s,%s,%s,%s,%s,%s) "
        "ON CONFLICT (tenant_id) DO UPDATE SET display_name=EXCLUDED.display_name "
        "RETURNING id, path",
        (tenant_id, parent_id, "/", parent_depth + 1, kind, display_name)).fetchone()

    path = f"{parent_path}{new['id']}/" if parent_id else f"/{new['id']}/"
    conn.execute("UPDATE core.partners SET path=%s WHERE id=%s", (path, new["id"]))
    return {"id": new["id"], "path": path, "depth": parent_depth + 1}


def ensure_partner(conn: Connection, tenant_id: int) -> int:
    """회원의 파트너 번호. 없으면 만든다(가게를 세운 회원은 모두 파트너다)."""
    row = conn.execute("SELECT id FROM core.partners WHERE tenant_id=%s", (tenant_id,)).fetchone()
    if row:
        return int(row["id"])
    t = conn.execute("SELECT name FROM core.tenants WHERE id=%s", (tenant_id,)).fetchone()
    return int(register_partner(conn, tenant_id=tenant_id, display_name=t["name"])["id"])


def house_partner_id(conn: Connection) -> int:
    row = conn.execute("SELECT id FROM core.partners WHERE kind='house' ORDER BY id LIMIT 1").fetchone()
    if not row:
        raise RuntimeError("하우스 파트너 미존재 — 마이그레이션 0023 확인")
    return row["id"]


# ─────────────────────────────────────────────────────────────
# 2. 이벤트 적재
# ─────────────────────────────────────────────────────────────
def record_touchpoint(conn: Connection, *, visitor_id: str, partner_id: int | None,
                      site_id: int | None = None, offer_id: int | None = None,
                      network_id: int | None = None, channel: str = "direct",
                      device: str | None = None, country: str | None = None,
                      ip: str | None = None, user_agent: str | None = None,
                      session_id: str | None = None, is_bot: bool = False,
                      click_token: str | None = None, payout_mode: str | None = None) -> int:
    """클릭 1건을 불변 이벤트로 적재. IP/UA 는 해시만 저장한다.

    click_token 은 나가는 제휴 딥링크에 subid 로 심어지고, 네트워크가 전환 보고 시
    되돌려준다 → 확정 귀속의 근거가 된다. 미지정 시 자동 발급한다.
    """
    from gamdap.growth.postback import new_click_token
    token = click_token or new_click_token()
    row = conn.execute(
        "INSERT INTO core.touchpoints (visitor_id, session_id, partner_id, site_id, offer_id, "
        "network_id, channel, device, country, ip_hash, ua_hash, is_bot, click_token, payout_mode) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
        (visitor_id, session_id, partner_id, site_id, offer_id, network_id, channel,
         device, (country or "")[:2] or None, _hash(ip), _hash(user_agent), is_bot,
         token, payout_mode)).fetchone()
    return row["id"]


def record_conversion(conn: Connection, *, visitor_id: str, network_id: int | None,
                      offer_id: int | None = None, order_ref: str | None = None,
                      gross_amount: Decimal | None = None, currency: str = "KRW",
                      commission_amount: Decimal | None = None,
                      commission_krw: Decimal | None = None,
                      status: str = "pending", raw: dict | None = None) -> int | None:
    """전환 적재(멱등). 같은 (network, order_ref) 는 새로 넣지 않고 상태·금액만 반영한다."""
    import json
    if order_ref:
        cvs.lock_order(conn, network_id, order_ref)
        dup = cvs.find_order(conn, network_id, order_ref)
        if dup:
            cvs.apply_update(conn, dup, status=status, gross_amount=gross_amount,
                             commission_amount=commission_amount, commission_krw=commission_krw)
            return dup["id"]
    row = conn.execute(
        "INSERT INTO core.conversions (visitor_id, network_id, offer_id, order_ref, "
        "gross_amount, currency, commission_amount, commission_krw, status, raw) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb) RETURNING id",
        (visitor_id, network_id, offer_id, order_ref, gross_amount, currency[:3],
         commission_amount, commission_krw, status,
         json.dumps(raw or {}, ensure_ascii=False))).fetchone()
    return row["id"]


# ─────────────────────────────────────────────────────────────
# 3. 어트리뷰션
# ─────────────────────────────────────────────────────────────
def run_attribution(conn: Connection, *, model: str = DEFAULT_MODEL,
                    lookback_days: int = LOOKBACK_DAYS, limit: int = 1000) -> dict:
    """미귀속 전환을 찾아 방문자 경로에 기여를 배분한다.

    같은 (전환, 모델) 조합은 UNIQUE 제약으로 중복 적재되지 않는다(멱등).
    model="auto" 면 표본이 충분해 활성화된 최선 모델을 자동 선택한다
    (부족하면 시간감쇠로 안전하게 내려온다).
    """
    channel_weights: dict[str, float] = {}
    if model == "auto":
        from gamdap.growth.model_gate import active_model
        model, channel_weights = active_model(conn)

    convs = conn.execute(
        "SELECT c.id, c.occurred_at, c.visitor_id, COALESCE(c.commission_krw,0) AS krw "
        "FROM core.conversions c "
        "WHERE c.status <> 'rejected' "
        "  AND NOT EXISTS (SELECT 1 FROM core.attributions a "
        "                  WHERE a.conversion_id=c.id AND a.model=%s) "
        # 경로가 없는 전환은 배분할 수 없다. 대기열에 남기면 뒤의 전환을 영영 막는다.
        "  AND EXISTS (SELECT 1 FROM core.touchpoints t WHERE t.visitor_id=c.visitor_id "
        "              AND NOT t.is_bot AND t.occurred_at <= c.occurred_at "
        "              AND t.occurred_at >= c.occurred_at - make_interval(days => %s)) "
        "ORDER BY c.occurred_at DESC LIMIT %s", (model, lookback_days, limit)).fetchall()

    attributed = 0
    credited_total = _ZERO
    for cv in convs:
        tps = conn.execute(
            "SELECT id, partner_id, occurred_at, COALESCE(channel,'direct') AS channel "
            "FROM core.touchpoints "
            "WHERE visitor_id=%s AND occurred_at <= %s AND occurred_at >= %s "
            "  AND is_bot = FALSE "
            "ORDER BY occurred_at",
            (cv["visitor_id"], cv["occurred_at"],
             cv["occurred_at"] - timedelta(days=lookback_days))).fetchall()
        if not tps:
            continue

        touches = [Touch(touchpoint_id=t["id"], partner_id=t["partner_id"],
                         occurred_at=t["occurred_at"], channel=t["channel"]) for t in tps]
        weights = attribute(touches, model=model, lookback_days=lookback_days,
                            conversion_at=cv["occurred_at"],
                            channel_weights=channel_weights or None)
        amounts = credit_amounts(weights, Decimal(str(cv["krw"] or 0)))

        for t, w, amt in zip(touches, weights, amounts, strict=True):
            if w <= 0:
                continue
            conn.execute(
                "INSERT INTO core.attributions (conversion_id, conversion_at, touchpoint_id, "
                "partner_id, model, weight, credited_krw) VALUES (%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (conversion_id, touchpoint_id, model) DO UPDATE "
                "SET weight=EXCLUDED.weight, credited_krw=EXCLUDED.credited_krw, "
                "    computed_at=now()",
                (cv["id"], cv["occurred_at"], t.touchpoint_id, t.partner_id, model,
                 round(w, 12), amt))
            credited_total += amt
        attributed += 1

    log.info("growth.attribution_done", model=model, conversions=attributed,
             credited_krw=str(credited_total))
    return {"model": model, "conversions": attributed, "credited_krw": credited_total}


# ─────────────────────────────────────────────────────────────
# 4. 파트너 집계·스코어링
# ─────────────────────────────────────────────────────────────
def refresh_metrics(conn: Connection, *, day: date | None = None,
                    model: str = DEFAULT_MODEL) -> int:
    """파트너 일별 실적 집계 + 베이지안 보정 지표 갱신(멱등 upsert)."""
    target = day or (datetime.now(UTC).date() - timedelta(days=1))
    rows = conn.execute(
        "WITH tp AS ("
        "  SELECT partner_id, count(*) clicks, count(DISTINCT visitor_id) uv "
        "  FROM core.touchpoints "
        "  WHERE occurred_at::date = %(d)s AND is_bot = FALSE AND partner_id IS NOT NULL "
        "  GROUP BY 1), "
        "at AS ("
        "  SELECT partner_id, count(DISTINCT conversion_id) convs, "
        "         COALESCE(sum(credited_krw),0) rev "
        "  FROM core.attributions "
        "  WHERE conversion_at::date = %(d)s AND model=%(m)s AND partner_id IS NOT NULL "
        "  GROUP BY 1) "
        "SELECT COALESCE(tp.partner_id, at.partner_id) partner_id, "
        "       COALESCE(tp.clicks,0) clicks, COALESCE(tp.uv,0) uv, "
        "       COALESCE(at.convs,0) convs, COALESCE(at.rev,0) rev "
        "FROM tp FULL OUTER JOIN at ON at.partner_id = tp.partner_id",
        {"d": target, "m": model}).fetchall()

    # 전환이 반려되어 실적이 사라진 파트너의 옛 숫자가 남지 않도록 그날 치를 새로 쓴다
    conn.execute("DELETE FROM core.partner_metrics_daily WHERE day=%s", (target,))

    # 모집단 사전분포(수축용)
    stats = [sc.PartnerStats(partner_id=r["partner_id"], clicks=r["clicks"],
                             conversions=r["convs"], revenue_krw=float(r["rev"]),
                             unique_visitors=r["uv"]) for r in rows]
    priors = sc.cohort_priors(stats) if stats else None

    for r in rows:
        clicks, convs = r["clicks"], r["convs"]
        rev = float(r["rev"] or 0)
        if priors:
            alpha, beta = priors["prior_ab"]
            cvr = sc.shrink_rate(convs, clicks, alpha, beta)
            epc = sc.shrink_mean(rev, clicks, priors["prior_epc"])
        else:
            cvr = (convs / clicks) if clicks else 0.0
            epc = (rev / clicks) if clicks else 0.0
        conn.execute(
            "INSERT INTO core.partner_metrics_daily (partner_id, day, clicks, unique_visitors, "
            "conversions, revenue_krw, epc_krw, cvr, cvr_lower, computed_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,now()) "
            "ON CONFLICT (partner_id, day) DO UPDATE SET clicks=EXCLUDED.clicks, "
            "  unique_visitors=EXCLUDED.unique_visitors, conversions=EXCLUDED.conversions, "
            "  revenue_krw=EXCLUDED.revenue_krw, epc_krw=EXCLUDED.epc_krw, cvr=EXCLUDED.cvr, "
            "  cvr_lower=EXCLUDED.cvr_lower, computed_at=now()",
            (r["partner_id"], target, clicks, r["uv"], convs, rev,
             round(epc, 6), round(cvr, 8), round(sc.wilson_lower_bound(convs, clicks), 8)))
    return len(rows)


def rescore_partners(conn: Connection, *, window_days: int = 30) -> int:
    """최근 window 실적으로 종합점수·티어 재산정(히스테리시스 적용)."""
    since = datetime.now(UTC).date() - timedelta(days=window_days)
    rows = conn.execute(
        "SELECT p.id, p.tier, p.tier_locked_until, "
        "       COALESCE(sum(m.clicks),0) clicks, COALESCE(sum(m.conversions),0) convs, "
        "       COALESCE(sum(m.revenue_krw),0) rev, COALESCE(sum(m.unique_visitors),0) uv, "
        "       count(m.day) active_days, "
        "       COALESCE((ip.channels->0->>'followers')::bigint, 0) followers "
        "FROM core.partners p "
        "LEFT JOIN core.partner_metrics_daily m ON m.partner_id=p.id AND m.day >= %s "
        "LEFT JOIN core.influencer_profiles ip ON ip.partner_id=p.id "
        "WHERE p.status='active' AND p.kind <> 'house' "
        "GROUP BY p.id, p.tier, p.tier_locked_until, ip.channels", (since,)).fetchall()
    if not rows:
        return 0

    stats = [sc.PartnerStats(
        partner_id=r["id"], clicks=r["clicks"], conversions=r["convs"],
        revenue_krw=float(r["rev"]), unique_visitors=r["uv"],
        followers=int(r["followers"] or 0), active_days=r["active_days"]) for r in rows]
    priors = sc.cohort_priors(stats)
    by_id = {r["id"]: r for r in rows}

    today = datetime.now(UTC).date()
    for s in stats:
        row = by_id[s.partner_id]
        result = sc.score_partner(s, current_tier=row["tier"], **priors)
        new_tier = result.tier
        # 티어 잠금 기간에는 강등하지 않는다(계약 안정성)
        locked = row["tier_locked_until"] and row["tier_locked_until"] >= today
        if locked and sc._TIER_ORDER.get(new_tier, 0) < sc._TIER_ORDER.get(row["tier"], 0):
            new_tier = row["tier"]
        conn.execute(
            "UPDATE core.partners SET tier=%s, tier_updated_at=now() WHERE id=%s",
            (new_tier, s.partner_id))
        conn.execute(
            "INSERT INTO core.influencer_profiles (partner_id, reach_score, engagement_score, "
            "conversion_score, fraud_score, composite_score, scored_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,now()) "
            "ON CONFLICT (partner_id) DO UPDATE SET reach_score=EXCLUDED.reach_score, "
            "  engagement_score=EXCLUDED.engagement_score, conversion_score=EXCLUDED.conversion_score, "
            "  fraud_score=EXCLUDED.fraud_score, composite_score=EXCLUDED.composite_score, "
            "  scored_at=now()",
            (s.partner_id, result.reach, result.engagement, result.conversion,
             result.fraud, result.composite))
    return len(stats)


# ─────────────────────────────────────────────────────────────
# 5. 부정 탐지
# ─────────────────────────────────────────────────────────────
def run_fraud_scan(conn: Connection, *, window_days: int = 7) -> int:
    """최근 트래픽에 대해 이상 신호를 탐지·적재."""
    import json
    since = datetime.now(UTC) - timedelta(days=window_days)
    partners = conn.execute(
        "SELECT DISTINCT partner_id FROM core.touchpoints "
        "WHERE occurred_at >= %s AND partner_id IS NOT NULL", (since,)).fetchall()
    if not partners:
        return 0

    # 모집단 CVR(이상치 판정 기준)
    pop = conn.execute(
        "SELECT CASE WHEN sum(clicks)>0 THEN sum(conversions)::float/sum(clicks) ELSE 0 END cvr "
        "FROM core.partner_metrics_daily WHERE day >= %s GROUP BY partner_id "
        "HAVING sum(clicks) > 0", (since.date(),)).fetchall()
    population_cvr = [float(r["cvr"]) for r in pop]

    found = 0
    for p in partners:
        pid = p["partner_id"]
        tps = conn.execute(
            "SELECT occurred_at, ip_hash, is_bot FROM core.touchpoints "
            "WHERE partner_id=%s AND occurred_at >= %s", (pid, since)).fetchall()
        if not tps:
            continue
        hours = [t["occurred_at"].hour for t in tps]
        ips = [t["ip_hash"] for t in tps if t["ip_hash"]]
        bots = sum(1 for t in tps if t["is_bot"])
        clicks = len(tps)
        conv_row = conn.execute(
            "SELECT count(DISTINCT conversion_id) c FROM core.attributions "
            "WHERE partner_id=%s AND conversion_at >= %s", (pid, since)).fetchone()
        convs = conv_row["c"] if conv_row else 0
        cvr = (convs / clicks) if clicks else 0.0
        baseline = clicks / max(1.0, window_days * 24.0)
        recent = conn.execute(
            "SELECT count(*) c FROM core.touchpoints WHERE partner_id=%s "
            "AND occurred_at >= now() - interval '1 hour'", (pid,)).fetchone()["c"]

        signals = fr.evaluate_partner(
            hours=hours, ip_hashes=ips, recent_clicks=recent, baseline_hourly=baseline,
            cvr=cvr, population_cvr=population_cvr, clicks=clicks, bot_clicks=bots)
        for s in signals:
            # 같은 신호가 아직 열려 있으면 갱신만 한다(매일 같은 경고가 쌓이지 않게)
            if conn.execute(
                    "UPDATE core.fraud_signals SET severity=%s, score=%s, evidence=%s::jsonb, "
                    "detected_at=now() WHERE partner_id=%s AND kind=%s AND resolved_at IS NULL",
                    (s.severity, round(s.score, 4), json.dumps(s.evidence, ensure_ascii=False),
                     pid, s.kind)).rowcount:
                found += 1
                continue
            conn.execute(
                "INSERT INTO core.fraud_signals (partner_id, kind, severity, score, evidence) "
                "VALUES (%s,%s,%s,%s,%s::jsonb)",
                (pid, s.kind, s.severity, round(s.score, 4),
                 json.dumps(s.evidence, ensure_ascii=False)))
            found += 1
        if signals:
            conn.execute(
                "UPDATE core.influencer_profiles SET fraud_score=%s WHERE partner_id=%s",
                (fr.risk_score(signals), pid))
    return found


# ─────────────────────────────────────────────────────────────
# 6. 정산
# ─────────────────────────────────────────────────────────────
def _partner_nodes(conn: Connection) -> dict[int, PartnerNode]:
    rows = conn.execute("SELECT id, parent_id, kind FROM core.partners").fetchall()
    return {r["id"]: PartnerNode(partner_id=r["id"], parent_id=r["parent_id"], kind=r["kind"])
            for r in rows}


class SettlementError(ValueError):
    pass


_DEFAULT_SHARE = {"bronze": "0.50", "silver": "0.60", "gold": "0.70",
                  "platinum": "0.78", "diamond": "0.85"}


class _Contracts:
    """파트너별 적용 계약. 한 번 정산하는 동안 같은 계약을 다시 읽지 않는다."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn
        self._rows: dict[int, list[dict]] = {}
        self._tier: dict[int, tuple[str, str]] = {}

    def partner(self, partner_id: int) -> tuple[str, str]:
        if partner_id not in self._tier:
            r = self._conn.execute("SELECT tier, status FROM core.partners WHERE id=%s",
                                   (partner_id,)).fetchone()
            self._tier[partner_id] = (r["tier"], r["status"])
        return self._tier[partner_id]

    def get(self, partner_id: int, on: date, *, network_id: int | None = None,
            category: str | None = None, offer_type: str | None = None) -> Contract:
        """전환이 일어난 날 유효했던 계약. 없으면 등급 기본값."""
        if partner_id not in self._rows:
            self._rows[partner_id] = [dict(r) for r in self._conn.execute(
                "SELECT id, scope, revenue_share, override_rates, holdback_rate, holdback_days, "
                "       min_payout_krw, priority, effective_from, effective_to "
                "FROM core.consignment_contracts WHERE partner_id=%s AND status='active'",
                (partner_id,)).fetchall()]
        live = [c for c in self._rows[partner_id]
                if c["effective_from"] <= on and (c["effective_to"] is None or c["effective_to"] >= on)]
        picked = resolve_contract(live, network_id=network_id, category=category,
                                  offer_type=offer_type) if live else None
        if picked:
            return Contract(
                partner_id=partner_id,
                revenue_share=Decimal(str(picked["revenue_share"])),
                override_rates=tuple(Decimal(str(x)) for x in (picked["override_rates"] or [])),
                holdback_rate=Decimal(str(picked["holdback_rate"])),
                holdback_days=picked["holdback_days"],
                min_payout_krw=Decimal(str(picked["min_payout_krw"])))
        return Contract(partner_id=partner_id,
                        revenue_share=Decimal(_DEFAULT_SHARE.get(self.partner(partner_id)[0], "0.50")),
                        override_rates=(Decimal("0.05"), Decimal("0.02")),
                        holdback_rate=Decimal("0.10"), holdback_days=30,
                        min_payout_krw=Decimal("10000"))


_SETTLE_LOCK = 7204026


def build_settlement(conn: Connection, *, period_start: date, period_end: date,
                     model: str = DEFAULT_MODEL) -> dict:
    """정산 초안을 만든다.

    전환 하나하나가 원장 줄(ref_id=전환번호)로 남고, 그 줄이 '이미 정산했는가'의 유일한
    근거다. 그래서 기간을 겹치게 잡아도 두 번 지급되지 않고, 늦게 승인된 전환은 다음
    정산에 자동으로 실리며, 반품·금액 정정은 지난 정산을 고치지 않고 이번 정산에서
    환수·재계상된다.

    불변식
      Σ(원장 줄) = 승인된 위탁 전환의 수수료 총액 (하우스가 잔차 흡수)
      share + override − holdback + adjust = payable + carried
    """
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (_SETTLE_LOCK,))
    fixed = conn.execute(
        "SELECT count(*) n FROM core.settlements WHERE period_start=%s AND period_end=%s "
        "AND status IN ('confirmed','paid')", (period_start, period_end)).fetchone()["n"]
    if fixed:
        raise SettlementError("이미 확정된 기간입니다. 이후 변동분은 다음 기간 정산에 자동으로 실립니다")
    # 같은 기간 초안은 버리고 다시 만든다(이월·보류 연결은 FK 가 되돌린다)
    conn.execute("DELETE FROM core.settlements WHERE period_start=%s AND period_end=%s "
                 "AND status IN ('draft','void')", (period_start, period_end))

    nodes = _partner_nodes(conn)
    house = house_partner_id(conn)
    contracts = _Contracts(conn)

    # 이미 원장에 실린 금액(전환 × 파트너)
    booked: dict[int, dict[int, Decimal]] = {}
    for r in conn.execute(
            "SELECT l.ref_id, s.partner_id, sum(l.amount_krw) amt "
            "FROM core.settlement_lines l JOIN core.settlements s ON s.id=l.settlement_id "
            "WHERE s.status<>'void' AND l.ref_id IS NOT NULL "
            "AND l.kind IN ('attribution','override','reversal') "
            "GROUP BY 1,2 HAVING sum(l.amount_krw)<>0").fetchall():
        booked.setdefault(r["ref_id"], {})[r["partner_id"]] = Decimal(str(r["amt"]))

    # 실려야 하는 금액. 회원 코드로 나간 판매(direct)는 네트워크가 회원에게 직접 주므로 제외.
    wanted: dict[int, list[dict]] = {}
    for r in conn.execute(
            "SELECT c.id, c.occurred_at::date AS day, c.network_id, o.offer_type, "
            "       o.raw_category, COALESCE(a.partner_id, %s) partner_id, sum(a.credited_krw) gross "
            "FROM core.conversions c JOIN core.attributions a ON a.conversion_id=c.id AND a.model=%s "
            "LEFT JOIN core.offers o ON o.id=c.offer_id "
            "WHERE c.status IN ('approved','paid') AND c.payout_mode='consigned' "
            "AND c.occurred_at::date <= %s GROUP BY 1,2,3,4,5,6 HAVING sum(a.credited_krw)>0",
            (house, model, period_end)).fetchall():
        wanted.setdefault(r["id"], []).append(dict(r))

    lines: dict[int, list[tuple]] = {}     # partner → [(kind, amount, ref, source, memo)]
    total_gross = _ZERO
    for cid in sorted(set(booked) | set(wanted)):
        was = sum(booked.get(cid, {}).values(), _ZERO)
        now_ = sum((Decimal(str(w["gross"])).quantize(QUANT) for w in wanted.get(cid, [])), _ZERO)
        if was == now_:
            continue
        for pid, amt in booked.get(cid, {}).items():
            lines.setdefault(pid, []).append(("reversal", -amt, cid, None, "반품·정정 환수"))
        total_gross += now_ - was
        for w in wanted.get(cid, []):
            gross = Decimal(str(w["gross"])).quantize(QUANT)
            contract = contracts.get(w["partner_id"], w["day"], network_id=w["network_id"],
                                     category=w["raw_category"], offer_type=w["offer_type"])
            if w["partner_id"] == house:
                lines.setdefault(house, []).append(("attribution", gross, cid, None, None))
                continue
            for ln in split_commission(gross, contract=contract, nodes=nodes,
                                       house_partner_id=house).lines:
                if ln.amount:
                    lines.setdefault(ln.partner_id, []).append(
                        ("override" if ln.kind == "override" else "attribution", ln.amount, cid,
                         w["partner_id"] if ln.partner_id != w["partner_id"] else None, None))

    # 기한이 된 보류금과 지난 이월금
    matured = _group(conn.execute(
        "SELECT id, partner_id, holdback_krw amt FROM core.settlements "
        "WHERE status IN ('confirmed','paid') AND holdback_krw>0 AND holdback_released_in IS NULL "
        "AND holdback_release_on <= %s", (period_end,)).fetchall())
    carried_in = _group(conn.execute(
        "SELECT id, partner_id, carried_krw amt FROM core.settlements "
        "WHERE status IN ('confirmed','paid') AND carried_krw<>0 AND carried_into IS NULL "
        "AND period_end < %s", (period_end,)).fetchall())

    created = 0
    payable_total = _ZERO
    for pid in sorted(set(lines) | set(matured)):
        mine = lines.get(pid, [])
        share = sum((a for k, a, *_ in mine if k == "attribution"), _ZERO)
        override = sum((a for k, a, *_ in mine if k == "override"), _ZERO)
        reversal = sum((a for k, a, *_ in mine if k == "reversal"), _ZERO)
        contract = contracts.get(pid, period_end)
        earned = share + override + reversal
        hold = _ZERO
        if pid != house and earned > 0:
            _, hold = apply_holdback(earned, contract)
        released = sum((x["amt"] for x in matured.get(pid, [])), _ZERO)
        brought = sum((x["amt"] for x in carried_in.get(pid, [])), _ZERO)
        payable = earned - hold + released + brought
        carried, memo = _ZERO, None
        if pid != house:
            if contracts.partner(pid)[1] != "active":
                carried, payable, memo = payable, _ZERO, "활동 정지 중 — 지급 보류"
            elif payable < 0:
                carried, payable, memo = payable, _ZERO, "환수액이 더 커서 다음 정산에서 차감"
            elif payable < contract.min_payout_krw:
                carried, payable = payable, _ZERO
                memo = f"최소 지급액 {contract.min_payout_krw:,.0f}원 미만 — 이월"
        sid = conn.execute(
            "INSERT INTO core.settlements (partner_id, period_start, period_end, gross_krw, "
            "share_krw, override_krw, holdback_krw, adjust_krw, carried_krw, payable_krw, "
            "holdback_release_on, status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'draft') "
            "RETURNING id",
            (pid, period_start, period_end, earned, share, override, hold,
             reversal + released + brought, carried, payable,
             period_end + timedelta(days=contract.holdback_days) if hold else None)).fetchone()["id"]
        out = list(mine)
        if hold:
            out.append(("holdback", -hold, None, None, f"{contract.holdback_days}일 보류(반품 대비)"))
        out += [("holdback_release", x["amt"], None, None, f"정산 {x['id']}번 보류 해제")
                for x in matured.get(pid, [])]
        out += [("adjust", x["amt"], None, None, f"정산 {x['id']}번 이월")
                for x in carried_in.get(pid, [])]
        if carried:
            out.append(("adjust", -carried, None, None, memo))
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO core.settlement_lines (settlement_id, kind, amount_krw, ref_id, "
                "source_partner_id, memo) VALUES (%s,%s,%s,%s,%s,%s)",
                [(sid, k, a, ref, src, m) for k, a, ref, src, m in out])
        conn.execute("UPDATE core.settlements SET holdback_released_in=%s WHERE id=ANY(%s)",
                     (sid, [x["id"] for x in matured.get(pid, [])]))
        conn.execute("UPDATE core.settlements SET carried_into=%s WHERE id=ANY(%s)",
                     (sid, [x["id"] for x in carried_in.get(pid, [])]))
        created += 1
        if pid != house:
            payable_total += payable

    log.info("growth.settlement_built", period=f"{period_start}~{period_end}",
             partners=created, gross=str(total_gross), payable=str(payable_total))
    return {"partners": created, "gross_krw": total_gross, "payable_krw": payable_total,
            "period": f"{period_start}~{period_end}"}


def _group(rows: Sequence[dict]) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {}
    for r in rows:
        out.setdefault(r["partner_id"], []).append({"id": r["id"], "amt": Decimal(str(r["amt"]))})
    return out


def transition_settlement(conn: Connection, settlement_id: int, action: str, *,
                          payment_ref: str | None = None) -> dict:
    """초안 → 확정 → 지급완료. 확정 뒤에는 금액이 바뀌지 않는다.

    confirm : 해결 안 된 심각한 부정 신호가 있으면 막는다.
    pay     : 실제 송금은 사람이 하고, 여기에는 송금 번호를 기록한다.
    void    : 지급 전이고 뒤 정산이 이 정산의 이월·보류를 쓰지 않았을 때만.
    """
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (_SETTLE_LOCK,))
    st = conn.execute("SELECT * FROM core.settlements WHERE id=%s FOR UPDATE",
                      (settlement_id,)).fetchone()
    if st is None:
        raise SettlementError("정산을 찾을 수 없습니다")
    if action == "confirm":
        if st["status"] != "draft":
            raise SettlementError("초안만 확정할 수 있습니다")
        risky = conn.execute(
            "SELECT count(*) n FROM core.fraud_signals WHERE partner_id=%s AND severity='critical' "
            "AND resolved_at IS NULL", (st["partner_id"],)).fetchone()["n"]
        if risky:
            raise SettlementError("확인하지 않은 부정 의심 신호가 있어 확정할 수 없습니다")
        conn.execute("UPDATE core.settlements SET status='confirmed', confirmed_at=now() WHERE id=%s",
                     (settlement_id,))
    elif action == "pay":
        if st["status"] != "confirmed":
            raise SettlementError("확정된 정산만 지급 처리할 수 있습니다")
        if st["payable_krw"] > 0 and not (payment_ref or "").strip():
            raise SettlementError("송금 번호를 적어 주세요")
        conn.execute("UPDATE core.settlements SET status='paid', paid_at=now(), payment_ref=%s "
                     "WHERE id=%s", (payment_ref, settlement_id))
    elif action == "void":
        if st["status"] not in ("draft", "confirmed"):
            raise SettlementError("이미 지급했거나 취소한 정산입니다")
        if st["carried_into"] or st["holdback_released_in"]:
            raise SettlementError("뒤 정산이 이 정산의 이월·보류금을 이미 사용했습니다")
        conn.execute("UPDATE core.settlements SET status='void' WHERE id=%s", (settlement_id,))
        conn.execute("UPDATE core.settlements SET carried_into=NULL WHERE carried_into=%s",
                     (settlement_id,))
        conn.execute("UPDATE core.settlements SET holdback_released_in=NULL "
                     "WHERE holdback_released_in=%s", (settlement_id,))
    else:
        raise SettlementError("알 수 없는 처리입니다")
    row = conn.execute("SELECT * FROM core.settlements WHERE id=%s", (settlement_id,)).fetchone()
    return dict(row)


METRIC_DAYS = 35   # 승인·반려가 며칠 뒤에 오므로 최근 구간을 매번 다시 센다


def pipeline(conn_factory, *, day: date | None = None, model: str = DEFAULT_MODEL) -> dict:
    """일일 운영 파이프라인 — 환산 → 귀속 → 집계 → 스코어 → 부정탐지 순으로 실행."""
    out: dict = {}
    with conn_factory() as conn:
        out["fx_filled"] = cvs.backfill_krw(conn)
    with conn_factory() as conn:
        out["attribution"] = run_attribution(conn, model=model, limit=5000)
    today = datetime.now(UTC).date()
    days = [day] if day else [today - timedelta(days=i) for i in range(METRIC_DAYS, -1, -1)]
    with conn_factory() as conn:
        out["metrics"] = sum(refresh_metrics(conn, day=d, model=model) for d in days)
    with conn_factory() as conn:
        out["scored"] = rescore_partners(conn)
    with conn_factory() as conn:
        out["fraud_signals"] = run_fraud_scan(conn)
    return out


def partner_tree(conn: Connection, root_id: int | None = None) -> Sequence[dict]:
    """파트너 트리 조회(물질화 경로 기반, 단일 쿼리)."""
    if root_id:
        row = conn.execute("SELECT path FROM core.partners WHERE id=%s", (root_id,)).fetchone()
        if not row:
            return []
        return conn.execute(
            "SELECT p.id, p.parent_id, p.depth, p.kind, p.display_name, p.tier, p.status, "
            "       ip.composite_score, ip.fraud_score "
            "FROM core.partners p LEFT JOIN core.influencer_profiles ip ON ip.partner_id=p.id "
            "WHERE p.path LIKE %s ORDER BY p.path", (row["path"] + "%",)).fetchall()
    return conn.execute(
        "SELECT p.id, p.parent_id, p.depth, p.kind, p.display_name, p.tier, p.status, "
        "       ip.composite_score, ip.fraud_score "
        "FROM core.partners p LEFT JOIN core.influencer_profiles ip ON ip.partner_id=p.id "
        "ORDER BY p.path").fetchall()
