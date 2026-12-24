import { useEffect, useMemo, useState } from "react";
import type { PubProduct, PublicSiteData } from "../auth";
import {
  Empty, Facts, Pic, Shell, facts, headline, nameOf, ownerOf, priceNum, priceOf, subline, uniq, useHref, useStore,
} from "./store";

type P = { data: PublicSiteData };
const byPrice = (a: PubProduct, b: PubProduct) => (priceNum(a) ?? Infinity) - (priceNum(b) ?? Infinity);
const match = (p: PubProduct, q: string) => `${p.title} ${p.brand ?? ""} ${p.category ?? ""}`.toLowerCase().includes(q);
const count = (n: number) => `${n.toLocaleString("ko-KR")}개`;

/** 정렬을 바꾸면 서버에서 다시 받는다(화면에 있는 것만 섞는 게 아니다). */
function useSorted(data: PublicSiteData) {
  const { load } = useStore();
  const [items, setItems] = useState(data.products), [sort, setSort] = useState("score"), [busy, setBusy] = useState(false);
  useEffect(() => { setItems(data.products); setSort("score"); }, [data]);
  const pick = (s: string) => {
    setSort(s); setBusy(true);
    load(s).then((d) => setItems(d.products)).catch(() => {}).finally(() => setBusy(false));
  };
  return { items, sort, pick, busy };
}
const SORTS: [string, string][] = [["score", "추천순"], ["new", "새로 들어온 순"], ["deal", "낮은 가격순"], ["best", "평점순"]];

function Chips({ all, value, onPick, label }: { all: string[]; value: string | null; onPick: (v: string | null) => void; label: string }) {
  if (all.length < 2) return null;
  return (
    <div className="s-chips" role="group" aria-label={label}>
      <button aria-pressed={!value} onClick={() => onPick(null)}>전체</button>
      {all.map((c) => <button key={c} aria-pressed={value === c} onClick={() => onPick(value === c ? null : c)}>{c}</button>)}
    </div>
  );
}

function Card({ p, px }: { p: PubProduct; px?: number }) {
  const href = useHref();
  return (
    <a className="s-card" href={href(p.id)}>
      <Pic p={p} px={px} />
      {p.brand && <span className="s-brand">{p.brand}</span>}
      <h3>{nameOf(p)}</h3>
      <b className="s-price">{priceOf(p)}</b>
      <Facts p={p} />
    </a>
  );
}

function Search({ q, onQ, big }: { q: string; onQ: (v: string) => void; big?: boolean }) {
  return (
    <form className={`s-search ${big ? "s-search-big" : ""}`} role="search" onSubmit={(e) => e.preventDefault()}>
      <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5" /><path d="M15.5 15.5 21 21" /></svg>
      <input type="search" value={q} onChange={(e) => onQ(e.target.value)} placeholder="상품, 브랜드, 분류 찾기" aria-label="상품 찾기" />
    </form>
  );
}

/* ── 쇼핑형 · 기업형 ── */
export function ShopStore({ data, corp }: P & { corp?: boolean }) {
  const { base } = useStore(), { items, sort, pick, busy } = useSorted(data);
  const [q, setQ] = useState(""), [cat, setCat] = useState<string | null>(null);
  const ql = q.trim().toLowerCase(), cats = useMemo(() => uniq(items.map((p) => p.category)), [items]);
  const shown = items.filter((p) => (!cat || p.category === cat) && (!ql || match(p, ql)));
  const showcase = data.products.filter((p) => p.thumbnail_url).slice(0, corp ? 1 : 3);
  return (
    <Shell kind={corp ? "corp" : "shop"} data={data}>
      <header className="s-top"><div className="s-wrap"><a className="s-name" href={base}>{data.title}</a><Search q={q} onQ={setQ} /></div></header>
      {!ql && (
        <section className="s-hero"><div className="s-wrap">
          <div><h1>{headline(data, corp ? data.title : "오늘은 뭘 둘러볼까요")}</h1><p>{subline(data, "마음에 드는 상품을 누르면 판매처로 이어집니다.")}</p></div>
          <div className="s-hero-pics" aria-hidden="true">{showcase.map((p) => <Pic key={p.id} p={p} px={600} eager />)}</div>
        </div></section>
      )}
      <main className="s-wrap s-main">
        <div className="s-bar">
          <h2>{ql ? `'${q.trim()}' 찾은 결과` : cat ?? "전체 상품"} <small>{count(shown.length)}</small></h2>
          <label className="s-sort">정렬 <select value={sort} onChange={(e) => pick(e.target.value)}>{SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
        </div>
        <Chips all={cats} value={cat} onPick={setCat} label="분류" />
        {shown.length ? <div className="s-grid" aria-busy={busy}>{shown.map((p) => <Card key={p.id} p={p} px={400} />)}</div>
          : <Empty>{ql || cat ? "조건에 맞는 상품이 없습니다." : undefined}</Empty>}
      </main>
    </Shell>
  );
}

/* ── 혼합형: 검색 + 분류별 진열 + 읽을거리 ── */
export function MixedStore({ data }: P) {
  const href = useHref(), { base } = useStore(), [q, setQ] = useState("");
  const ql = q.trim().toLowerCase(), hits = ql ? data.products.filter((p) => match(p, ql)) : [];
  const groups = uniq(data.products.map((p) => p.category)).map((c) => [c, data.products.filter((p) => p.category === c)] as const);
  const rows = groups.length > 1 ? groups.sort((a, b) => b[1].length - a[1].length).slice(0, 5) : ([["전체 상품", data.products]] as const);
  const lead = data.products[0];
  return (
    <Shell kind="mixed" data={data}>
      <header className="s-top"><div className="s-wrap"><a className="s-name" href={base}>{data.title}</a><Search q={q} onQ={setQ} /></div></header>
      {ql ? (
        <main className="s-wrap s-main"><div className="s-bar"><h2>'{q.trim()}' 찾은 결과 <small>{count(hits.length)}</small></h2></div>
          {hits.length ? <div className="s-grid">{hits.map((p) => <Card key={p.id} p={p} px={400} />)}</div> : <Empty>조건에 맞는 상품이 없습니다.</Empty>}</main>
      ) : (
        <main className="s-wrap s-main">
          {lead && (
            <section className="mx-lead">
              <a href={href(lead.id)}><Pic p={lead} px={800} eager /></a>
              <div><h1>{headline(data, data.title)}</h1><p>{subline(data, "찾고, 비교하고, 읽어 보는 한곳입니다.")}</p>
                <a className="s-cta" href={href(lead.id)}>{nameOf(lead)} 보기</a></div>
            </section>
          )}
          {rows.map(([c, ps]) => (
            <section className="mx-row" key={c}><h2>{c} <small>{count(ps.length)}</small></h2><div>{ps.slice(0, 12).map((p) => <Card key={p.id} p={p} />)}</div></section>
          ))}
          {!lead && <Empty />}
        </main>
      )}
    </Shell>
  );
}

/* ── 핫딜형: 가격표가 주인공 ── */
const BANDS: [string, (n: number) => boolean][] = [
  ["1만원 이하", (n) => n <= 10000], ["1만~3만원", (n) => n > 10000 && n <= 30000],
  ["3만~10만원", (n) => n > 30000 && n <= 100000], ["10만원 넘는 것", (n) => n > 100000]];
export function DealStore({ data }: P) {
  const href = useHref(), { base } = useStore(), [band, setBand] = useState<string | null>(null);
  const all = useMemo(() => [...data.products].sort(byPrice), [data]);
  const usable = BANDS.filter(([, f]) => all.some((p) => p.price_krw != null && f(p.price_krw)));
  const test = BANDS.find(([l]) => l === band)?.[1];
  const shown = test ? all.filter((p) => p.price_krw != null && test(p.price_krw)) : all;
  return (
    <Shell kind="deal" data={data}>
      <header className="s-wrap dl-head">
        <a className="s-name" href={base}>{data.title}</a>
        <h1>{headline(data, "가격부터 보고 고르세요")}</h1>
        <p>{subline(data, "낮은 가격부터 차례로 걸었습니다.")}</p>
        <Chips all={usable.map(([l]) => l)} value={band} onPick={setBand} label="가격대" />
      </header>
      <main className="s-wrap dl-grid">
        {shown.map((p) => (
          <a className="dl-card" key={p.id} href={href(p.id)}>
            <Pic p={p} px={400} />
            <b className="dl-tag">{priceOf(p)}</b>
            <h3>{nameOf(p)}</h3>
            <Facts p={p} />
          </a>
        ))}
        {!shown.length && <Empty />}
      </main>
    </Shell>
  );
}

/* ── 랭킹형 ── */
export function RankStore({ data }: P) {
  const href = useHref(), { base } = useStore(), [by, setBy] = useState<"pick" | "rate">("pick");
  const rated = data.products.some((p) => p.rating);
  const items = (by === "rate" ? [...data.products].filter((p) => p.rating).sort((a, b) => b.rating! - a.rating! || (b.rating_count ?? 0) - (a.rating_count ?? 0)) : data.products).slice(0, 20);
  const row = (p: PubProduct, i: number) => (
    <li key={p.id} className={i < 3 ? `rk-top rk-${i + 1}` : ""}>
      <a href={href(p.id)}><i>{i + 1}</i><Pic p={p} px={i < 3 ? 500 : 200} />
        <div>{p.brand && <span className="s-brand">{p.brand}</span>}<h3>{nameOf(p)}</h3><Facts p={p} /></div>
        <b className="s-price">{priceOf(p)}</b></a>
    </li>
  );
  return (
    <Shell kind="rank" data={data}>
      <header className="rk-head"><div className="s-wrap"><a className="s-name" href={base}>{data.title}</a>
        <h1>{headline(data, `먼저 볼 상품 ${items.length}가지`)}</h1><p>{subline(data, "무엇부터 볼지 순서를 매겼습니다.")}</p></div></header>
      <main className="s-wrap s-main">
        <div className="s-bar"><h2>{by === "rate" ? "평점 높은 순서" : "가게 추천 순서"}</h2>
          {rated && <label className="s-sort">기준 <select value={by} onChange={(e) => setBy(e.target.value as "pick" | "rate")}><option value="pick">가게 추천</option><option value="rate">구매자 평점</option></select></label>}</div>
        {items.length ? <ol className="rk-list">{items.map(row)}</ol> : <Empty />}
      </main>
    </Shell>
  );
}

/* ── 쿠폰형: 티켓북 ── */
export function CouponStore({ data }: P) {
  const href = useHref(), { base } = useStore(), [cat, setCat] = useState<string | null>(null);
  const cats = uniq(data.products.map((p) => p.category));
  const shown = data.products.filter((p) => !cat || p.category === cat);
  return (
    <Shell kind="coupon" data={data}>
      <header className="cp-head"><div className="s-wrap"><a className="s-name" href={base}>{data.title}</a><h1>{headline(data, "한 장씩 넘겨 보세요")}</h1><p>{subline(data, "티켓을 누르면 상품과 판매처가 나옵니다.")}</p></div></header>
      <main className="s-wrap s-main">
        <Chips all={cats} value={cat} onPick={setCat} label="분류" />
        <div className="cp-book">
          {shown.map((p) => (
            <a className="cp-ticket" key={p.id} href={href(p.id)}>
              <Pic p={p} />
              <div className="cp-body"><span className="s-brand">{p.brand ?? p.network}</span><h3>{nameOf(p)}</h3><Facts p={p} /></div>
              <div className="cp-stub"><b>{priceOf(p)}</b><span>보러 가기</span></div>
            </a>
          ))}
        </div>
        {!shown.length && <Empty />}
      </main>
    </Shell>
  );
}

/* ── 감성 셀렉트샵 ── */
export function BoutiqueStore({ data }: P) {
  const href = useHref(), { base } = useStore(), [first, ...rest] = data.products;
  return (
    <Shell kind="btq" data={data}>
      <header className="bt-top"><a className="s-name" href={base}>{data.title}</a></header>
      {first ? (
        <main>
          <section className="bt-cover">
            <a href={href(first.id)}><Pic p={first} px={1000} eager /></a>
            <div><h1>{headline(data, "좋아하는 것만 골랐습니다")}</h1><p>{subline(data, "하나씩 살펴보세요.")}</p>
              <a className="bt-line" href={href(first.id)}><span>{nameOf(first)}</span><b>{priceOf(first)}</b></a></div>
          </section>
          <section className="bt-look s-wrap">
            {rest.map((p) => (
              <a key={p.id} href={href(p.id)}><Pic p={p} px={700} /><h3>{nameOf(p)}</h3><p>{uniq([p.brand, priceOf(p)]).join(", ")}</p></a>
            ))}
          </section>
        </main>
      ) : <Empty />}
    </Shell>
  );
}

/* ── 가격비교형 ── */
export function CompareStore({ data }: P) {
  const href = useHref(), { base } = useStore();
  const [cat, setCat] = useState<string | null>(null), [key, setKey] = useState<"price" | "name" | "rate">("price"), [desc, setDesc] = useState(false), [q, setQ] = useState("");
  const cats = uniq(data.products.map((p) => p.category)).slice(0, 14), rated = data.products.some((p) => p.rating), ql = q.trim().toLowerCase();
  const rows = data.products.filter((p) => (!cat || p.category === cat) && (!ql || match(p, ql))).sort((a, b) => {
    if (key === "name") return nameOf(a).localeCompare(nameOf(b), "ko") * (desc ? -1 : 1);
    // 값이 없는 상품은 방향과 상관없이 끝에 둔다
    const [x, y] = key === "price" ? [priceNum(a), priceNum(b)] : [a.rating, b.rating];
    if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1;
    return (x - y) * (desc ? -1 : 1);
  });
  const Th = ({ k, children }: { k: typeof key; children: string }) => (
    <th scope="col" aria-sort={key === k ? (desc ? "descending" : "ascending") : undefined}>
      <button onClick={() => { setDesc(key === k ? !desc : k === "rate"); setKey(k); }}>{children}<i aria-hidden="true">{key === k ? (desc ? "↓" : "↑") : ""}</i></button></th>
  );
  return (
    <Shell kind="cmp" data={data}>
      <header className="s-top"><div className="s-wrap"><a className="s-name" href={base}>{data.title}</a><Search q={q} onQ={setQ} /></div></header>
      <main className="s-wrap s-main">
        <h1>{headline(data, "가격을 나란히 놓고 보세요")}</h1><p className="cm-sub">{subline(data, "제목 줄을 누르면 순서가 바뀝니다.")}</p>
        <Chips all={cats} value={cat} onPick={setCat} label="분류" />
        {rows.length ? (
          <table className="cm-table">
            <thead><tr><Th k="name">상품</Th><th scope="col">분류</th><th scope="col">판매처</th>{rated && <Th k="rate">평점</Th>}<Th k="price">가격</Th></tr></thead>
            <tbody>{rows.map((p) => (
              <tr key={p.id}>
                <td><a href={href(p.id)}><Pic p={p} px={160} /><span>{nameOf(p)}<small>{p.brand}</small></span></a></td>
                <td>{p.category}</td><td>{p.network}</td>{rated && <td className="num">{p.rating?.toFixed(1) ?? ""}</td>}
                <td className="num"><b>{priceOf(p)}</b></td>
              </tr>))}</tbody>
          </table>
        ) : <Empty>조건에 맞는 상품이 없습니다.</Empty>}
      </main>
    </Shell>
  );
}

/* ── 검색형 ── */
export function SearchStore({ data }: P) {
  const href = useHref(), { base } = useStore(), [q, setQ] = useState(""), [cat, setCat] = useState<string | null>(null);
  const ql = q.trim().toLowerCase(), cats = uniq(data.products.map((p) => p.category)).slice(0, 12);
  const brands = uniq(data.products.map((p) => p.brand)).filter((b) => b.length < 16 && b !== "Unknown").slice(0, 6);
  const shown = data.products.filter((p) => (!cat || p.category === cat) && (!ql || match(p, ql)));
  return (
    <Shell kind="srch" data={data}>
      <header className="sr-head"><div className="s-wrap">
        <a className="s-name" href={base}>{data.title}</a>
        <h1>{headline(data, "무엇을 찾으세요?")}</h1>
        <Search q={q} onQ={setQ} big />
        {brands.length > 0 && <p className="sr-try">바로 찾기 {brands.map((b) => <button key={b} onClick={() => setQ(b)}>{b}</button>)}</p>}
      </div></header>
      <main className="s-wrap s-main">
        <Chips all={cats} value={cat} onPick={setCat} label="분류" />
        <p className="sr-count" aria-live="polite">{count(shown.length)} 찾았습니다</p>
        <ul className="sr-list">{shown.map((p) => (
          <li key={p.id}><a href={href(p.id)}><Pic p={p} px={200} />
            <div><h3>{nameOf(p)}</h3><p>{[...uniq([p.brand, p.category]), ...facts(p)].join(" · ")}</p></div><b className="s-price">{priceOf(p)}</b></a></li>))}</ul>
        {!shown.length && <Empty>찾는 상품이 없습니다. 다른 말로 찾아보세요.</Empty>}
      </main>
    </Shell>
  );
}

/* ── 글(블로그 · 기사): 아는 사실로만 문장을 만든다 ── */
function sentence(p: PubProduct): string {
  const who = p.brand ? `${p.brand}의 ` : "", what = p.category ? `${p.category} 상품입니다` : "상품입니다";
  const n = priceNum(p), cost = n == null ? "가격은 판매처에서 확인할 수 있습니다." : n === 0 ? "무료로 받을 수 있습니다." : `지금 ${priceOf(p)}에 올라와 있습니다.`;
  const f = facts(p);
  return `${who}${what}. ${cost}${f.length ? ` ${f.join(", ")}입니다.` : ""}`;
}
export function BlogStore({ data }: P) {
  const href = useHref(), { base } = useStore(), { biz } = ownerOf(data), posts = data.products.slice(0, 10);
  return (
    <Shell kind="blog" data={data}>
      <header className="bl-head"><a className="s-name" href={base}>{data.title}</a></header>
      <main className="bl-post">
        <h1>{headline(data, `이번에 고른 ${posts.length}가지`)}</h1>
        <p className="bl-by">{biz ?? data.title}</p>
        <p className="bl-lead">{subline(data, "마음에 둔 상품을 하나씩 정리했습니다.")}</p>
        {posts.map((p) => (
          <section key={p.id}>
            <h2>{nameOf(p)}</h2>
            <a className="bl-pic" href={href(p.id)} aria-label={`${nameOf(p)} 자세히 보기`}><Pic p={p} px={800} /></a>
            <p>{sentence(p)}</p>
            <a className="s-cta" href={href(p.id)}>자세히 보기</a>
          </section>
        ))}
        {!posts.length && <Empty />}
      </main>
    </Shell>
  );
}
export function ArticleStore({ data }: P) {
  const href = useHref(), { base } = useStore(), { biz } = ownerOf(data), [lead, ...rest] = data.products;
  return (
    <Shell kind="art" data={data}>
      <header className="ar-mast s-wrap"><a className="s-name" href={base}>{data.title}</a></header>
      {lead ? (
        <main className="s-wrap">
          <article className="ar-lead">
            <a href={href(lead.id)}><Pic p={lead} px={1000} eager /></a>
            <div><h1>{headline(data, `${data.title}에서 고른 ${data.products.length}가지`)}</h1><p>{subline(data, "하나씩 살펴볼 만한 상품을 모았습니다.")}</p>{biz && <small>{biz}</small>}
              <p className="ar-cap"><a href={href(lead.id)}>{nameOf(lead)}</a> {sentence(lead)}</p></div>
          </article>
          <section className="ar-cols">{rest.slice(0, 6).map((p) => (
            <article key={p.id}><a href={href(p.id)}><Pic p={p} px={500} /><h2>{nameOf(p)}</h2></a><p>{sentence(p)}</p></article>))}</section>
          {rest.length > 6 && <section className="ar-more"><h2>더 살펴보기</h2><ul>{rest.slice(6, 26).map((p) => <li key={p.id}><a href={href(p.id)}><span>{nameOf(p)}</span><b>{priceOf(p)}</b></a></li>)}</ul></section>}
        </main>
      ) : <Empty />}
    </Shell>
  );
}

/* ── 일반형: 프로필 링크 ── */
export function LinkStore({ data }: P) {
  const href = useHref();
  return (
    <Shell kind="link" data={data}>
      <main className="lk">
        <header><span className="lk-mark" aria-hidden="true">{[...data.title.trim()][0]}</span><h1>{data.title}</h1><p>{subline(data, "마음에 드는 것을 눌러 보세요.")}</p></header>
        <ul>{data.products.slice(0, 30).map((p) => (
          <li key={p.id}><a href={href(p.id)}><Pic p={p} px={160} /><span>{nameOf(p)}</span><b>{priceOf(p)}</b></a></li>))}</ul>
        {!data.products.length && <Empty />}
      </main>
    </Shell>
  );
}
