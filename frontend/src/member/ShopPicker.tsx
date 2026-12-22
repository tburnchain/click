import { useEffect, useRef, useState } from "react";
import { memberApi, type Builder } from "../auth";
import { KIND_ORDER, kindOf } from "./kinds";

/** 가게 고르기 — 회전대에서 돌려 보고, 아래 목록에서 바꾼다. */
export function ShopPicker({ kind, onKind, onStart }: { kind: string; onKind: (k: string) => void; onStart: () => void }) {
  const canvas = useRef<HTMLCanvasElement>(null), box = useRef<HTMLDivElement>(null);
  const stage = useRef<{ show: (k: string) => void; stop: () => void } | null>(null);
  const latest = useRef(kind); latest.current = kind;
  const [live, setLive] = useState(false);
  const [builders, setBuilders] = useState<Record<string, Builder>>({});
  const [demos, setDemos] = useState<Record<string, string>>({});

  useEffect(() => {
    memberApi.builders().then((r) => setBuilders(Object.fromEntries(r.map((b) => [b.kind, b])))).catch(() => {});
    memberApi.showcase().then((r) => setDemos(Object.fromEntries(r.map((s) => [s.kind, s.slug])))).catch(() => {});
  }, []);
  // 화면 가까이 왔을 때만 3D 를 켠다
  useEffect(() => {
    let dead = false;
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return;
      io.disconnect();
      import("../scene/turntable")
        .then(({ startTurntable }) => startTurntable(canvas.current!, latest.current, window.matchMedia("(prefers-reduced-motion: reduce)").matches))
        .then((s) => { if (dead) { s.stop(); return; } stage.current = s; s.show(latest.current); setLive(true); })
        .catch(() => {});
    }, { rootMargin: "400px" });
    io.observe(box.current!);
    return () => { dead = true; io.disconnect(); stage.current?.stop(); };
  }, []);
  useEffect(() => { stage.current?.show(kind); }, [kind]);

  const k = kindOf(kind), b = builders[kind];
  return (
    <section className="picker" id="shops">
      <div className="wrap">
        <h2>어떤 가게를 열까요?</h2>
        <div className="picker-main" style={{ background: k.ground }}>
          <div className="picker-stage" ref={box}>
            <canvas ref={canvas} className={live ? "on" : ""} role="img" aria-label={`${k.label} 가게 모형. 끌어서 돌려 볼 수 있습니다`} />
            {!live && <img src={k.img} alt={`${k.label} 가게 모형`} />}
            {live && <span className="picker-drag">끌어서 돌려 보세요</span>}
          </div>
          <div className="picker-info" aria-live="polite">
            <h3>{k.label}</h3>
            <p className="picker-line">{k.line}</p>
            <ul>{k.has.map((h) => <li key={h}>{h}</li>)}</ul>
            <p className="picker-fit">{k.fit} 어울립니다.</p>
            <div className="picker-act">
              <button className="btn btn-ink" onClick={onStart}>이 가게로 시작하기</button>
              <span className="picker-cost"><b>{b?.point_cost ?? k.cost}</b> 포인트</span>
            </div>
            {demos[kind] && <a className="picker-demo" href={`/site/${encodeURIComponent(demos[kind])}`} target="_blank" rel="noreferrer">운영 중인 사이트 보기</a>}
          </div>
        </div>
        <div className="picker-list" role="group" aria-label="가게 종류">
          {KIND_ORDER.map((x) => (
            <button key={x} aria-pressed={x === kind} onClick={() => onKind(x)}>
              <img src={kindOf(x).img} alt="" loading="lazy" /><span>{kindOf(x).label}</span>
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}
