import { useEffect, useRef, useState } from "react";
import { getToken, memberApi, type PublicSiteData } from "../auth";
import { Mark } from "../Logo";
import { COLORS, readDraft, saveDraft } from "./draft";
import { KIND, KIND_ORDER, kindOf } from "./kinds";
import "../stores.css";

/** 가게 체험 — 가입 없이 13가지 가게를 열어 이름·색·상품을 바꿔 보고, 마음에 들면 그대로 세운다. */
export function PreviewStudio({ kind: first }: { kind: string }) {
  const [kind, setKind] = useState(KIND[first] ? first : "shopping");
  const d0 = useRef(readDraft()).current;
  const [title, setTitle] = useState(d0.title ?? ""), [color, setColor] = useState(d0.color ?? ""), [set, setSet] = useState(d0.set ?? "");
  const [phone, setPhone] = useState(false), [open, setOpen] = useState(false);
  const [info, setInfo] = useState<PublicSiteData | null>(null);
  const k = kindOf(kind), src = `/preview/${kind}/store`;

  useEffect(() => { memberApi.preview(kind, "score", set).then(setInfo).catch(() => {}); }, [kind, set]);
  useEffect(() => { saveDraft({ kind, title, color, set }); }, [kind, title, color, set]);
  useEffect(() => {
    document.title = `${k.label} 페이지 체험 · TBURN.CLICK`;
    if (location.pathname !== `/preview/${kind}`) history.replaceState(null, "", `/preview/${kind}`);
  }, [kind, k.label]);

  const start = getToken() ? `/?build=${kind}` : `/?auth=signup&build=${kind}`;
  const sets = info?.product_sets ?? [], chosen = info?.product_set ?? "";
  return (
    <div className="st">
      <header className="st-top">
        <a className="ld-brand" href="/"><Mark size={24} /><span>TBURN.CLICK</span></a>
        <p>페이지 체험 중 <span>가입하지 않아도 됩니다</span></p>
        <div className="st-device" role="group" aria-label="화면 크기">
          <button aria-pressed={!phone} onClick={() => setPhone(false)}>PC</button><button aria-pressed={phone} onClick={() => setPhone(true)}>휴대폰</button>
        </div>
        <button className="st-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "페이지 보기" : "꾸며 보기"}</button>
        <a className="btn btn-amber" href={start}>페이지 생성</a>
      </header>
      <aside className={`st-side ${open ? "st-open" : ""}`} aria-label="페이지 꾸미기">
        <div className="st-kinds" role="group" aria-label="페이지 종류">
          {KIND_ORDER.map((x) => <button key={x} aria-pressed={x === kind} onClick={() => setKind(x)}><img src={kindOf(x).img} alt="" />{kindOf(x).label}</button>)}
        </div>
        <label>페이지 이름<input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={40} placeholder="내 광고 페이지" /></label>
        <div className="st-field" role="group" aria-label="대표 색">대표 색
          <div className="st-colors">
            {COLORS.map((c) => <button key={c} style={{ background: c }} aria-label={`색 ${c}`} aria-pressed={color === c} onClick={() => setColor(color === c ? "" : c)} />)}
            <input type="color" aria-label="다른 색 고르기" value={color || "#1f4fd8"} onChange={(e) => setColor(e.target.value)} />
          </div>
        </div>
        {sets.length > 1 && (
          <label>진열할 상품<select value={chosen} onChange={(e) => setSet(e.target.value)}>{sets.map((s) => <option key={s.key} value={s.key}>{s.label} {s.count.toLocaleString("ko-KR")}개</option>)}</select></label>
        )}
        <div className="st-sum">
          <p>{k.line}.</p>
          <p>만드는 데 <b>{(info?.point_cost ?? k.cost).toLocaleString("ko-KR")}포인트</b>가 듭니다. 지금 바꾼 이름과 색은 가입한 뒤에도 그대로 이어집니다.</p>
          <p>상품을 누르면 내 제휴코드를 넣어 볼 수 있습니다.</p>
        </div>
      </aside>
      <main className={`st-stage ${phone ? "st-phone" : ""}`}>
        <iframe key={kind} src={src} title={`${k.label} 페이지 체험 화면`} />
      </main>
    </div>
  );
}
