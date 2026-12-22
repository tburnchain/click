import { useEffect, useRef, useState } from "react";
import { kindOf } from "./kinds";

const reduced = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** 첫 화면 3D 상점가. WebGL 을 못 쓰면 같은 모형의 정지 이미지로 대신한다. */
export function StreetHero({ onPick }: { onPick: (kind: string) => void }) {
  const canvas = useRef<HTMLCanvasElement>(null), tag = useRef<HTMLDivElement>(null);
  const pick = useRef(onPick); pick.current = onPick;
  const [kind, setKind] = useState("shopping");
  const [state, setState] = useState<"wait" | "on" | "off">("wait");

  useEffect(() => {
    let stop: (() => void) | undefined, dead = false;
    import("../scene/street").then(({ startStreet }) => startStreet(canvas.current!, {
      onAim: (k, x, y) => {
        if (tag.current) tag.current.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-50%, -100%)`;
        if (k) setKind(k);
      },
      onPick: (k) => pick.current(k),
      frame: (w) => (w < 900 ? { cx: 0.5, cy: 0.52, zoom: w < 520 ? 1.24 : 0.86 }
        : { cx: 0.715, cy: 0.54, zoom: Math.max(1.02, 1.42 - (w - 900) / 1500) }),
    }, reduced())).then((s) => { if (dead) s(); else { stop = s; setState("on"); } })
      .catch(() => { if (!dead) setState("off"); });
    return () => { dead = true; stop?.(); };
  }, []);

  const k = kindOf(kind);
  return (
    <div className={`street street-${state}`}>
      <canvas ref={canvas} role="img" aria-label="빌더 종류마다 한 채씩 서 있는 3차원 상점가 모형" />
      {state === "off" && (
        <div className="street-still" aria-hidden="true">
          {["shopping", "deal", "ranking", "search"].map((x) => <img key={x} src={kindOf(x).img} alt="" />)}
        </div>
      )}
      <div className="street-tag" ref={tag} aria-hidden="true"><b>{k.label}</b><span>{k.cost}P</span></div>
    </div>
  );
}
