import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useLang } from "../i18n";
import type { User } from "../types";

export default function Login({ onLogin, onBack, onRegister }: { onLogin: (u: User) => void; onBack: () => void; onRegister: () => void }) {
  const { T } = useLang();
  const [fin, setFin] = useState("");
  const [pw, setPw] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try { onLogin(await api.login(fin, pw)); }
    catch (x) { setErr((x as Error).message); }
    setBusy(false);
  };

  return (
    <div className="login-wrap">
      <form className="card login-card" onSubmit={submit}>
        <button type="button" className="linkbtn" onClick={onBack}>{T.back}</button>
        <div className="brand" style={{ color: "var(--ink)" }}>
          <div className="logo">CH</div><div>Caspian Horizon Bank<small style={{ color: "var(--muted)" }}>Credit Risk Intelligence</small></div>
        </div>
        <h2>{T.login_title}</h2>
        <div className="fields" style={{ display: "grid", gap: 12 }}>
          <label>{T.fin_label}
            <input value={fin} maxLength={7} autoComplete="username" required placeholder={T.fin_ph} onChange={e => setFin(e.target.value.toUpperCase())} />
          </label>
          <label>{T.pw_label}
            <input type="password" value={pw} autoComplete="current-password" required onChange={e => setPw(e.target.value)} />
          </label>
          <button className="btn" disabled={busy}>{busy ? T.signing : T.login_btn}</button>
          <div className="msg">{err}</div>
          <div className="src">{T.no_account} <button type="button" className="linkbtn" onClick={onRegister}>{T.to_register}</button></div>
        </div>
      </form>
    </div>
  );
}
