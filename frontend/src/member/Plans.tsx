import { useEffect, useState } from "react";
import { memberApi, type Plan } from "../auth";
import { KIND } from "./kinds";

/** 요금 — 포인트가 실제로 가게 몇 채인지로 환산해 보여준다. */
export function Plans({ current, onPick, cta }: { current?: string; onPick: (code: string) => void; cta: string }) {
  const [plans, setPlans] = useState<Plan[]>([]);
  useEffect(() => { memberApi.plans().then(setPlans).catch(() => {}); }, []);
  if (!plans.length) return null;
  return (
    <div className="plans">
      {plans.map((p) => {
        const e = p.entitlements as { max_sites?: number; networks?: number | string };
        const sites = e.max_sites === -1 ? Infinity : e.max_sites ?? 1;
        const n = Math.min(sites, Math.floor(p.monthly_points / KIND.shopping.cost));
        const on = current === p.code;
        return (
          <div className={`plan ${on ? "plan-on" : ""}`} key={p.code}>
            <h3>{p.display_name}</h3>
            <p className="plan-price">${Number(p.price_monthly_usd).toLocaleString("en-US")}<span>/월</span></p>
            <p className="plan-means">매달 {p.monthly_points.toLocaleString("ko-KR")}포인트. 쇼핑형 페이지 {n.toLocaleString("ko-KR")}개까지 만들 수 있습니다.</p>
            <dl>
              <div><dt>사이트</dt><dd>{sites === Infinity ? "제한 없음" : `${sites}개`}</dd></div>
              <div><dt>제휴 네트워크</dt><dd>{e.networks === "*" ? "전체" : `${e.networks}개`}</dd></div>
            </dl>
            <button className="btn btn-line" disabled={on} onClick={() => onPick(p.code)}>{on ? "이용 중" : cta}</button>
          </div>
        );
      })}
    </div>
  );
}
