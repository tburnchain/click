import { useEffect, useState } from "react";
import { api } from "../api";
import { Mark } from "../Logo";
import { AuthModal } from "./AuthModal";
import { LandingProducts } from "./LandingProducts";
import { LinkAnatomy } from "./LinkAnatomy";
import { Plans } from "./Plans";
import { ShopPicker } from "./ShopPicker";
import { StreetHero } from "./StreetHero";
import { KIND_ORDER } from "./kinds";

const go = (id: string) => document.getElementById(id)?.scrollIntoView({
  behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start",
});

export function Landing({ onAuthed }: { onAuthed: () => void }) {
  const [auth, setAuth] = useState<{ mode: "login" | "signup" } | null>(null);
  const [refCode, setRefCode] = useState<string | null>(null);
  const [kind, setKind] = useState("shopping");
  const [total, setTotal] = useState<number | null>(null);

  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const ref = q.get("ref");
    if (ref) localStorage.setItem("gamdap_ref", ref);
    setRefCode(ref || localStorage.getItem("gamdap_ref"));
    const a = q.get("auth");
    if (a === "login" || a === "signup") setAuth({ mode: a });
    api.summary().then((s) => setTotal(s.total_offers)).catch(() => {});
  }, []);

  const open = (mode: "login" | "signup") => setAuth({ mode });
  const signup = () => open("signup");

  return (
    <div className="ld">
      <header className="ld-hero">
        <StreetHero onPick={(k) => { setKind(k); go("shops"); }} />
        <nav className="ld-nav" aria-label="주 메뉴">
          <a className="ld-brand" href="/"><Mark size={30} />TBURN.CLICK</a>
          <div className="ld-links">
            <a href="#shops">페이지 고르기</a><a href="#how">링크 원리</a><a href="#goods">상품</a><a href="#plans">요금</a>
          </div>
          <button className="ld-login" onClick={() => open("login")}>로그인</button>
        </nav>
        <div className="ld-copy">
          <h1>페이지만 고르세요.<br />상품은 이미<br />들어와 있습니다.</h1>
          <p>
            {KIND_ORDER.length}가지 페이지 중 하나를 만들면 {total ? `제휴상품 ${total.toLocaleString("ko-KR")}개가` : "제휴상품이"} 바로 진열되고,
            연결한 네트워크의 링크에는 내 제휴코드가 붙습니다. 먼저 들어가서 둘러보세요.
          </p>
          <div className="ld-act">
            <a className="btn btn-amber" href="/preview/shopping">가입 없이 써 보기</a>
            <button className="btn btn-ghost" onClick={signup}>무료로 가입하기</button>
          </div>
        </div>
      </header>

      <main>
        <ShopPicker kind={kind} onKind={setKind} onStart={signup} />
        <LinkAnatomy />
        <LandingProducts onRequireLogin={signup} />
        <section className="ld-plans" id="plans">
          <div className="wrap">
            <h2>가입은 무료, 페이지를 만들 때 구독하세요</h2>
            <Plans onPick={signup} cta="가입하고 고르기" />
          </div>
        </section>
      </main>

      <footer className="ld-foot">
        <div className="wrap">
          <span className="ld-brand"><Mark size={26} />TBURN.CLICK</span>
          <p>이 서비스로 만든 사이트의 링크는 제휴 링크이며, 구매가 일어나면 사이트 운영자가 수수료를 받을 수 있습니다.</p>
          <div><a href="/explore">상품 분석 도구</a><a href="/partner">파트너 센터</a></div>
        </div>
      </footer>

      {auth && <AuthModal initialMode={auth.mode} refCode={refCode} onClose={() => setAuth(null)} onAuthed={onAuthed} />}
    </div>
  );
}
