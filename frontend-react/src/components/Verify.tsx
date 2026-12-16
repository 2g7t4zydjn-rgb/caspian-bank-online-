import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import type { MeStatus } from "../types";

const ID_TEXT: Record<string, string> = {
  unverified: "Not verified. Bank staff must confirm your identity before you can send requests to banks.",
  staff_verified: "Confirmed by bank staff.",
  sima_verified: "Confirmed with SİMA (demo simulation).",
};
const DATA_TEXT: Record<string, string> = {
  none: "No credit data yet. Fill in “Check my eligibility” with the figures from your Credit Bureau extract.",
  self_declared: "Declared by you. Not independently verified.",
  staff_checked: "Checked by bank staff against your extract.",
  mygov_verified: "Verified through myGov.",
};

function PhoneCard({ st, reload }: { st: MeStatus; reload: () => void }) {
  const [code, setCode] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  if (st.sms_mode === "off") {
    return <div className="card"><h2>Phone <span className="pill NEUTRAL">not required</span></h2><p>SMS verification is not enabled on this server.</p></div>;
  }
  if (st.phone_verified) {
    return <div className="card"><h2>Phone <span className="pill APPROVED">done</span></h2><p>{st.phone_masked} is verified.</p></div>;
  }
  const send = async () => {
    setBusy(true); setMsg("");
    try { const r = await api.sendPhoneCode(); setMsg(`A 6-digit code was sent to ${r.phone}. It is valid for ${Math.round(r.expires_in / 60)} minutes.`); }
    catch (e) { setMsg((e as Error).message); }
    setBusy(false);
  };
  const verify = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setMsg("");
    try { await api.verifyPhoneCode(code); setCode(""); reload(); } catch (x) { setMsg((x as Error).message); }
    setBusy(false);
  };
  return (
    <div className="card">
      <h2>Phone <span className="pill MANUAL_REVIEW">pending</span></h2>
      <p>Confirm that {st.phone_masked} is yours with a one-time code.</p>
      {st.sms_mode === "console" && <p className="src">Demo mode: nothing is sent. The code is printed in the server terminal.</p>}
      <p><button className="btn ghost" onClick={send} disabled={busy}>Send code</button></p>
      <form onSubmit={verify} style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <input inputMode="numeric" autoComplete="one-time-code" maxLength={6} placeholder="6-digit code" value={code}
          onChange={e => setCode(e.target.value.replace(/\D/g, ""))} style={{ maxWidth: 160 }} />
        <button className="btn" disabled={busy || code.length < 4}>Confirm</button>
      </form>
      {msg && <p className="src" style={{ marginTop: 8 }}>{msg}</p>}
    </div>
  );
}

export default function Verify() {
  const [st, setSt] = useState<MeStatus | null>(null);
  const [err, setErr] = useState("");
  const load = useCallback(() => { api.meStatus().then(setSt).catch(e => setErr((e as Error).message)); }, []);
  useEffect(load, [load]);
  if (err) return <span className="msg">{err}</span>;
  if (!st) return <span className="muted">Loading…</span>;
  const idOk = st.identity_status !== "unverified";
  const dataOk = st.data_status !== "none";
  return (
    <section>
      <h1>My verification</h1>
      <p className="sub">You can record requests for banks once your identity is confirmed and you have declared your credit data.</p>
      <div className="grid2">
        <div className="card">
          <h2>Identity <span className={`pill ${idOk ? "APPROVED" : "MANUAL_REVIEW"}`}>{idOk ? "done" : "pending"}</span></h2>
          <p>{ID_TEXT[st.identity_status]}</p>
          <div className="src"><b>SİMA:</b> {st.providers.sima.note}</div>
          {st.providers.sima.mode === "mock" && (
            <p><button className="btn ghost" onClick={() => api.simaMock().then(load).catch(e => setErr((e as Error).message))}>Simulate SİMA KYC (demo)</button></p>
          )}
        </div>
        <div className="card">
          <h2>Credit data <span className={`pill ${dataOk ? "APPROVED" : "MANUAL_REVIEW"}`}>{dataOk ? "done" : "pending"}</span></h2>
          <p>{DATA_TEXT[st.data_status]}</p>
          <div className="src"><b>myGov:</b> {st.providers.mygov.note}</div>
        </div>
      </div>
      <PhoneCard st={st} reload={load} />
      <div className="card">
        {st.can_request ? <b>You can record bank requests.</b>
          : <span>Still needed: <b>{st.missing.join(", ")}</b>.</span>}
      </div>
    </section>
  );
}
