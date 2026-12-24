-- 0025 핵심 무결성 — 상품 수명주기·중복 정리·주문/구독·세션·클릭 귀속·정산 불변성
-- 여러 번 실행해도 안전하다(운영 서버는 psql 로 직접 적용한다).

-- ── 1. 상품 수명주기 ─────────────────────────────────────────
ALTER TABLE core.offers ADD COLUMN IF NOT EXISTS last_seen_at    TIMESTAMPTZ;
ALTER TABLE core.offers ADD COLUMN IF NOT EXISTS inactive_reason TEXT;
UPDATE core.offers SET last_seen_at = fetched_at WHERE last_seen_at IS NULL;
ALTER TABLE core.offers ALTER COLUMN last_seen_at SET DEFAULT now();
UPDATE core.offers SET inactive_reason = 'manual' WHERE NOT is_active AND inactive_reason IS NULL;
ALTER TABLE core.offers DROP CONSTRAINT IF EXISTS offers_inactive_reason_check;
ALTER TABLE core.offers ADD CONSTRAINT offers_inactive_reason_check CHECK (
    (is_active AND inactive_reason IS NULL)
    OR (NOT is_active AND inactive_reason IN ('duplicate','stale','expired','manual')));
CREATE INDEX IF NOT EXISTS idx_offers_seen ON core.offers (network_id, last_seen_at);
CREATE INDEX IF NOT EXISTS idx_offers_created ON core.offers (created_at DESC) WHERE is_active;

-- 스크립트로만 등록되던 수집원을 정식 등록(새로 설치해도 빠지지 않게)
INSERT INTO core.networks (code, display_name, data_source, adapter, tracking_param) VALUES
    ('apple_media',   'Apple 미디어(iTunes)', 'official_api', 'itunes',        'at'),
    ('travelpayouts', 'Travelpayouts',        'official_api', 'travelpayouts', 'marker')
ON CONFLICT (code) DO NOTHING;

-- 예시 데이터 공급원(실제로 살 수 없는 연습용 상품) 표시
ALTER TABLE core.networks ADD COLUMN IF NOT EXISTS is_example BOOLEAN NOT NULL DEFAULT FALSE;
UPDATE core.networks SET is_example = TRUE, display_name = '예시 상품' WHERE code = 'opendata';

-- 스토어 접미사(-KR) 정리: 한국 스토어는 접미사 없는 번호가 원본이다.
UPDATE core.offers k SET external_product_id = left(k.external_product_id, -3)
  FROM core.networks n
 WHERE n.id = k.network_id AND n.code = 'apple_media' AND k.external_product_id ~ '^[0-9]+-KR$'
   AND NOT EXISTS (SELECT 1 FROM core.offers b WHERE b.network_id = k.network_id
                    AND b.external_product_id = left(k.external_product_id, -3));
-- 같은 앱·콘텐츠가 여러 나라 스토어로 들어온 것은 한 건만 노출(한국 > 미국 > 일본). 삭제하지 않는다.
WITH ranked AS (
    SELECT o.id, row_number() OVER (
               PARTITION BY o.network_id, split_part(o.external_product_id, '-', 1)
               ORDER BY CASE split_part(o.external_product_id, '-', 2)
                          WHEN '' THEN 0 WHEN 'US' THEN 1 WHEN 'JP' THEN 2 ELSE 3 END, o.id) AS rn
      FROM core.offers o JOIN core.networks n ON n.id = o.network_id
     WHERE n.code = 'apple_media' AND o.is_active)
UPDATE core.offers o SET is_active = FALSE, inactive_reason = 'duplicate', delisted_at = now()
  FROM ranked r WHERE r.id = o.id AND r.rn > 1;
-- 출발일이 지난 항공권
-- 성인 분류는 어떤 가게에도 걸지 않는다(광고 정책)
UPDATE core.offers SET is_active = FALSE, inactive_reason = 'manual', delisted_at = now()
WHERE is_active AND lower(raw_category) IN ('erotica','성인','에로티카','官能','官能小説','アダルト');

UPDATE core.offers o SET is_active = FALSE, inactive_reason = 'expired', delisted_at = now()
  FROM core.networks n
 WHERE n.id = o.network_id AND n.code = 'travelpayouts' AND o.is_active
   AND left(o.native_metric_json->>'departure_at', 10) ~ '^\d{4}-\d{2}-\d{2}$'
   AND left(o.native_metric_json->>'departure_at', 10)::date < CURRENT_DATE;

ALTER TABLE core.ingestion_jobs ADD COLUMN IF NOT EXISTS rows_fetched INTEGER NOT NULL DEFAULT 0;
CREATE INDEX IF NOT EXISTS idx_jobs_network ON core.ingestion_jobs (network_code, finished_at DESC);

-- 정기 작업 실행 기록(관리 화면·감시용)
CREATE TABLE IF NOT EXISTS core.job_runs (
    id          BIGSERIAL PRIMARY KEY,
    job         TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running','success','partial','failed')),
    started_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    steps       JSONB NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS idx_job_runs ON core.job_runs (job, started_at DESC);

-- ── 2. 운영자·세션 ───────────────────────────────────────────
ALTER TABLE core.tenants ADD COLUMN IF NOT EXISTS is_operator BOOLEAN NOT NULL DEFAULT FALSE;
UPDATE core.tenants t SET is_operator = TRUE
 WHERE EXISTS (SELECT 1 FROM core.api_keys k WHERE k.tenant_id = t.id AND k.is_active
                AND 'admin' = ANY (k.scopes));
UPDATE core.api_keys SET expires_at = now() + interval '30 days'
 WHERE label = 'session' AND expires_at IS NULL;
-- 이메일은 소문자로 통일(대소문자만 다른 계정이 이미 있으면 건드리지 않는다)
UPDATE core.users u SET email = lower(btrim(u.email))
 WHERE u.email <> lower(btrim(u.email))
   AND NOT EXISTS (SELECT 1 FROM core.users x WHERE x.id <> u.id AND lower(btrim(x.email)) = lower(btrim(u.email)));
CREATE TABLE IF NOT EXISTS core.auth_failures (
    id     BIGSERIAL PRIMARY KEY,
    bucket TEXT NOT NULL,
    at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_auth_failures ON core.auth_failures (bucket, at DESC);
CREATE TABLE IF NOT EXISTS core.audit_log (
    id        BIGSERIAL PRIMARY KEY,
    at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    actor     TEXT NOT NULL,
    action    TEXT NOT NULL,
    target    TEXT,
    detail    JSONB NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_audit_at ON core.audit_log (at DESC);

-- ── 3. 주문·구독·포인트 ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS core.plan_orders (
    id           BIGSERIAL PRIMARY KEY,
    tenant_id    BIGINT NOT NULL REFERENCES core.tenants(id),
    plan_code    TEXT NOT NULL REFERENCES core.plans(code),
    amount_usd   NUMERIC(10,2) NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','paid','canceled')),
    provider     TEXT NOT NULL DEFAULT 'manual',
    external_ref TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    paid_at      TIMESTAMPTZ,
    confirmed_by TEXT,
    period_end   TIMESTAMPTZ
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_plan_order_pending ON core.plan_orders (tenant_id) WHERE status = 'pending';
CREATE UNIQUE INDEX IF NOT EXISTS uq_plan_order_ext ON core.plan_orders (provider, external_ref) WHERE external_ref IS NOT NULL;
-- 회원당 유효 구독은 하나. 겹친 과거 행은 최신만 남기고 해지 처리한다.
UPDATE core.subscriptions s SET status = 'canceled'
 WHERE s.status IN ('active','trialing')
   AND EXISTS (SELECT 1 FROM core.subscriptions n WHERE n.tenant_id = s.tenant_id AND n.id > s.id
                AND n.status IN ('active','trialing'));
CREATE UNIQUE INDEX IF NOT EXISTS uq_subs_live ON core.subscriptions (tenant_id) WHERE status IN ('active','trialing');
-- 같은 주문으로 포인트가 두 번 지급되지 않는다
CREATE UNIQUE INDEX IF NOT EXISTS uq_ledger_order ON core.point_ledger (tenant_id, reason, ref) WHERE ref LIKE 'order:%';
UPDATE core.point_ledger SET ref = NULL WHERE reason = 'referral_bonus' AND ref LIKE '%@%';

-- ── 4. 클릭 귀속 ─────────────────────────────────────────────
-- payout_mode: direct=회원 코드(네트워크가 회원에게 직접 지급, 우리는 정산하지 않음)
--              consigned=플랫폼 코드(위탁 정산 대상)  none=귀속 코드 없음
ALTER TABLE core.touchpoints ADD COLUMN IF NOT EXISTS payout_mode TEXT;
CREATE INDEX IF NOT EXISTS idx_tp_site ON core.touchpoints (site_id, occurred_at DESC) WHERE site_id IS NOT NULL;

-- ── 5. 전환·정산 ─────────────────────────────────────────────
ALTER TABLE core.postback_log DROP CONSTRAINT IF EXISTS postback_log_outcome_check;
ALTER TABLE core.postback_log ADD CONSTRAINT postback_log_outcome_check CHECK (outcome IN
    ('accepted','updated','duplicate','bad_signature','unknown_network','unmatched_click',
     'invalid_payload','ip_rejected','stale'));
ALTER TABLE core.conversions ADD COLUMN IF NOT EXISTS payout_mode TEXT NOT NULL DEFAULT 'consigned';
CREATE INDEX IF NOT EXISTS idx_cv_order_ref ON core.conversions (network_id, order_ref) WHERE order_ref IS NOT NULL;
-- 원장 줄은 전환 단위(ref_id = conversion_id)로 남긴다. 이중 지급·환수 판단의 유일한 근거다.
ALTER TABLE core.settlement_lines DROP CONSTRAINT IF EXISTS settlement_lines_kind_check;
ALTER TABLE core.settlement_lines ADD CONSTRAINT settlement_lines_kind_check CHECK (kind IN
    ('attribution','override','reversal','holdback','holdback_release','adjust'));
ALTER TABLE core.settlements ADD COLUMN IF NOT EXISTS carried_krw          NUMERIC(18,4) NOT NULL DEFAULT 0;
ALTER TABLE core.settlements ADD COLUMN IF NOT EXISTS carried_into         BIGINT REFERENCES core.settlements(id) ON DELETE SET NULL;
ALTER TABLE core.settlements ADD COLUMN IF NOT EXISTS holdback_release_on  DATE;
ALTER TABLE core.settlements ADD COLUMN IF NOT EXISTS holdback_released_in BIGINT REFERENCES core.settlements(id) ON DELETE SET NULL;
ALTER TABLE core.settlements ADD COLUMN IF NOT EXISTS confirmed_at         TIMESTAMPTZ;
ALTER TABLE core.settlements ADD COLUMN IF NOT EXISTS payment_ref          TEXT;
CREATE INDEX IF NOT EXISTS idx_sline_ref ON core.settlement_lines (ref_id) WHERE ref_id IS NOT NULL;
