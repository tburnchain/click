import { useEffect, useState } from "react";
import { api } from "../api";
import { getBasket, inBasket, toggleBasket } from "../basket";
import { onImgError, thumb } from "../img";
import { cleanTitle, offerValue } from "../price";
import type { Offer } from "../types";

const TYPES: [string, string][] = [
  ["physical_product", "상품"], ["service", "항공권·서비스"], ["app_install", "앱"], ["digital_product", "음악·전자책"],
  ["subscription", "구독"], ["lead", "신청"], ["coupon", "쿠폰"],
];
const SORTS: [string, string][] = [["score", "추천순"], ["price", "가격순"], ["freshness", "최신순"]];
const PAGE = 10;

/** 상품 진열대 — 실제로 들어온 종류만 탭으로 보여준다. */
export function LandingProducts({ onRequireLogin }: { onRequireLogin: () => void }) {
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [type, setType] = useState("physical_product");
  const [sort, setSort] = useState("score");
  const [page, setPage] = useState(1);
  const [offers, setOffers] = useState<Offer[]>([]);
  const [state, setState] = useState<"load" | "ok" | "err">("load");
  const [picked, setPicked] = useState(getBasket().length);

  useEffect(() => {
    Promise.all(TYPES.map(([t]) => api.offers({ offer_type: t, sort: "score", page: 1, size: 1 }).then((r) => [t, r.total] as const).catch(() => [t, 0] as const)))
      .then((r) => {
        const c = Object.fromEntries(r); setCounts(c);
        if (!c.physical_product) { const first = r.find(([, n]) => n > 0); if (first) setType(first[0]); }
      });
    const h = () => setPicked(getBasket().length);
    window.addEventListener("basket-change", h);
    return () => window.removeEventListener("basket-change", h);
  }, []);

  useEffect(() => {
    let dead = false; if (page === 1) setState("load");
    api.offers({ sort, page, size: PAGE, offer_type: type })
      .then((r) => { if (!dead) { setOffers((o) => (page === 1 ? r.data : [...o, ...r.data])); setState("ok"); } })
      .catch(() => { if (!dead) setState("err"); });
    return () => { dead = true; };
  }, [type, sort, page]);

  const total = counts[type] ?? 0;
  const choose = (t: string) => { setType(t); setPage(1); };

  return (
    <section className="goods" id="goods">
      <div className="wrap">
        <div className="goods-head">
          <h2>지금 진열할 수 있는 상품</h2>
          <p>마음에 드는 상품을 담아 두면, 가입할 때 그 상품들로 첫 페이지를 만들 수 있습니다.</p>
        </div>
        <div className="goods-bar">
          <div className="goods-tabs" role="group" aria-label="상품 종류">
            {TYPES.filter(([t]) => counts[t]).map(([t, l]) => (
              <button key={t} aria-pressed={t === type} onClick={() => choose(t)}>{l}<span>{counts[t].toLocaleString("ko-KR")}</span></button>
            ))}
          </div>
          <label className="goods-sort">정렬
            <select value={sort} onChange={(e) => { setSort(e.target.value); setPage(1); }}>
              {SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </label>
        </div>

        {state === "err" ? <p className="goods-empty">상품을 불러오지 못했습니다. 잠시 뒤 새로고침해 주세요.</p> : (
          <ul className="goods-grid" aria-busy={state === "load"}>
            {state === "load" ? Array.from({ length: PAGE }, (_, i) => <li className="good good-ph" key={i}><div className="good-img" /><i /><i /></li>)
              : offers.map((o) => {
                const on = inBasket(o.id);
                return (
                  <li className={`good good-${o.offer_type}`} key={o.id}>
                    <div className="good-img"><img src={thumb(o.thumbnail_url)} onError={onImgError} alt="" loading="lazy" /></div>
                    <h3>{o.landing_url ? <a href={o.landing_url} target="_blank" rel="noreferrer nofollow">{cleanTitle(o.title)}</a> : cleanTitle(o.title)}</h3>
                    <p className="good-price">{offerValue(o)}</p>
                    <button aria-pressed={on} aria-label={`${cleanTitle(o.title)} ${on ? "담기 취소" : "담기"}`}
                            onClick={() => toggleBasket({ id: o.id, title: o.title, thumbnail_url: o.thumbnail_url })}>{on ? "담음" : "담기"}</button>
                  </li>
                );
              })}
          </ul>
        )}
        {state === "ok" && offers.length < total && (
          <button className="btn btn-line goods-more" onClick={() => setPage(page + 1)}>상품 더 보기</button>
        )}
      </div>
      {picked > 0 && (
        <div className="tray" role="status">
          <span>담은 상품 <b>{picked}개</b></span>
          <button className="btn btn-amber" onClick={onRequireLogin}>이 상품으로 페이지 만들기</button>
        </div>
      )}
    </section>
  );
}
