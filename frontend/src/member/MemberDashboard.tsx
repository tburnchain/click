import { useEffect, useRef, useState } from "react";
import { clearToken, memberApi, type AffiliateAccount, type Builder, type Connectable, type Me, type MemberSite, type Performance, type ProductSet } from "../auth";
import { clearBasket, getBasket, type BasketItem } from "../basket";
import { SignupGuide } from "../components/SignupGuide";
import { onImgError, thumb } from "../img";
import { Mark } from "../Logo";
import { Plans } from "./Plans";
import { SiteEditor } from "./SiteEditor";
import { SiteExport } from "./SiteExport";
import { clearDraft, readDraft } from "./draft";
import { kindOf } from "./kinds";

const go = (id: string) => document.getElementById(id)?.scrollIntoView({
  behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start",
});
const why = (e: unknown) => String(e instanceof Error ? e.message : e);
type Note = { text: string; bad?: boolean; href?: string };

type Plan0 = { title: string; filter: Record<string, unknown>; color: string; usedBasket: boolean };

/** 가게 이름과 진열을 정하고 세우는 창. 체험하던 내용이 있으면 채워 둔다. */
function BuildDialog({ b, points, basket, onClose, onBuild, onPlans }: {
  b: Builder; points: number; basket: BasketItem[]; onClose: () => void; onBuild: (p: Plan0) => Promise<void>; onPlans: () => void;
}) {
  const dlg = useRef<HTMLDialogElement>(null), k = kindOf(b.kind), d = useRef(readDraft()).current;
  const [title, setTitle] = useState(d.title ?? ""), [busy, setBusy] = useState(false);
  const [sets, setSets] = useState<ProductSet[]>([]), [set, setSet] = useState(basket.length ? "basket" : d.set ?? "");
  const lack = b.point_cost - points;
  useEffect(() => { const x = dlg.current; if (x && !x.open) x.showModal(); }, []);
  useEffect(() => { memberApi.preview(b.kind).then((r) => { const real = (r.product_sets ?? []).filter((x) => x.filter); setSets(real); setSet((v) => (v === "basket" || v === "all" || real.some((x) => x.key === v) ? v : real[0]?.key ?? "all")); }).catch(() => {}); }, [b.kind]);
  const pick = set;
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (lack > 0) { onPlans(); return; }
    setBusy(true);
    await onBuild({ title: title.trim(), color: d.color ?? "", usedBasket: pick === "basket",
      filter: pick === "basket" ? { offer_ids: basket.map((i) => i.id) } : sets.find((x) => x.key === pick)?.filter ?? {} });
    setBusy(false);
  };
  return (
    <dialog className="auth" ref={dlg} onClose={onClose} onClick={(e) => e.target === dlg.current && onClose()} aria-labelledby="build-title">
      <div className="auth-side" style={{ background: k.ground }} aria-hidden="true"><img src={k.img} alt="" /></div>
      <form onSubmit={submit}>
        <button type="button" className="auth-x" onClick={onClose} aria-label="닫기">×</button>
        <h2 id="build-title">{k.label} 페이지 생성</h2>
        <p>{k.line}. 이름과 진열은 나중에 바꿀 수 있습니다.</p>
        <label>페이지 이름<input required autoFocus maxLength={60} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="예: 민지네 주방용품" /></label>
        <label>진열할 상품<select value={pick} onChange={(e) => setSet(e.target.value)}>
          <option value="all">나라와 종류를 가리지 않고 전부</option>
          {basket.length > 0 && <option value="basket">담아 둔 상품 {basket.length}개</option>}
          {sets.map((x) => <option key={x.key} value={x.key}>{x.label} {x.count.toLocaleString("ko-KR")}개</option>)}
        </select></label>
        <dl className="build-sum">
          <div><dt>사용 포인트</dt><dd>{b.point_cost.toLocaleString("ko-KR")}</dd></div>
          <div><dt>{lack > 0 ? "모자란 포인트" : "남는 포인트"}</dt><dd>{Math.abs(lack).toLocaleString("ko-KR")}</dd></div>
        </dl>
        <button className="btn btn-ink" disabled={busy || (lack <= 0 && !title.trim())}>{busy ? "생성 중…" : lack > 0 ? "구독하고 포인트 받기" : "페이지 생성"}</button>
      </form>
    </dialog>
  );
}

/** 최근 30일 실적과, 네트워크마다 수수료가 어디로 가는지. */
function Results({ p, onConnect }: { p: Performance; onConnect: (code: string) => void }) {
  const max = Math.max(1, ...p.daily.map((d) => d.clicks)), by = new Map(p.daily.map((d) => [d.day, d.clicks]));
  const days = Array.from({ length: p.days }, (_, i) => new Date(Date.now() - (p.days - 1 - i) * 864e5).toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" }));
  const MODE = { direct: "내 코드로 나감", consigned: "본사 코드로 나감", none: "코드 없음" };
  return (
    <section className="dash-sec" id="perf">
      <div className="dash-sechead"><h2>최근 30일 실적</h2></div>
      <div className="perf">
        <div>
          <dl className="perf-nums"><div><dt>판매처로 보낸 클릭</dt><dd>{p.clicks.toLocaleString("ko-KR")}</dd></div><div><dt>확인 중인 판매</dt><dd>{p.conversions.pending}</dd></div><div><dt>확정된 판매</dt><dd>{p.conversions.approved}</dd></div></dl>
          <div className="perf-days" role="img" aria-label={`최근 30일 날짜별 클릭, 하루 최대 ${max}번`}>{days.map((d) => <i key={d} title={`${d} ${by.get(d) ?? 0}번`} style={{ height: `${((by.get(d) ?? 0) / max) * 100}%` }} />)}</div>
          <p>내 코드로 나간 판매는 네트워크 화면에서 확인하세요. 수수료도 그쪽에서 바로 지급합니다.</p>
        </div>
        <ul className="perf-nets">{p.networks.map((x) => (
          <li key={x.network_code} className={`m-${x.mode}`}><div><b>{x.name}</b><span>상품 {x.products.toLocaleString("ko-KR")}개, 클릭 {x.clicks.toLocaleString("ko-KR")}번</span></div>
            {x.mode === "direct" ? <em>{MODE.direct}</em> : <button onClick={() => onConnect(x.network_code)}><em>{MODE[x.mode]}</em>내 코드 연결</button>}</li>))}</ul>
      </div>
      {p.settlements.length > 0 && <table className="ops-table"><thead><tr><th>정산 기간</th><th className="num">내 몫</th><th className="num">지급액</th><th>상태</th></tr></thead><tbody>{p.settlements.map((x) => <tr key={x.period_start}><td>{x.period_start} ~ {x.period_end}</td><td className="num">{Math.round(x.share_krw).toLocaleString("ko-KR")}원</td><td className="num">{Math.round(x.payable_krw).toLocaleString("ko-KR")}원</td><td>{({ draft: "계산 중", confirmed: "지급 예정", paid: "지급 완료" } as Record<string, string>)[x.status] ?? x.status}</td></tr>)}</tbody></table>}
    </section>
  );
}

function PasswordForm({ onDone }: { onDone: (n: Note) => void }) {
  const [cur, setCur] = useState(""), [next, setNext] = useState("");
  return (
    <form className="code-form" onSubmit={async (e) => {
      e.preventDefault();
      try { await memberApi.changePassword({ current: cur, new: next }); setCur(""); setNext(""); onDone({ text: "비밀번호를 바꿨습니다. 다른 기기는 모두 로그아웃됩니다." }); }
      catch (x) { onDone({ text: `비밀번호를 바꾸지 못했습니다. ${why(x)}`, bad: true }); }
    }}>
      <label>지금 비밀번호<input type="password" required value={cur} onChange={(e) => setCur(e.target.value)} autoComplete="current-password" /></label>
      <label>새 비밀번호 (8자 이상)<input type="password" required minLength={8} value={next} onChange={(e) => setNext(e.target.value)} autoComplete="new-password" /></label>
      <button className="btn btn-line">바꾸기</button>
    </form>
  );
}

export function MemberDashboard({ onLogout }: { onLogout: () => void }) {
  const [me, setMe] = useState<Me | null>(null);
  const [builders, setBuilders] = useState<Builder[]>([]);
  const [accounts, setAccounts] = useState<AffiliateAccount[]>([]);
  const [sites, setSites] = useState<MemberSite[] | null>(null);
  const [note, setNote] = useState<Note | null>(null);
  const [nets, setNets] = useState<Connectable[]>([]), [affNet, setAffNet] = useState("");
  const [perf, setPerf] = useState<Performance | null>(null);
  const [affCode, setAffCode] = useState("");
  const [basket, setBasket] = useState<BasketItem[]>(getBasket());
  const [building, setBuilding] = useState<Builder | null>(null);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [exportingId, setExportingId] = useState<number | null>(null);
  const [guideOpen, setGuideOpen] = useState(false);

  const reload = () => {
    memberApi.me().then(setMe).catch(() => onLogout());
    memberApi.builders().then(setBuilders).catch(() => {});
    memberApi.affiliates().then(setAccounts).catch(() => {});
    memberApi.sites().then(setSites).catch(() => setSites([]));
    memberApi.performance().then(setPerf).catch(() => {});
  };
  useEffect(reload, []);
  useEffect(() => {
    memberApi.connectable().then((c) => { const ok = c.filter((x) => x.supported).sort((a, b) => b.products - a.products); setNets(ok); setAffNet((v) => v || ok[0]?.network_code || ""); }).catch(() => {});
  }, []);
  // 체험하다 "페이지 생성"을 누르고 온 경우: 그 가게 창을 바로 연다
  const wanted = useRef(new URLSearchParams(location.search).get("build"));
  useEffect(() => {
    const b = me && builders.find((x) => x.kind === wanted.current);
    if (!b) return;
    wanted.current = null; history.replaceState(null, "", "/"); setBuilding(b);
  }, [me, builders]);
  const net = nets.find((x) => x.network_code === affNet);

  const connect = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!net?.key) return;
    try {
      await memberApi.connectAffiliate({ network_code: net.network_code, tracking: { [net.key]: affCode.trim() } });
      setNote({ text: `${net.name} 코드를 연결했습니다. 지금부터 이 네트워크 상품은 내 코드로 나갑니다.` }); setAffCode(""); reload();
    } catch (x) { setNote({ text: `연결하지 못했습니다. ${why(x)}`, bad: true }); }
  };
  const disconnect = async (a: AffiliateAccount) => {
    try { await memberApi.disconnectAffiliate(a.id); setNote({ text: `${a.network_name} 코드를 뺐습니다.` }); reload(); }
    catch (x) { setNote({ text: `빼지 못했습니다. ${why(x)}`, bad: true }); }
  };
  const connectTo = (code: string) => { if (nets.some((x) => x.network_code === code)) setAffNet(code); go("code"); };

  const build = async (p: Plan0) => {
    const b = building!;
    try {
      const r = await memberApi.claim({ template_code: b.code, title: p.title, filter: p.filter, config: p.color ? { primary_color: p.color } : {} });
      if (p.usedBasket) { clearBasket(); setBasket([]); }
      clearDraft(); setBuilding(null);
      setNote({ text: `"${p.title}" 페이지를 만들었습니다. ${r.points_spent.toLocaleString("ko-KR")}포인트를 썼습니다.`, href: `/site/${encodeURIComponent(r.slug)}` });
      reload(); go("top");
    } catch (x) { setBuilding(null); setNote({ text: `페이지를 만들지 못했습니다. ${why(x)}`, bad: true }); }
  };

  const subscribe = async (code: string) => {
    try {
      const r = await memberApi.subscribe(code);
      setNote({ text: `${r.order.plan_name} 구독을 신청했습니다. 결제가 확인되면 등급과 포인트가 열립니다.` });
      reload(); go("top");
    } catch (x) { setNote({ text: `신청하지 못했습니다. ${why(x)}`, bad: true }); }
  };

  const cancelOrder = async (id: number) => {
    try { await memberApi.cancelOrder(id); setNote({ text: "구독 신청을 취소했습니다." }); reload(); }
    catch (x) { setNote({ text: `취소하지 못했습니다. ${why(x)}`, bad: true }); }
  };

  const copy = async (text: string, what: string) => {
    try { await navigator.clipboard.writeText(text); setNote({ text: `${what}를 복사했습니다.` }); }
    catch { setNote({ text: "복사하지 못했습니다. 주소를 직접 선택해 복사해 주세요.", bad: true }); }
  };

  const points = me?.points ?? 0;
  const list = sites ?? [];
  const refUrl = me?.referral_code ? `${location.origin}/?auth=signup&ref=${me.referral_code}` : "";
  const visits = list.reduce((n, s) => n + s.views, 0);
  const steps = [
    { done: accounts.length > 0, t: "제휴코드 연결", d: "수수료를 받을 내 코드를 등록합니다", id: "code" },
    { done: list.length > 0, t: "페이지 생성", d: "13가지 중 하나를 고릅니다", id: "build" },
    { done: visits > 0, t: "주소 알리기", d: "SNS나 블로그에 페이지 주소를 올립니다", id: "shops" },
  ];
  const next = steps.findIndex((s) => !s.done);

  return (
    <div className="dash" id="top">
      <header className="dash-top">
        <a className="ld-brand" href="/"><Mark size={26} />TBURN.CLICK</a>
        <nav aria-label="대시보드 메뉴"><a href="#shops">내 광고 페이지</a><a href="#build">페이지 생성</a><a href="#perf">실적</a><a href="#code">제휴코드</a><a href="#plans">구독</a>{me?.is_operator && <a href="/admin">운영</a>}</nav>
        <div className="dash-me">
          <span><b>{me ? points.toLocaleString("ko-KR") : "–"}</b> 포인트</span>
          <button onClick={() => { memberApi.logout().catch(() => {}).finally(() => { clearToken(); onLogout(); }); }}>로그아웃</button>
        </div>
      </header>

      <div className="wrap">
        {note && (
          <div className={`note ${note.bad ? "note-bad" : ""}`} role="status">
            <span>{note.text}</span>
            {note.href && <a href={note.href} target="_blank" rel="noreferrer">페이지 열어 보기</a>}
            <button onClick={() => setNote(null)} aria-label="알림 닫기">×</button>
          </div>
        )}

        <section className="dash-hi">
          <div>
            <h1>{me?.display_name ?? me?.email ?? ""}{me ? "님, " : ""}{next < 0 ? "페이지가 잘 운영되고 있습니다." : next === 0 ? "먼저 제휴코드를 연결하세요." : next === 1 ? "첫 페이지를 만들 차례입니다." : "이제 페이지 주소를 알려 보세요."}</h1>
            <ol>
              {steps.map((s, i) => (
                <li key={s.id} className={s.done ? "done" : i === next ? "now" : ""}>
                  <button onClick={() => go(s.id)}><i aria-hidden="true">{s.done ? "✓" : i + 1}</i><b>{s.t}</b><span>{s.done ? "완료" : s.d}</span></button>
                </li>
              ))}
            </ol>
          </div>
          <img src={kindOf(list[0]?.kind ?? "shopping").img} alt="" />
        </section>

        {me?.pending_order && (
          <section className="dash-basket">
            <p><b>{me.pending_order.plan_name} 구독 신청이 접수됐습니다</b>월 ${Number(me.pending_order.amount_usd).toLocaleString("en-US")}. {me.payment_guide || "운영자가 신청을 보고 결제 방법을 안내합니다."} 결제가 확인되면 포인트가 들어옵니다.</p>
            <button className="link" onClick={() => cancelOrder(me.pending_order!.id)}>신청 취소</button>
          </section>
        )}
        {basket.length > 0 && (
          <section className="dash-basket">
            <div className="dash-thumbs">{basket.slice(0, 5).map((i) => <img key={i.id} src={thumb(i.thumbnail_url)} onError={onImgError} alt="" />)}</div>
            <p><b>담아 둔 상품 {basket.length}개</b>페이지를 만들 때 이 상품들로 바로 진열할 수 있습니다.</p>
            <button className="btn btn-ink" onClick={() => go("build")}>페이지 고르기</button>
            <button className="link" onClick={() => { clearBasket(); setBasket([]); }}>모두 비우기</button>
          </section>
        )}

        <section className="dash-sec" id="shops">
          <div className="dash-sechead"><h2>내 광고 페이지</h2>{list.length > 0 && <p>{list.length}개 운영 중, 지금까지 {visits.toLocaleString("ko-KR")}번 방문했습니다.</p>}</div>
          {sites && list.length === 0 && (
            <div className="dash-empty"><p>아직 만든 페이지가 없습니다. 체험은 언제든 할 수 있습니다.</p><button className="btn btn-ink" onClick={() => go("build")}>첫 페이지 생성</button></div>
          )}
          <ul className="myshops">
            {list.map((s) => {
              const k = kindOf(s.kind), url = `/site/${encodeURIComponent(s.slug)}`;
              return (
                <li key={s.id}>
                  <div className="myshop-img" style={{ background: k.ground }}><img src={k.img} alt="" /></div>
                  <div className="myshop-body">
                    <h3><a href={url} target="_blank" rel="noreferrer">{s.title}</a></h3>
                    <p>{k.label}</p>
                    <dl><div><dt>방문</dt><dd>{s.views.toLocaleString("ko-KR")}</dd></div><div><dt>클릭</dt><dd>{s.clicks.toLocaleString("ko-KR")}</dd></div></dl>
                    <div className="myshop-act">
                      <button className="btn btn-line" onClick={() => setEditingId(s.id)}>꾸미기</button>
                      <button className="btn btn-line" onClick={() => copy(location.origin + url, "페이지 주소")}>주소 복사</button>
                      <button className="btn btn-line" onClick={() => setExportingId(s.id)}>코드 내려받기</button>
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        </section>

        {perf && list.length > 0 && <Results p={perf} onConnect={connectTo} />}

        <section className="dash-sec" id="build">
          <div className="dash-sechead"><h2>페이지 생성</h2><p>지금 {points.toLocaleString("ko-KR")}포인트가 있습니다.</p></div>
          <ul className="lots">
            {builders.map((b) => {
              const k = kindOf(b.kind), short = points < b.point_cost;
              return (
                <li key={b.id}>
                  <div className="lot-img" style={{ background: k.ground }}><img src={k.img} alt="" loading="lazy" /></div>
                  <div className="lot-name"><h3>{k.label}</h3><span>{b.point_cost}P</span></div>
                  <p>{k.line}</p>
                  <div className="lot-act">
                    <button className={`btn ${short ? "btn-line" : "btn-ink"}`} onClick={() => setBuilding(b)}>생성</button>
                    <a href={`/preview/${b.kind}`}>들어가서 써 보기</a>
                  </div>
                </li>
              );
            })}
          </ul>
        </section>

        <div className="dash-two">
          <section className="dash-sec" id="code">
            <div className="dash-sechead"><h2>제휴코드</h2></div>
            <p>네트워크에서 받은 코드를 등록하면 그 네트워크 상품 링크에 붙고, 수수료는 네트워크가 내 계정으로 바로 줍니다.</p>
            <form className="code-form" onSubmit={connect}>
              <label>네트워크<select value={affNet} onChange={(e) => setAffNet(e.target.value)}>{nets.map((n) => <option key={n.network_code} value={n.network_code}>{n.name}{n.products ? ` (상품 ${n.products.toLocaleString("ko-KR")}개)` : ""}</option>)}</select></label>
              <label>{net?.label || "내 코드"}<input value={affCode} onChange={(e) => setAffCode(e.target.value)} placeholder={net?.example} spellCheck={false} autoComplete="off" /></label>
              <button className="btn btn-ink" disabled={!affCode.trim()}>연결</button>
            </form>
            {net && <p>{net.how}{net.products ? "" : ". 아직 진열된 상품이 없는 네트워크라 상품이 들어오면 적용됩니다"}.</p>}
            {accounts.length > 0 && <ul className="codes">{accounts.map((a) => <li key={a.id}><b>{a.network_name}</b><code>{Object.values(a.tracking)[0]}</code><button className="link" onClick={() => disconnect(a)}>빼기</button></li>)}</ul>}
            <button className="link" onClick={() => setGuideOpen(true)}>아직 코드가 없다면, 네트워크 가입 방법 보기</button>
          </section>
          {me?.referral_code && (
            <section className="dash-sec dash-ref">
              <div className="dash-sechead"><h2>추천 링크</h2></div>
              <p>이 주소로 가입한 사람이 구독하면 포인트를 받습니다. 지금까지 {me.referral_count}명이 가입했고 {me.referral_points.toLocaleString("ko-KR")}포인트를 받았습니다.</p>
              <div className="ref-row"><input readOnly value={refUrl} aria-label="추천 링크" onFocus={(e) => e.target.select()} /><button className="btn btn-ink" onClick={() => copy(refUrl, "추천 링크")}>복사</button></div>
            </section>
          )}
        </div>

        <section className="dash-sec" id="plans">
          <div className="dash-sechead"><h2>구독</h2><p>포인트로 페이지를 만듭니다. 등급이 높을수록 더 많이 받습니다.</p></div>
          <Plans current={me?.plan} onPick={subscribe} cta="구독 신청" />
          {me?.period_end && <p className="plan-end">{new Date(me.period_end).toLocaleDateString("ko-KR")}까지 이용할 수 있습니다. 기간이 끝나도 만든 페이지는 계속 열려 있습니다.</p>}
        </section>

        <section className="dash-sec">
          <div className="dash-sechead"><h2>비밀번호</h2></div>
          <PasswordForm onDone={(x) => { setNote(x); go("top"); }} />
        </section>
      </div>

      {building && <BuildDialog b={building} points={points} basket={basket} onClose={() => setBuilding(null)} onBuild={build} onPlans={() => { setBuilding(null); go("plans"); }} />}
      {editingId !== null && <SiteEditor siteId={editingId} onClose={() => setEditingId(null)} onSaved={reload} />}
      {exportingId !== null && <SiteExport siteId={exportingId} onClose={() => setExportingId(null)} />}
      {guideOpen && <SignupGuide onClose={() => setGuideOpen(false)} />}
    </div>
  );
}
