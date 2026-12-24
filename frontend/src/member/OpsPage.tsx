import { useEffect, useState } from "react";
import { api, type OpsOrder, type OpsSummary } from "../api";
import { Mark } from "../Logo";

const n = (x: number) => x.toLocaleString("ko-KR");
const when = (s: string | null) => (s ? new Date(s).toLocaleString("ko-KR", { month: "long", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "아직 없음");
const STATE: Record<string, string> = { success: "정상", partial: "일부 실패", failed: "실패", running: "실행 중", pending: "입금 대기", paid: "완료", canceled: "취소" };
const SIGNAL: Record<string, string> = { click_burst: "짧은 시간에 클릭 몰림", ip_concentration: "한 곳에서 온 클릭", low_entropy: "클릭 양상이 부자연스러움", cvr_outlier: "전환율 이상", bot_ratio: "로봇 비율 높음" };

/** 운영 — 입금 확인, 매일 수집 결과, 부정 의심 신호. 운영자로 지정된 회원만 열린다. */
export function OpsPage() {
  const [s, setS] = useState<OpsSummary | null>(null), [orders, setOrders] = useState<OpsOrder[]>([]), [err, setErr] = useState("");
  const [ref, setRef] = useState<Record<number, string>>({}), [busy, setBusy] = useState(false);
  const load = () => Promise.all([api.ops().then(setS), api.opsOrders().then(setOrders)]).catch((e: Error) => setErr(e.message));
  useEffect(() => { document.title = "운영 · TBURN.CLICK"; load(); }, []);
  const act = async (f: () => Promise<unknown>) => {
    setBusy(true); setErr("");
    try { await f(); await load(); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  const waiting = orders.filter((o) => o.status === "pending"), run = s?.runs[0];
  return (
    <div className="dash">
      <header className="dash-top"><a className="ld-brand" href="/"><Mark size={26} />TBURN.CLICK</a><span className="ex-title">운영</span>
        <div className="dash-me"><a className="ops-link" href="/explore">상품 분석 도구</a><a className="ops-link" href="/">내 광고 페이지로</a></div></header>
      <div className="wrap">
        {err && <div className="note note-bad" role="alert"><span>{err}</span></div>}
        <section className="dash-sec">
          <div className="dash-sechead"><h2>입금 확인</h2><p>확인을 누르면 그 자리에서 등급이 열리고 포인트가 지급됩니다.</p></div>
          {waiting.length ? <ul className="ops-orders">{waiting.map((o) => (
            <li key={o.id}>
              <div><b>{o.member}</b> <span>{o.email}</span><p>{o.plan_name} ${n(o.amount_usd)}, {when(o.created_at)} 신청</p></div>
              <input aria-label="입금 확인 메모" placeholder="입금자명이나 거래번호" value={ref[o.id] ?? ""} onChange={(e) => setRef({ ...ref, [o.id]: e.target.value })} />
              <button className="btn btn-ink" disabled={busy} onClick={() => act(() => api.opsConfirm(o.id, ref[o.id] ?? ""))}>입금 확인</button>
              <button className="btn btn-line" disabled={busy} onClick={() => act(() => api.opsCancel(o.id))}>신청 취소</button>
            </li>))}</ul> : <p className="ops-none">기다리는 신청이 없습니다.</p>}
          {s && <p>회원 {n(s.members.total)}명 가운데 {n(s.members.paid)}명이 구독 중입니다.</p>}
        </section>

        <section className="dash-sec">
          <div className="dash-sechead"><h2>매일 수집</h2><p>{run ? `마지막 실행 ${when(run.started_at)}, ${STATE[run.status] ?? run.status}` : "아직 실행한 적이 없습니다."}</p></div>
          {run && <table className="ops-table"><thead><tr><th>단계</th><th>결과</th><th className="num">걸린 시간</th></tr></thead>
            <tbody>{run.steps.map((x) => <tr key={x.name} className={x.ok ? "" : "ops-bad"}><td>{x.name}</td><td>{x.ok ? brief(x.result) : x.error}</td><td className="num">{x.sec < 60 ? `${x.sec}초` : `${Math.round(x.sec / 60)}분`}</td></tr>)}</tbody></table>}
          {s && <table className="ops-table"><thead><tr><th>공급원</th><th className="num">진열 중</th><th className="num">중복 숨김</th><th className="num">기한 지남</th><th className="num">안 보임</th><th>마지막 확인</th></tr></thead>
            <tbody>{s.products.map((p) => <tr key={p.code}><td>{p.name}{p.is_example && <small> 체험 화면에만</small>}</td><td className="num">{n(p.active)}</td><td className="num">{n(p.duplicate)}</td><td className="num">{n(p.expired)}</td><td className="num">{n(p.stale)}</td><td>{when(p.last_seen_at)}</td></tr>)}</tbody></table>}
        </section>

        {s && <section className="dash-sec">
          <div className="dash-sechead"><h2>최근 30일 클릭</h2></div>
          <dl className="perf-nums">
            <div><dt>전체</dt><dd>{n(s.clicks.total)}</dd></div><div><dt>회원 코드로</dt><dd>{n(s.clicks.direct)}</dd></div>
            <div><dt>본사 코드로</dt><dd>{n(s.clicks.consigned)}</dd></div><div><dt>코드 없이</dt><dd>{n(s.clicks.none)}</dd></div>
          </dl>
          {s.clicks.none > 0 && <p>코드 없이 나간 클릭은 팔려도 누구에게도 수수료가 생기지 않습니다. 해당 네트워크의 코드를 등록하면 줄어듭니다.</p>}
        </section>}

        {!!s?.signals.length && <section className="dash-sec">
          <div className="dash-sechead"><h2>부정 의심 신호</h2><p>심각 신호가 남아 있으면 그 파트너의 정산은 확정되지 않습니다.</p></div>
          <ul className="ops-orders">{s.signals.map((f) => <li key={f.id}><div><b>{f.partner}</b><p>{SIGNAL[f.kind] ?? f.kind}{f.severity === "critical" ? " (심각)" : ""}, {when(f.detected_at)}</p></div>
            <button className="btn btn-line" disabled={busy} onClick={() => act(() => api.opsResolve(f.id))}>확인함</button></li>)}</ul>
        </section>}
      </div>
    </div>
  );
}

const WORD: Record<string, string> = { fetched: "받음", new: "새 상품", changed: "바뀜", checked: "조회", still_sold: "판매 중", expired: "기한 지남", duplicate: "중복 숨김", pairs: "환율", repriced: "가격 환산", scored: "점수", classified: "분류", events: "변동", linked: "묶음", created: "새 묶음", sessions_removed: "만료 로그인", skipped: "건너뜀" };
function brief(r?: Record<string, unknown>): string {
  return Object.entries(r ?? {}).filter(([k, v]) => WORD[k] && (typeof v === "number" || typeof v === "string")).map(([k, v]) => `${WORD[k]} ${typeof v === "number" ? n(v) : v}`).join(", ");
}
