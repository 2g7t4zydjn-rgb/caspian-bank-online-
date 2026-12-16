import { useState } from "react";
import { api } from "../api";
import type { Applicant, Assessment } from "../types";
import { fmt, nice, pct } from "../format";
import AiPanel, { useExplain, type AiState } from "./AiPanel";
import ApplicantForm, { INITIAL_APPLICANT } from "./ApplicantForm";


export function ResultView({ r, ai }: { r: Assessment; ai: AiState | null }) {
  const p = r.probability_of_default;
  return (
    <>
      <div className="card">
        <div className="verdict">
          <div><b>{r.applicant.name}</b><div className="muted">Instalment {fmt(r.installment)} AZN/mo · DTI {pct(r.dti)}</div></div>
          <span className={`pill ${r.decision}`}>{nice(r.decision)}</span>
        </div>
        <div className="meter" title="Probability of default"><i style={{ left: `${Math.min(p * 100, 100)}%` }} /></div>
        <div className="src">
          Probability of default: <b>{pct(p)}</b> · decided by {r.decision_basis === "policy" ? "policy rules" : "ML model"} · bands: &lt;15% approve, 15–35% review, ≥35% decline
        </div>
      </div>
      <div className="card">
        <h2>Step 1 · Policy rules</h2>
        {r.rule_checks.map(c => (
          <div className="rule" key={c.id}>
            <span className={`m ${c.passed ? "p" : "f"}`}>{c.passed ? "✓" : "✕"}</span>{c.name}
            <span className="v">{c.value} · need {c.requirement}</span>
          </div>
        ))}
      </div>
      <div className="card">
        <h2>Step 2 · Top risk factors</h2>
        <div className="chips">{r.key_factors.map(f => <span className="chip" key={f.feature}>{f.feature} — {f.effect}</span>)}</div>
      </div>
      {ai && <AiPanel state={ai} />}
    </>
  );
}

export default function Assess() {
  const [f, setF] = useState<Applicant>(INITIAL_APPLICANT);
  const [res, setRes] = useState<Assessment | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [ai, explain] = useExplain();

  const submit = async () => {
    setErr(""); setBusy(true);
    try { setRes(await api.assess(f)); void explain(f); }
    catch (x) { setErr((x as Error).message); }
    setBusy(false);
  };

  return (
    <section>
      <h1>Assess one applicant</h1>
      <p className="sub">Amounts in AZN. Rules and ML decide; the AI analyst explains.</p>
      <div className="grid2">
        <ApplicantForm value={f} onChange={setF} onSubmit={submit} busy={busy} err={err} label="Assess application" />
        <div>{res ? <ResultView r={res} ai={ai} /> : <div className="card muted">The decision will appear here.</div>}</div>
      </div>
    </section>
  );
}
