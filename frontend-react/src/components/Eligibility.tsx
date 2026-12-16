import { useState } from "react";
import { api } from "../api";
import type { Assessment, Declared } from "../types";
import { ResultView } from "./Assess";
import DeclaredForm, { INITIAL_DECLARED } from "./DeclaredForm";
import { type AiState } from "./AiPanel";

export default function Eligibility() {
  const [d, setD] = useState<Declared>(INITIAL_DECLARED);
  const [res, setRes] = useState<Assessment | null>(null);
  const [ai, setAi] = useState<AiState | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setErr(""); setBusy(true); setAi({ loading: true });
    try {
      setRes(await api.meAssess(d));
      api.meExplain(d).then(x => setAi({ data: x })).catch(e => setAi({ error: (e as Error).message }));
    } catch (x) { setErr((x as Error).message); setAi(null); }
    setBusy(false);
  };

  return (
    <section>
      <h1>Check my eligibility</h1>
      <p className="sub">Rules and an ML model estimate your chances; the AI explains. This is an estimate: every bank decides for itself.</p>
      <div className="grid2">
        <DeclaredForm value={d} onChange={setD} onSubmit={submit} busy={busy} err={err} label="Check eligibility" />
        <div>{res ? <ResultView r={res} ai={ai} /> : <div className="card muted">The result will appear here.</div>}</div>
      </div>
    </section>
  );
}
