import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import type { AdminUser, AiStatus, AiTest, AuditRow, NewUser, Role, Stats } from "../types";
import { fmt, nice, pct } from "../format";

function useLoad<T>(fn: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null);
  const [err, setErr] = useState("");
  const load = useCallback(() => { fn().then(setData).catch(e => setErr((e as Error).message)); }, [fn]);
  useEffect(load, [load]);
  return { data, err, load };
}

function StatsTab() {
  const { data: s, err } = useLoad<Stats>(api.adminStats);
  if (err) return <span className="msg">{err}</span>;
  if (!s) return <span className="muted">Loading…</span>;
  return (
    <>
      <div className="kpis">
        <div className="kpi"><small>Assessments stored</small><b>{fmt(s.assessments_total)}</b></div>
        <div className="kpi"><small>Active users</small><b>{s.users_active} / {s.users_total}</b></div>
        <div className="kpi"><small>Logins (24h)</small><b>{s.logins_24h}</b></div>
        <div className="kpi"><small>Failed logins (24h)</small><b>{s.failed_logins_24h}</b></div>
      </div>
      <div className="card">
        <h2>Decisions to date</h2>
        <div className="chips">
          {Object.entries(s.by_decision).map(([k, v]) => <span key={k} className={`pill ${k}`}>{nice(k)}: {v}</span>)}
          {Object.keys(s.by_decision).length === 0 && <span className="muted">No assessments yet.</span>}
        </div>
      </div>
      <div className="card">
        <h2>Latest assessments</h2>
        <div className="tw"><table>
          <thead><tr><th>Time (UTC)</th><th>Officer</th><th>Applicant</th><th>Loan</th><th>PD</th><th>Decision</th></tr></thead>
          <tbody>{s.recent_assessments.map(r => (
            <tr key={r.id}><td>{r.ts}</td><td>{r.user_fin}</td><td>{r.applicant_name}</td><td>{fmt(r.loan_amount)}</td>
              <td>{pct(r.pd)}</td><td><span className={`pill ${r.decision}`}>{nice(r.decision)}</span></td></tr>
          ))}</tbody>
        </table></div>
      </div>
    </>
  );
}

function UsersTab({ me }: { me: string }) {
  const { data: users, err, load } = useLoad<AdminUser[]>(api.adminUsers);
  const [f, setF] = useState<NewUser>({ fin: "", full_name: "", role: "officer", password: "", phone: "" });
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const act = async (fn: () => Promise<unknown>, ok: string) => {
    setMsg("");
    try { await fn(); setMsg(ok); load(); } catch (e) { setMsg((e as Error).message); }
  };
  const create = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true);
    const body: NewUser = { ...f, phone: f.phone?.trim() || undefined };
    await act(async () => { await api.createUser(body); setF({ fin: "", full_name: "", role: "officer", password: "", phone: "" }); }, "User created.");
    setBusy(false);
  };
  const small = { padding: "4px 10px" };

  return (
    <>
      <div className="card">
        <h2>Create user</h2>
        <p className="src">Customers can also register themselves on the public page. Create staff accounts here.</p>
        <form className="fields" onSubmit={create}>
          <label>FIN<input value={f.fin} maxLength={7} required onChange={e => setF({ ...f, fin: e.target.value.toUpperCase() })} /></label>
          <label>Full name<input value={f.full_name} required minLength={2} onChange={e => setF({ ...f, full_name: e.target.value })} /></label>
          <label>Role
            <select value={f.role} onChange={e => setF({ ...f, role: e.target.value as Role })}>
              <option value="officer">Officer</option><option value="customer">Customer</option><option value="admin">Admin</option>
            </select>
          </label>
          <label>Phone (optional)<input value={f.phone ?? ""} inputMode="tel" placeholder="+994 50 123 45 67" onChange={e => setF({ ...f, phone: e.target.value })} /></label>
          <label className="span2">Initial password (min 10)<input type="password" value={f.password} required minLength={10} autoComplete="new-password"
            onChange={e => setF({ ...f, password: e.target.value })} /></label>
          <div className="span2"><button className="btn" disabled={busy}>Create user</button></div>
        </form>
        <div className="msg">{msg}</div>
      </div>
      <div className="card">
        <h2>Users</h2>
        {err && <span className="msg">{err}</span>}
        <div className="tw"><table>
          <thead><tr><th>FIN</th><th>Name</th><th>Phone</th><th>Role</th><th>Identity</th><th>Credit data</th><th>Status</th><th></th></tr></thead>
          <tbody>{users?.map(u => (
            <tr key={u.fin}>
              <td>{u.fin}</td><td>{u.full_name}</td><td>{u.phone ? `${u.phone}${u.phone_verified ? " ✓" : ""}` : "-"}</td><td>{u.role}</td>
              <td><span className={`pill ${u.identity_status === "unverified" ? "MANUAL_REVIEW" : "APPROVED"}`}>{u.identity_status.replace("_", " ")}</span></td>
              <td><span className={`pill ${u.data_status === "none" ? "NEUTRAL" : u.data_status === "self_declared" ? "MANUAL_REVIEW" : "APPROVED"}`}>{u.data_status.replace("_", " ")}</span></td>
              <td><span className={`pill ${u.active ? "APPROVED" : "DECLINED"}`}>{u.active ? "active" : "disabled"}</span></td>
              <td>
                {u.role === "customer" && (
                  <>
                    <button className="btn ghost" style={small}
                      onClick={() => act(() => api.updateUser(u.fin, { identity_status: u.identity_status === "unverified" ? "staff_verified" : "unverified" }),
                        "Identity status updated.")}>{u.identity_status === "unverified" ? "Confirm identity" : "Revoke identity"}</button>{" "}
                    {u.data_status !== "none" && (
                      <button className="btn ghost" style={small} disabled={u.data_status === "staff_checked"}
                        onClick={() => act(() => api.updateUser(u.fin, { data_status: "staff_checked" }), "Credit data marked as checked.")}>Mark data checked</button>
                    )}{" "}
                  </>
                )}
                <button className="btn ghost" style={small} disabled={u.fin === me}
                  onClick={() => act(() => api.updateUser(u.fin, { active: !u.active }), u.active ? "User disabled." : "User enabled.")}>
                  {u.active ? "Disable" : "Enable"}</button>{" "}
                <button className="btn ghost" style={small}
                  onClick={() => {
                    const p = window.prompt(`New password for ${u.fin} (min 10 characters):`);
                    if (p) void act(() => api.updateUser(u.fin, { password: p }), "Password reset.");
                  }}>Reset password</button>
              </td>
            </tr>
          ))}</tbody>
        </table></div>
        <p className="src">“Confirm identity”: check the person's ID card first. Phone numbers are shown masked.</p>
      </div>
    </>
  );
}

function AuditTab() {
  const { data, err } = useLoad<AuditRow[]>(api.adminAudit);
  const [v, setV] = useState<string>("");
  const verify = async () => {
    try {
      const r = await api.auditVerify();
      setV(r.ok ? `Integrity OK: ${r.checked} entries form an unbroken chain.` : `TAMPERING DETECTED at entry #${r.first_bad_id} (of ${r.checked}).`);
    } catch (e) { setV((e as Error).message); }
  };
  return (
    <div className="card">
      <h2>Audit log <span className="muted" style={{ fontWeight: 400 }}>· latest 200 events</span></h2>
      <p><button className="btn ghost" onClick={verify}>Verify log integrity</button> <span className={v.startsWith("TAMPER") ? "msg" : "src"}>{v}</span></p>
      {err && <span className="msg">{err}</span>}
      <div className="tw"><table>
        <thead><tr><th>#</th><th>Time (UTC)</th><th>User</th><th>Action</th><th>Detail</th></tr></thead>
        <tbody>{data?.map(r => <tr key={r.id}><td>{r.id}</td><td>{r.ts}</td><td>{r.user_fin ?? "-"}</td><td>{r.action}</td><td>{r.detail}</td></tr>)}</tbody>
      </table></div>
    </div>
  );
}

function AiTab() {
  const { data: st, err, load } = useLoad<AiStatus>(api.aiStatus);
  const [res, setRes] = useState<AiTest | null>(null);
  const [busy, setBusy] = useState(false);
  const test = async () => {
    setBusy(true); setRes(null);
    try { setRes(await api.aiTest()); load(); } catch (e) { setRes({ ok: false, model: st?.model ?? "", message: (e as Error).message }); }
    setBusy(false);
  };
  return (
    <div className="card ai-card">
      <span className="ai-badge">✦ Generative AI</span>
      {err && <p className="msg">{err}</p>}
      {st && (
        <>
          <p><b>Status:</b> {st.configured ? `API key is set. Model: ${st.model}` : "No API key. The app shows template text instead of Claude's explanations."}</p>
          {st.last_ok && <p className="src">Last successful call: {st.last_ok} UTC</p>}
          {st.last_error && <p className="msg">Last error ({st.last_error.at} UTC): {st.last_error.message}</p>}
        </>
      )}
      <p><button className="btn ai" onClick={test} disabled={busy}>{busy ? "Testing…" : "✦ Test AI connection"}</button></p>
      {res && <p className={res.ok ? "src" : "msg"}>{res.ok ? "Connected. " : "Not connected. "}{res.message}</p>}
      <p className="src">To connect: put <code>ANTHROPIC_API_KEY=your-key</code> in <code>backend/.env</code> (or the server's <code>.env</code>) and restart the backend. The key is never shown in this panel.</p>
    </div>
  );
}

type Tab = "overview" | "users" | "audit" | "ai";
export default function Admin({ me }: { me: string }) {
  const [tab, setTab] = useState<Tab>("overview");
  return (
    <section>
      <h1>Admin panel</h1><p className="sub">Users, activity and the audit trail.</p>
      <div className="tabs">
        {(["overview", "users", "audit", "ai"] as Tab[]).map(t => (
          <button key={t} className={`btn ghost${tab === t ? " on" : ""}`} onClick={() => setTab(t)}>{t === "ai" ? "AI" : t[0].toUpperCase() + t.slice(1)}</button>
        ))}
      </div>
      {tab === "overview" && <StatsTab />}
      {tab === "users" && <UsersTab me={me} />}
      {tab === "audit" && <AuditTab />}
      {tab === "ai" && <AiTab />}
    </section>
  );
}
