import { useEffect, useState } from "react";
import { api, setUnauthorizedHandler } from "./api";
import type { BatchResponse, User } from "./types";
import Overview from "./components/Overview";
import Assess from "./components/Assess";
import Batch from "./components/Batch";
import Landing from "./components/Landing";
import Login from "./components/Login";
import Register from "./components/Register";
import Admin from "./components/Admin";
import Banks from "./components/Banks";
import Requests from "./components/Requests";
import Eligibility from "./components/Eligibility";
import Verify from "./components/Verify";
import { Policy, ModelAi } from "./components/PolicyModel";

type View = "overview" | "assess" | "batch" | "banks" | "requests" | "verify" | "policy" | "model" | "admin";
type Screen = "landing" | "login" | "register";
const NAV_STAFF: [View, string][] = [
  ["overview", "▦ Portfolio overview"], ["assess", "✎ Assess one applicant"], ["batch", "⇪ Batch assessment"],
  ["banks", "⌂ Bank offers"], ["requests", "✉ Loan requests"], ["policy", "☰ Credit policy"], ["model", "◎ Model & AI"],
];
const NAV_CUSTOMER: [View, string][] = [
  ["overview", "▦ Home"], ["assess", "✎ Check my eligibility"], ["banks", "⌂ Bank offers"],
  ["verify", "✔ My verification"], ["requests", "✉ My requests"],
];

export default function App() {
  const [user, setUser] = useState<User | null | undefined>(undefined); // undefined = checking session
  const [screen, setScreen] = useState<Screen>("landing");
  const [view, setView] = useState<View>("overview");
  const [open, setOpen] = useState(false);
  const [batch, setBatch] = useState<BatchResponse | null>(null);

  useEffect(() => {
    setUnauthorizedHandler(() => { setUser(null); setScreen("login"); });
    api.me().then(setUser).catch(() => setUser(null));
  }, []);

  if (user === undefined) return <div className="login-wrap muted">Loading…</div>;
  if (user === null) {
    const enter = (u: User) => { setView("overview"); setUser(u); };
    if (screen === "login") return <Login onLogin={enter} onBack={() => setScreen("landing")} onRegister={() => setScreen("register")} />;
    if (screen === "register") return <Register onDone={enter} onBack={() => setScreen("landing")} onLogin={() => setScreen("login")} />;
    return <Landing onLogin={() => setScreen("login")} onRegister={() => setScreen("register")} />;
  }

  const customer = user.role === "customer";
  const go = (v: View) => { setView(v); setOpen(false); window.scrollTo(0, 0); };
  const logout = () => { void api.logout().finally(() => { setUser(null); setBatch(null); setScreen("landing"); }); };
  const base = customer ? NAV_CUSTOMER : NAV_STAFF;
  const nav = user.role === "admin" ? [...base, ["admin", "⚙ Admin panel"] as [View, string]] : base;

  return (
    <>
      <div className="top">
        <button onClick={() => setOpen(o => !o)} aria-label="Toggle menu">☰</button>
        <b>Caspian Horizon Bank</b><span className="ai-badge" style={{ marginLeft: "auto" }}>✦ AI</span>
      </div>
      <div className="app">
        <aside className={open ? "open" : ""}>
          <div className="brand"><div className="logo">CH</div><div>Caspian Horizon Bank<small>Credit Risk Intelligence</small></div></div>
          <nav>{nav.map(([v, label]) => <button key={v} className={view === v ? "on" : ""} onClick={() => go(v)}>{label}</button>)}</nav>
          <div className="user-chip">
            <b>{user.full_name}</b><br />{user.fin} · {user.role}<br />
            <button className="btn ghost" onClick={logout}>Log out</button>
          </div>
        </aside>
        <main>
          <div className="pipeline" aria-label="How a decision is made">
            <div className="step"><span>STEP 1</span><b>Policy rules</b><span>Deterministic bank rules. Any failure = decline.</span></div>
            <div className="step"><span>STEP 2</span><b>ML risk model</b><span>Gradient boosting estimates probability of default.</span></div>
            <div className="step ai"><span className="ai-badge">✦ Generative AI</span><b>AI credit analyst</b><span>Explains every decision and writes batch summaries. It never changes the decision.</span></div>
          </div>
          {view === "overview" && <Overview batch={batch} role={user.role} goBatch={() => go("batch")} goBanks={() => go("banks")} goAssess={() => go("assess")} goVerify={() => go("verify")} />}
          {view === "assess" && (customer ? <Eligibility /> : <Assess />)}
          {view === "batch" && !customer && <Batch batch={batch} onResult={setBatch} />}
          {view === "banks" && <Banks role={user.role} />}
          {view === "requests" && <Requests role={user.role} />}
          {view === "verify" && customer && <Verify />}
          {view === "policy" && !customer && <Policy />}
          {view === "model" && !customer && <ModelAi />}
          {view === "admin" && user.role === "admin" && <Admin me={user.fin} />}
        </main>
      </div>
    </>
  );
}
