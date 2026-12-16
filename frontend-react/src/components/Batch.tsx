import { useRef, useState } from "react";
import { api } from "../api";
import type { BatchResponse } from "../types";
import { fmt, nice, pct } from "../format";
import AiPanel, { useExplain } from "./AiPanel";
import Summary from "./Summary";

export default function Batch({ batch, onResult }: { batch: BatchResponse | null; onResult: (b: BatchResponse) => void }) {
  const fileRef = useRef<HTMLInputElement>(null);
  const aiRef = useRef<HTMLDivElement>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [ai, explain] = useExplain();

  const run = async () => {
    setErr("");
    const file = fileRef.current?.files?.[0];
    if (!file) { setErr("Choose a CSV file first."); return; }
    setBusy(true);
    try { onResult(await api.batch(file)); } catch (e) { setErr((e as Error).message); }
    setBusy(false);
  };

  return (
    <section>
      <h1>Batch assessment</h1>
      <p className="sub">Check many applications at once instead of reviewing them by hand.</p>
      <div className="card">
        <div className="drop">
          <p style={{ marginTop: 0 }}>Upload a CSV (up to 5,000 rows)</p>
          <input type="file" ref={fileRef} accept=".csv,text/csv" />
          <p className="src">Columns: name, age, monthly_income, employment_months, credit_score, existing_monthly_debt, loan_amount, term_months, prior_default</p>
          <a className="btn ghost" href="/api/sample.csv" style={{ textDecoration: "none", display: "inline-block" }}>Download sample CSV</a>{" "}
          <button className="btn" onClick={run} disabled={busy}>{busy ? "Assessing…" : "Run batch"}</button>
        </div>
        <div className="msg">{err}</div>
      </div>
      {batch && (
        <>
          <Summary b={batch} />
          <div className="card">
            <h2>Applications <span className="muted" style={{ fontWeight: 400 }}>· press “Ask AI” for a plain-English explanation</span></h2>
            <div className="tw">
              <table>
                <thead><tr><th>#</th><th>Name</th><th>Income</th><th>Loan</th><th>PD</th><th>Decision</th><th>Basis</th><th></th></tr></thead>
                <tbody>
                  {batch.results.map(r => (
                    <tr key={r.id}>
                      <td>{r.id}</td><td>{r.applicant.name}</td><td>{fmt(r.applicant.monthly_income)}</td>
                      <td>{fmt(r.applicant.loan_amount)}</td><td>{pct(r.probability_of_default)}</td>
                      <td><span className={`pill ${r.decision}`}>{nice(r.decision)}</span></td><td>{r.decision_basis}</td>
                      <td><button className="btn ai" style={{ padding: "4px 12px" }}
                        onClick={() => { void explain(r.applicant); aiRef.current?.scrollIntoView({ behavior: "smooth", block: "center" }); }}>✦ Ask AI</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {batch.errors.length > 0 && <p className="msg">{batch.errors.length} row(s) skipped, e.g. row {batch.errors[0].row}: {batch.errors[0].error}</p>}
          </div>
          <div ref={aiRef}>{ai && <AiPanel state={ai} />}</div>
        </>
      )}
    </section>
  );
}
