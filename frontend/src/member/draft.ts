/** 체험하면서 고친 내용. 가입을 마칠 때까지 이 브라우저에만 남는다. */
export interface Draft { kind: string; title: string; color: string; set: string; }
const KEY = "tburn_draft";
export const COLORS = ["#1f4fd8", "#0f7a5a", "#c2352b", "#a34a12", "#6b3fa0", "#14213f", "#e8a100"];

export function readDraft(): Partial<Draft> {
  try { return JSON.parse(localStorage.getItem(KEY) || "{}"); } catch { return {}; }
}
export function saveDraft(d: Partial<Draft>) {
  try { localStorage.setItem(KEY, JSON.stringify({ ...readDraft(), ...d })); } catch { /* 저장이 막힌 브라우저 */ }
}
export function clearDraft() { try { localStorage.removeItem(KEY); } catch { /* noop */ } }
/** 같은 주소의 다른 창(체험 화면 안의 가게)에서 고친 내용을 바로 받는다. */
export function onDraft(fn: () => void): () => void {
  const h = (e: StorageEvent) => { if (e.key === KEY) fn(); };
  window.addEventListener("storage", h);
  return () => window.removeEventListener("storage", h);
}
