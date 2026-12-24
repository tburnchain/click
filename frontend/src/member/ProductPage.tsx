import { useEffect, useState } from "react";
import { memberApi, type Connectable, type ProductDetail } from "../auth";
import { Pic, Shell, dateText, facts, nameOf, priceOf, useHref, useStore } from "./store";

/** 상품 상세. 우리가 아는 사실만 적고, 사는 일은 판매처에 맡긴다. */
export function ProductPage({ id }: { id: number }) {
  const { base, preview, product, load } = useStore(), href = useHref();
  const [d, setD] = useState<ProductDetail | null>(null), [bad, setBad] = useState(false), [name, setName] = useState("");
  useEffect(() => { product(id).then((r) => { setD(r); setName(r.store); document.title = `${nameOf(r)} · ${r.store}`; }).catch(() => setBad(true)); }, [id, product]);
  useEffect(() => { if (preview) load("score").then((s) => setName(s.title)).catch(() => {}); }, [preview, load]);
  if (bad) return <div className="pub-empty"><p>지금은 진열하지 않는 상품입니다.</p><a className="btn btn-line" href={base}>페이지로 돌아가기</a></div>;
  if (!d) return <div className="pub-empty">불러오는 중…</div>;

  const rows: [string, string][] = [["판매처", d.is_example ? "예시 상품이라 판매처가 없습니다" : d.network]];
  if (d.category) rows.push(["분류", d.category]);
  facts(d).forEach((f) => rows.push(f.startsWith("평점") ? ["평점", f.slice(3)] : ["일정", f]));
  if (d.seen_at && !d.is_example) rows.push(["가격 확인", dateText(d.seen_at)]);
  return (
    <Shell kind={d.kind === "enterprise" ? "corp" : "shop"} data={{ title: name, site_config: d.site_config, owner_info: d.owner_info, owner_ref: d.owner_ref }}>
      <header className="s-top"><div className="s-wrap"><a className="s-name" href={base}>{name}</a><a className="pd-back" href={base}>전체 상품</a></div></header>
      <main className="s-wrap">
        <div className="pd">
          <Pic p={d} px={900} eager />
          <div>
            {d.brand && <span className="s-brand">{d.brand}</span>}
            <h1>{nameOf(d)}</h1>
            <p className="pd-price">{priceOf(d)}</p>
            <dl>{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
            {d.buy_url && <a className="s-cta pd-buy" href={d.buy_url} target="_blank" rel="sponsored nofollow noopener">판매처로 가기</a>}
            {d.buy_url && !d.is_example && <p className="pd-note">가격과 재고는 판매처에서 바뀔 수 있습니다. 결제 전에 한 번 더 확인해 주세요.</p>}
            {preview && <LinkTrial d={d} />}
          </div>
        </div>
        {d.related.length > 0 && (
          <section className="s-main"><div className="s-bar"><h2>비슷한 상품</h2></div>
            <div className="s-grid">{d.related.map((p) => (
              <a className="s-card" key={p.id} href={href(p.id)}><Pic p={p} px={400} /><h3>{nameOf(p)}</h3><b className="s-price">{priceOf(p)}</b></a>))}</div></section>
        )}
      </main>
    </Shell>
  );
}

/** 체험 전용: 내 제휴코드를 넣으면 이 상품의 실제 주소가 어떻게 바뀌는지 바로 본다. */
function LinkTrial({ d }: { d: ProductDetail }) {
  const { product } = useStore();
  const [net, setNet] = useState<Connectable | null>(null), [code, setCode] = useState("");
  const [r, setR] = useState<{ url: string; ok: boolean; code: string } | null>(null);
  useEffect(() => { memberApi.connectable().then((c) => setNet(c.find((x) => x.network_code === d.network_code) ?? null)).catch(() => {}); }, [d.network_code]);
  useEffect(() => {
    const v = code.trim(); let dead = false;
    if (!v) { setR(null); return; }
    const t = setTimeout(() => product(d.id, v).then((x) => { if (!dead) setR({ url: x.buy_url ?? "", ok: x.affiliate_applied, code: v }); }).catch(() => {}), 300);
    return () => { dead = true; clearTimeout(t); };
  }, [code, d.id, product]);

  if (d.is_example) return <p className="pd-trial">화면을 보여 드리려고 놓은 예시 상품입니다. 페이지를 만들면 판매처가 연결된 상품만 진열됩니다.</p>;
  if (!net?.supported || !d.buy_url) return null;
  const url = r?.ok ? r.url : d.buy_url, i = r?.ok ? url.indexOf(r.code) : -1;
  return (
    <div className="pd-trial">
      <label>내 {net.name} {net.label}<input value={code} onChange={(e) => setCode(e.target.value)} placeholder={net.example} spellCheck={false} autoComplete="off" maxLength={64} /></label>
      <p className="pd-url">{i >= 0 && r ? <>{url.slice(0, i)}<mark>{r.code}</mark>{url.slice(i + r.code.length)}</> : url}</p>
      <p aria-live="polite">{r ? (r.ok ? "이 주소로 들어와 산 수수료는 네트워크가 내 계정으로 줍니다." : `형식이 맞지 않습니다. ${net.how}를 넣어 주세요.`) : "코드를 넣으면 이 상품의 실제 주소가 바뀝니다. 저장하지 않습니다."}</p>
    </div>
  );
}
