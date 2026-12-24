import React, { useEffect, useState } from "react";
import ReactDOM from "react-dom/client";
import { App } from "./App";
import { Landing } from "./member/Landing";
import { MemberDashboard } from "./member/MemberDashboard";
import { PreviewStudio } from "./member/PreviewStudio";
import { SitePage } from "./member/SitePage";
import { OpsPage } from "./member/OpsPage";
import { getToken, memberApi } from "./auth";
import { PartnerDashboard } from "./partner/PartnerDashboard";
import { PartnerLogin } from "./partner/PartnerLogin";
import { getPartnerToken } from "./partner/api";
import "wanted-sans/fonts/webfonts/variable/split/WantedSansVariable.css";
import "./styles.css";
import "./site.css";

function Root() {
  const path = window.location.pathname;
  const trial = path.match(/^\/preview(?:\/([a-z_]+))?(\/store.*)?\/?$/);
  const isSite = path.startsWith("/site/") || !!trial?.[2];
  const isTrial = !!trial && !trial[2];
  const isAdmin = path.startsWith("/admin");
  const isExplore = path.startsWith("/explore");
  const isPartner = path.startsWith("/partner");
  const [authed, setAuthed] = useState<boolean | null>(null);

  // 훅은 조건 없이 최상단에서 호출(React 규칙)
  useEffect(() => {
    if (isSite || isTrial || isExplore || isPartner) return;
    if (!getToken()) { setAuthed(false); return; }
    memberApi.me().then(() => setAuthed(true)).catch(() => setAuthed(false));
  }, [isSite, isTrial, isExplore, isPartner]);

  if (isSite) return <SitePage path={path} />;
  if (isTrial) return <PreviewStudio kind={trial![1] ?? "shopping"} />;
  if (isExplore) return <App />;
  if (isPartner) {
    return getPartnerToken()
      ? <PartnerDashboard onLogout={() => window.location.reload()} />
      : <PartnerLogin onAuthed={() => window.location.reload()} />;
  }
  if (authed === null) return <div className="pub-empty">불러오는 중…</div>;
  if (authed && isAdmin) return <OpsPage />;
  return authed
    ? <MemberDashboard onLogout={() => window.location.reload()} />
    : <Landing onAuthed={() => window.location.reload()} />;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <Root />
  </React.StrictMode>,
);
