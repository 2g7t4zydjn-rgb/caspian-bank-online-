import { useEffect, useState } from "react";
import { api } from "../api";
import type { Health, ModelInfo, Policy as PolicyT } from "../types";
import { fmt } from "../format";

export function Policy() {
  const [p, setP] = useState<PolicyT | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.policy().then(setP).catch(e => setErr((e as Error).message)); }, []);
  return (
    <section>
      <h1>Credit policy</h1><p className="sub">Loaded live from the backend.</p>
      <div className="card">
        {err && <span className="msg">{err}</span>}
        {p && (
          <div className="tw"><table>
            <thead><tr><th>Parameter</th><th>Value</th></tr></thead>
            <tbody>
              {Object.entries(p.params).map(([k, v]) => <tr key={k}><td>{k}</td><td>{v}</td></tr>)}
              <tr><td>ANNUAL_RATE</td><td>{p.annual_rate}</td></tr>
              <tr><td>PD approve below</td><td>{p.decision_bands.approve_below_pd}</td></tr>
              <tr><td>PD manual review below</td><td>{p.decision_bands.manual_review_below_pd}</td></tr>
            </tbody>
          </table></div>
        )}
      </div>
    </section>
  );
}

export function ModelAi() {
  const [d, setD] = useState<{ m: ModelInfo; h: Health } | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    Promise.all([api.model(), api.health()]).then(([m, h]) => setD({ m, h })).catch(e => setErr((e as Error).message));
  }, []);
  return (
    <section>
      <h1>Model &amp; AI</h1><p className="sub">What powers the decisions, and what the AI does.</p>
      {err && <span className="msg">{err}</span>}
      {d && (
        <>
          <div className="kpis">
            <div className="kpi"><small>AUC · gradient boosting</small><b>{d.m.auc_gradient_boosting}</b></div>
            <div className="kpi"><small>AUC · logistic baseline</small><b>{d.m.auc_logistic_regression}</b></div>
            <div className="kpi"><small>Training rows</small><b>{fmt(d.m.rows)}</b></div>
          </div>
          <div className="card">
            <b>Data:</b> {d.m.data}<br /><b>Production model:</b> {d.m.production_model}<br /><b>Explainer baseline:</b> {d.m.explainer_baseline}
          </div>
          <div className="card ai-card">
            <span className="ai-badge">✦ Generative AI</span>
            <p><b>Status:</b> {d.h.ai_configured ? "Connected — Claude writes explanations and summaries." : "Not connected — template text is shown. Set ANTHROPIC_API_KEY to enable."}</p>
            <p>What the AI does: explains each decision in plain English and summarizes batches for a credit committee. What it never does: approve, decline, or change a score.</p>
          </div>
        </>
      )}
    </section>
  );
}
