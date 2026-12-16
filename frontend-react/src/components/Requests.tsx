import { useEffect, useState } from "react";
import { api } from "../api";
import type { LoanRequestRow, Role } from "../types";
import { fmt, nice, pct } from "../format";

export default function Requests({ role }: { role: Role }) {
  const [rows, setRows] = useState<LoanRequestRow[] | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.requests().then(setRows).catch(e => setErr((e as Error).message)); }, []);
  const staff = role !== "customer";
  return (
    <section>
      <h1>{staff ? "Loan requests" : "My requests"}</h1>
      <p className="sub">Requests are recorded in this demo platform. They are not transmitted to the banks.</p>
      <div className="card">
        {err && <span className="msg">{err}</span>}
        {rows && rows.length === 0 && <span className="muted">No requests yet.</span>}
        {rows && rows.length > 0 && (
          <div className="tw"><table>
            <thead><tr><th>Time (UTC)</th>{staff && <th>Customer FIN</th>}<th>Bank</th><th>Applicant</th><th>Loan</th><th>Term</th><th>Pre-screen</th><th>Status</th></tr></thead>
            <tbody>{rows.map(r => (
              <tr key={r.id}><td>{r.ts}</td>{staff && <td>{r.customer_fin}</td>}<td>{r.bank}</td><td>{r.applicant_name}</td>
                <td>{fmt(r.loan_amount)}</td><td>{r.term_months} mo</td>
                <td><span className={`pill ${r.decision}`}>{nice(r.decision)}</span> {pct(r.pd)}</td><td>{r.status}</td></tr>
            ))}</tbody>
          </table></div>
        )}
      </div>
    </section>
  );
}
