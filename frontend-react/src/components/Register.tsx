import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useLang } from "../i18n";
import type { User } from "../types";

export default function Register({ onDone, onBack, onLogin }: { onDone: (u: User) => void; onBack: () => void; onLogin: () => void }) {
  const { T } = useLang();
  const [f, setF] = useState({ full_name: "", fin: "", phone: "+994 ", password: "", password2: "", adult: false, consent: false });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr("");
    if (f.password !== f.password2) { setErr(T.pw_mismatch); return; }
    setBusy(true);
    try {
      const { password2: _ignored, ...body } = f;
      void _ignored;
      onDone(await api.register(body));
    } catch (x) { setErr((x as Error).message); }
    setBusy(false);
  };

  return (
    <div className="login-wrap">
      <form className="card login-card" onSubmit={submit} style={{ maxWidth: 440 }}>
        <button type="button" className="linkbtn" onClick={onBack}>{T.back}</button>
        <h2>{T.reg_title}</h2>
        <div className="fields" style={{ display: "grid", gap: 12 }}>
          <label>{T.name_label}<input value={f.full_name} required minLength={3} autoComplete="name" onChange={e => setF({ ...f, full_name: e.target.value })} /></label>
          <label>{T.fin_label}<input value={f.fin} required maxLength={7} minLength={7} placeholder={T.fin_ph} onChange={e => setF({ ...f, fin: e.target.value.toUpperCase() })} /></label>
          <label>{T.phone_label}<input value={f.phone} required inputMode="tel" autoComplete="tel" onChange={e => setF({ ...f, phone: e.target.value })} /></label>
          <label>{T.pw_label}<input type="password" value={f.password} required minLength={10} autoComplete="new-password" placeholder={T.pw_hint} onChange={e => setF({ ...f, password: e.target.value })} /></label>
          <label>{T.pw2_label}<input type="password" value={f.password2} required minLength={10} autoComplete="new-password" onChange={e => setF({ ...f, password2: e.target.value })} /></label>
          <label className="consent"><input type="checkbox" checked={f.adult} onChange={e => setF({ ...f, adult: e.target.checked })} />{T.adult}</label>
          <label className="consent"><input type="checkbox" checked={f.consent} onChange={e => setF({ ...f, consent: e.target.checked })} />{T.consent}</label>
          <button className="btn" disabled={busy || !f.adult || !f.consent}>{busy ? T.creating : T.reg_btn}</button>
          <div className="msg">{err}</div>
          <div className="src">{T.reg_note}</div>
          <div className="src">{T.have_account} <button type="button" className="linkbtn" onClick={onLogin}>{T.to_login}</button></div>
        </div>
      </form>
    </div>
  );
}
