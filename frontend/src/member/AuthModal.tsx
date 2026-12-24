import { useEffect, useRef, useState } from "react";
import { memberApi, setToken } from "../auth";
import { readDraft } from "./draft";
import { kindOf } from "./kinds";

export function AuthModal({ initialMode = "signup", refCode, onClose, onAuthed }: {
  initialMode?: "login" | "signup"; refCode?: string | null;
  onClose: () => void; onAuthed: () => void;
}) {
  const [mode, setMode] = useState<"login" | "signup">(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const dlg = useRef<HTMLDialogElement>(null);
  const join = mode === "signup";
  const trial = new URLSearchParams(location.search).get("build"), draft = readDraft();

  useEffect(() => { const d = dlg.current; if (d && !d.open) d.showModal(); }, []);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setErr(null);
    try {
      const r = join
        ? await memberApi.signup({ email, password, display_name: name || undefined, ref: refCode || undefined })
        : await memberApi.login({ email, password });
      setToken(r.token);
      onAuthed();
    } catch (x) {
      setErr(String(x instanceof Error ? x.message : x));
    } finally {
      setBusy(false);
    }
  };

  return (
    <dialog className="auth" ref={dlg} onClose={onClose} onClick={(e) => e.target === dlg.current && onClose()} aria-labelledby="auth-title">
      <div className="auth-side" aria-hidden="true"><img src={kindOf(trial ?? (join ? "shopping" : "search")).img} alt="" /></div>
      <form onSubmit={submit}>
        <button type="button" className="auth-x" onClick={onClose} aria-label="닫기">×</button>
        <h2 id="auth-title">{join ? "무료로 가입하기" : "다시 오셨네요"}</h2>
        <p>{join ? "카드 등록 없이 가입합니다. 구독은 페이지를 만들 때 고르면 됩니다." : "가입한 이메일로 로그인하세요."}</p>
        {trial && <p className="auth-refnote">체험하던 {kindOf(trial).label} 페이지{draft.title ? ` "${draft.title}"` : ""}가 그대로 이어집니다.</p>}
        {join && refCode && <p className="auth-refnote">추천코드 <b>{refCode}</b>로 가입합니다.</p>}
        {join && <label>이름 또는 상호 (선택)<input value={name} onChange={(e) => setName(e.target.value)} autoComplete="organization" /></label>}
        <label>이메일<input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" /></label>
        <label>비밀번호<input type="password" required minLength={join ? 8 : undefined} value={password} onChange={(e) => setPassword(e.target.value)}
                              autoComplete={join ? "new-password" : "current-password"} />{join && <small>8자 이상</small>}</label>
        {err && <div className="auth-err" role="alert">{err}</div>}
        <button className="btn btn-ink" disabled={busy}>{busy ? "처리 중…" : join ? "가입하기" : "로그인"}</button>
        <button type="button" className="auth-switch" onClick={() => { setMode(join ? "login" : "signup"); setErr(null); }}>
          {join ? "이미 계정이 있습니다" : "처음이라 가입하겠습니다"}
        </button>
      </form>
    </dialog>
  );
}
