import { createContext, useContext, type CSSProperties, type ReactNode } from "react";
import type { ProductDetail, PubProduct, PublicSiteData } from "../auth";
import { onImgError, thumb } from "../img";
import { cleanTitle, money } from "../price";

/** 진짜 가게(/site/...)와 체험 가게(/preview/...)가 같은 화면을 쓴다. 다른 것은 주소와 불러오는 법뿐이다. */
export interface StoreEnv {
  base: string; preview: boolean;
  load: (sort: string) => Promise<PublicSiteData>;
  product: (id: number, code?: string) => Promise<ProductDetail>;
}
const Ctx = createContext<StoreEnv>({ base: "", preview: false, load: () => Promise.reject(new Error()), product: () => Promise.reject(new Error()) });
export const StoreProvider = Ctx.Provider;
export const useStore = () => useContext(Ctx);
export const useHref = () => { const { base } = useStore(); return (id: number) => `${base}/p/${id}`; };

type Priced = Pick<PubProduct, "price_krw" | "price_amount" | "currency">;
export const priceNum = (p: Priced) => p.price_krw ?? p.price_amount;
export function priceOf(p: Priced): string {
  if (p.price_krw != null) return money(Math.round(p.price_krw), "KRW");
  return money(p.price_amount, p.currency) || "가격은 판매처에서 확인";
}
export const nameOf = (p: { title: string }) => cleanTitle(p.title);
const day = (d: string) => { const [, m, n] = d.split("-"); return `${+m}월 ${+n}일`; };
export const dateText = (d: string) => day(d.slice(0, 10));

/** 우리가 실제로 받은 값만 적는다. 없으면 아무것도 적지 않는다. */
type Fact = Pick<PubProduct, "rating" | "rating_count" | "departure_at" | "return_at">;
export function facts(p: Fact): string[] {
  const out: string[] = [];
  if (p.rating) out.push(`평점 ${p.rating.toFixed(1)}${p.rating_count ? ` (${p.rating_count.toLocaleString("ko-KR")}명)` : ""}`);
  if (p.departure_at) out.push(`${day(p.departure_at)} 출발${p.return_at ? `, ${day(p.return_at)} 귀국` : ""}`);
  return out;
}
export function Facts({ p }: { p: PubProduct }) {
  const f = facts(p);
  return f.length ? <div className="s-facts">{f.join(" · ")}</div> : null;
}

/** 큰 자리에는 큰 그림을 받는다(Apple 그림은 주소의 크기만 바꾸면 된다). */
export function Pic({ p, px = 300, eager }: { p: Pick<PubProduct, "thumbnail_url"> & { offer_type?: string | null; is_example?: boolean }; px?: number; eager?: boolean }) {
  const src = thumb(p.thumbnail_url).replace(/\/\d+x\d+(bb|w)?(-\d+)?\.(jpg|png|webp)$/, `/${px}x${px}bb.jpg`);
  return (
    <span className={`s-pic s-pic-${p.offer_type ?? "x"} ${p.is_example ? "s-pic-goods" : ""}`}>
      <img src={src} onError={onImgError} alt="" loading={eager ? "eager" : "lazy"} />
    </span>
  );
}

export const ownerOf = (d: Pick<PublicSiteData, "owner_info">) => ({ biz: d.owner_info?.["상호"], intro: d.owner_info?.["소개"] });
export const headline = (d: PublicSiteData, fallback: string) => d.site_config?.hero_title || fallback;
export const subline = (d: PublicSiteData, fallback: string) => d.site_config?.hero_subtitle || d.owner_info?.["소개"] || fallback;

/** 가게 바탕. 운영자가 고른 대표 색은 --a 하나로 전체에 퍼진다. */
type ShellData = Pick<PublicSiteData, "title" | "site_config" | "owner_info" | "owner_ref">;
export function Shell({ kind, data, children }: { kind: string; data: ShellData; children: ReactNode }) {
  const c = data.site_config?.primary_color, { base } = useStore(), { biz, intro } = ownerOf(data);
  const color = c && /^#[0-9a-f]{3,8}$/i.test(c) ? c : undefined;
  return (
    <div className={`s s-${kind}`} style={color ? ({ "--a": color, "--on-a": inkOn(color) } as CSSProperties) : undefined}>
      {children}
      <footer className="s-foot">
        <div className="s-wrap">
          <b><a href={base}>{data.title}</a>{biz && biz !== data.title ? ` · ${biz}` : ""}</b>
          {intro && <p>{intro}</p>}
          <p>상품 링크는 제휴 링크이며, 구매하면 운영자가 수수료를 받을 수 있습니다. 주문·배송·환불은 판매처에서 처리합니다.</p>
          <a className="s-made" target="_top" href={`/${data.owner_ref ? `?ref=${encodeURIComponent(data.owner_ref)}` : ""}`}>TBURN.CLICK으로 만든 페이지입니다</a>
        </div>
      </footer>
    </div>
  );
}

/** 색 위 글자를 흰색·남색 중 더 잘 보이는 쪽으로. */
function inkOn(hex: string): string {
  const h = hex.length < 7 ? hex.replace(/^#(.)(.)(.).*$/, "#$1$1$2$2$3$3") : hex;
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255).map((v) => (v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4));
  return .2126 * r + .7152 * g + .0722 * b > .4 ? "#14213f" : "#ffffff";
}

export const uniq = (xs: (string | null | undefined)[]) => [...new Set(xs.filter(Boolean) as string[])];
export const Empty = ({ children = "진열할 상품이 아직 없습니다." }: { children?: ReactNode }) => <p className="pub-empty">{children}</p>;
