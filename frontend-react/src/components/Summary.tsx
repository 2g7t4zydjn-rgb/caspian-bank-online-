import type { BatchResponse } from "../types";
import { fmt, pct } from "../format";
import AiPanel from "./AiPanel";

export default function Summary({ b }: { b: BatchResponse }) {
  const s = b.summary, t = s.total || 1;
  return (
    <>
      <div className="kpis">
        <div className="kpi"><small>Applications</small><b>{fmt(s.total)}</b></div>
        <div className="kpi"><small>Approval rate</small><b>{pct(s.approval_rate)}</b></div>
        <div className="kpi"><small>Average PD</small><b>{pct(s.avg_pd)}</b></div>
        <div className="kpi"><small>Approved amount</small><b>{fmt(s.approved_amount)} ₼</b></div>
      </div>
      <AiPanel title="AI portfolio summary" state={{ data: b.ai_summary }} />
      <div className="card">
        <h2>Decision mix</h2>
        <div className="bar">
          <div style={{ width: `${(s.approved / t) * 100}%`, background: "var(--ok)" }} />
          <div style={{ width: `${(s.manual_review / t) * 100}%`, background: "#f0b429" }} />
          <div style={{ width: `${(s.declined / t) * 100}%`, background: "#e5484d" }} />
        </div>
        <div className="legend">
          <span>● Approved {s.approved}</span><span>● Manual review {s.manual_review}</span><span>● Declined {s.declined}</span>
        </div>
        <h2 style={{ marginTop: 18 }}>Top decline reasons</h2>
        {s.top_decline_reasons.length === 0 && <span className="muted">None</span>}
        {s.top_decline_reasons.map(([k, v]) => <div className="rule" key={k}>{k}<span className="v">{v}</span></div>)}
      </div>
    </>
  );
}
