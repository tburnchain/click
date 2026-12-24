import { Fragment, useEffect, useRef } from "react";
import type { PubProduct, PublicSiteData } from "../auth";
import { Empty, Facts, Pic, Shell, headline, nameOf, priceOf, subline, useHref, useStore } from "./store";

declare global {
  interface Window { dataLayer?: unknown[]; gtag?: (...args: unknown[]) => void; adsbygoogle?: unknown[] }
}
const ATTR_KEYS = ["gclid", "wbraid", "gbraid", "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"];

/** 광고 유입값을 방문 동안 보관한다. */
function keepAttr() {
  try {
    const store = JSON.parse(sessionStorage.getItem("gads_attr") || "{}"), q = new URLSearchParams(location.search);
    ATTR_KEYS.forEach((k) => { const v = q.get(k); if (v) store[k] = v; });
    sessionStorage.setItem("gads_attr", JSON.stringify(store));
  } catch { /* 저장이 막힌 브라우저 */ }
}
function script(id: string, src: string, cors = false) {
  if (document.getElementById(id)) return;
  const s = document.createElement("script");
  s.id = id; s.async = true; s.src = src; if (cors) s.crossOrigin = "anonymous";
  document.head.appendChild(s);
}

/** 광고 자리. 게시자 ID가 있으면 광고를, 체험에서는 자리만 보여주고, 진짜 가게에서 ID가 없으면 비운다. */
function AdSlot({ client, slot, where }: { client: string; slot: string; where: string }) {
  const { preview } = useStore(), done = useRef(false);
  useEffect(() => {
    if (!client || done.current) return;
    try { (window.adsbygoogle = window.adsbygoogle || []).push({}); done.current = true; } catch { /* noop */ }
  }, [client]);
  if (!client && !preview) return null;
  return (
    <div className={`ad ad-${where}`}>
      {client ? <ins className="adsbygoogle" style={{ display: "block", width: "100%" }} data-ad-client={client} data-ad-slot={slot || undefined} data-ad-format={where === "side" ? "vertical" : "auto"} data-full-width-responsive="true" />
        : <span>애드센스 광고 자리</span>}
    </div>
  );
}

/** 구글광고 전용: 광고를 누르고 온 사람이 한 화면에서 상품을 고르고 나가게 한다. */
export function AdsStore({ data }: { data: PublicSiteData }) {
  const cfg = data.site_config || {}, href = useHref(), { preview } = useStore();
  const get = (k: string) => (cfg[k] || "").trim();
  const ga4 = get("ga4_id"), aw = get("ads_conversion_id"), label = get("ads_conversion_label"), client = get("adsense_client"), slot = get("adsense_slot");
  const items = data.products.slice(0, 12);

  useEffect(() => {
    const ids = [ga4, aw].filter(Boolean);
    keepAttr();
    if (!ids.length || preview) return;
    window.dataLayer = window.dataLayer || [];
    // gtag.js 는 배열이 아니라 arguments 객체를 기대한다
    if (!window.gtag) window.gtag = function gtag() { window.dataLayer!.push(arguments); };
    script("gtag-js", `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(ids[0])}`);
    window.gtag("js", new Date());
    ids.forEach((id) => window.gtag!("config", id));
  }, [ga4, aw, preview]);
  useEffect(() => {
    if (client && !preview) script("adsense-js", `https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=${encodeURIComponent(client)}`, true);
  }, [client, preview]);

  const leave = (p: PubProduct) => {
    if (!window.gtag) return;
    if (aw) window.gtag("event", "conversion", { send_to: label ? `${aw}/${label}` : aw });
    window.gtag("event", "select_content", { content_type: "product", item_id: String(p.id) });
  };
  const ad = (where: string) => <AdSlot client={preview ? "" : client} slot={slot} where={where} />;
  return (
    <Shell kind="ads" data={data}>
      <header className="s-top"><div className="s-wrap"><span className="s-name">{data.title}</span><a className="s-cta" href="#items">상품 보기</a></div></header>
      <div className="ad-layout">
        {ad("side")}
        <main>
          <section className="ad-hero"><h1>{headline(data, "찾으시던 상품이 여기 있습니다")}</h1><p>{subline(data, "마음에 드는 상품을 누르면 판매처로 바로 이동합니다.")}</p></section>
          {ad("band")}
          <div className="s-grid" id="items">
            {items.map((p, i) => (
              <Fragment key={p.id}>
                <div className="s-card">
                  <Pic p={p} px={400} /><h3>{nameOf(p)}</h3><b className="s-price">{priceOf(p)}</b><Facts p={p} />
                  {p.url ? <a className="s-cta" href={`${p.url}?c=ads`} target="_blank" rel="sponsored nofollow noopener" onClick={() => leave(p)}>판매처로 가기</a>
                    : <a className="s-cta" href={href(p.id)}>자세히 보기</a>}
                </div>
                {i === 3 && ad("band")}
              </Fragment>
            ))}
          </div>
          {!items.length && <Empty />}
        </main>
        {ad("side")}
      </div>
    </Shell>
  );
}
