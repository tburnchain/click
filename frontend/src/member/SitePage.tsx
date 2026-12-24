import { useEffect, useMemo, useState } from "react";
import { memberApi, type ProductDetail, type PublicSiteData } from "../auth";
import { AdsStore } from "./AdsStore";
import { ProductPage } from "./ProductPage";
import { ArticleStore, BlogStore, BoutiqueStore, CompareStore, CouponStore, DealStore, LinkStore, MixedStore, RankStore, SearchStore, ShopStore } from "./Stores";
import { onDraft, readDraft } from "./draft";
import { StoreProvider, type StoreEnv } from "./store";
import "../stores.css";

const wear = (r: ProductDetail): ProductDetail => {
  const m = readDraft();
  return { ...r, store: m.title?.trim() || "내 광고 페이지", site_config: m.color ? { primary_color: m.color } : {} };
};
/** 체험 손님이 고친 이름과 색을 받아 온 가게에 입힌다. */
function dress(d: PublicSiteData): PublicSiteData {
  const m = readDraft();
  return { ...d, title: m.title?.trim() || "내 광고 페이지", site_config: { ...d.site_config, ...(m.color ? { primary_color: m.color } : {}) } };
}

function Template({ data }: { data: PublicSiteData }) {
  switch (data.kind) {
    case "shopping": return <ShopStore data={data} />;
    case "enterprise": return <ShopStore data={data} corp />;
    case "mixed": return <MixedStore data={data} />;
    case "deal": return <DealStore data={data} />;
    case "ranking": return <RankStore data={data} />;
    case "coupon": return <CouponStore data={data} />;
    case "boutique": return <BoutiqueStore data={data} />;
    case "directory": return <CompareStore data={data} />;
    case "search": return <SearchStore data={data} />;
    case "blog": return <BlogStore data={data} />;
    case "article": return <ArticleStore data={data} />;
    case "google_ads": return <AdsStore data={data} />;
    default: return <LinkStore data={data} />;
  }
}

/** /site/{slug}[/p/{id}] 와 /preview/{kind}/store[/p/{id}] */
export function SitePage({ path }: { path: string }) {
  const segs = decodeURIComponent(path).split("/").filter(Boolean), preview = segs[0] === "preview", key = segs[1];
  const rest = segs.slice(preview ? 3 : 2), productId = rest[0] === "p" ? parseInt(rest[1], 10) || null : null;
  const [data, setData] = useState<PublicSiteData | null>(null), [bad, setBad] = useState(false), [tick, setTick] = useState(0);
  const [set, setSet] = useState(preview ? readDraft().set : undefined);

  const env = useMemo<StoreEnv>(() => preview ? {
    base: `/preview/${key}/store`, preview,
    load: (sort) => memberApi.preview(key, sort, set).then(dress),
    product: (id, code) => memberApi.previewProduct(key, id, code).then(wear),
  } : {
    base: `/site/${encodeURIComponent(key)}`, preview,
    load: (sort) => memberApi.publicSite(key, sort), product: (id) => memberApi.product(key, id),
  }, [preview, key, set, productId != null ? tick : 0]);

  useEffect(() => preview ? onDraft(() => { setSet(readDraft().set); setData((d) => d && dress(d)); setTick((t) => t + 1); }) : undefined, [preview]);
  useEffect(() => {
    if (productId != null) return;
    env.load("score").then((d) => { setData(d); document.title = d.site_config?.seo_title || d.title; }).catch(() => setBad(true));
  }, [env, productId]);

  if (productId != null) return <StoreProvider value={env}><ProductPage id={productId} /></StoreProvider>;
  if (bad) return <div className="pub-empty"><p>없거나 문을 닫은 가게입니다.</p><a className="btn btn-line" href="/">TBURN.CLICK으로 가기</a></div>;
  if (!data) return <div className="pub-empty">불러오는 중…</div>;
  return <StoreProvider value={env}><Template data={data} /></StoreProvider>;
}
