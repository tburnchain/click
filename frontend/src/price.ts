import type { Offer } from "./types";

/** 통화에 맞는 기호와 자릿수로 표시. 0 원은 '무료'. */
export function money(amount: number | string | null | undefined, currency?: string | null): string {
  if (amount === null || amount === undefined || amount === "") return "";
  const n = Number(amount);
  if (!Number.isFinite(n)) return "";
  if (n === 0) return "무료";
  try {
    return new Intl.NumberFormat("ko-KR", { style: "currency", currency: currency || "KRW", maximumFractionDigits: n % 1 ? 2 : 0 }).format(n);
  } catch { return `${n.toLocaleString("ko-KR")} ${currency ?? ""}`.trim(); }
}

const PER: Record<string, string> = { app_install: "설치당", lead: "신청당", service: "건당" };

/** 상품은 가격, 성과형(설치·신청)은 건당 적립액을 보여준다. */
export function offerValue(o: Offer): string {
  if (o.commission_kind === "fixed" && o.commission_fixed?.amount)
    return `${PER[o.offer_type] ?? "건당"} ${money(o.commission_fixed.amount, o.commission_fixed.currency)}`;
  const p = o.price.krw ? money(Math.round(Number(o.price.krw)), "KRW") : money(o.price.amount, o.price.currency);
  if (!p) return "가격은 판매처에서 확인";
  return o.offer_type === "subscription" && p !== "무료" ? `월 ${p}` : p;
}

/** 수집 원문 제목 앞의 그림문자와 장식 문구를 걷어낸다. */
export const cleanTitle = (t: string) => t.replace(/^[\p{Extended_Pictographic}\uFE0F\s]+/u, "").replace(/\s*\(최저가\)$/, "").replace("→", " → ");
