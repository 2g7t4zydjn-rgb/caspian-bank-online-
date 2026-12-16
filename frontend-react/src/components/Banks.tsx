import { useEffect, useState } from "react";
import { api } from "../api";
import type { BankDirectory, Compare, Declared, Offer, OfferStatus, Applicant, Role } from "../types";
import { fmt, nice, pct } from "../format";
import AiPanel, { type AiState } from "./AiPanel";
import ApplicantForm, { INITIAL_APPLICANT } from "./ApplicantForm";
import DeclaredForm, { INITIAL_DECLARED } from "./DeclaredForm";
import { BankLogo } from "./BankMarquee";

const LABEL: Record<OfferStatus, string> = {
  likely: "Likely fit", possible: "Possible (review)", unlikely: "Unlikely", unverified: "Terms not verified",
};
const CLASS: Record<OfferStatus, string> = { likely: "APPROVED", possible: "MANUAL_REVIEW", unlikely: "DECLINED", unverified: "NEUTRAL" };

function productLine(o: Offer) {
  const p = o.product;
  if (p.max_amount === null) return `${p.name} · limits not verified - ask the bank`;
  return `${p.name} · up to ${fmt(p.max_amount)} AZN · up to ${p.max_term} months · from ${p.rate_from}% p.a.`;
}

export default function Banks({ role }: { role: Role }) {
  const customer = role === "customer";
  const [f, setF] = useState<Applicant>(INITIAL_APPLICANT);
  const [d, setD] = useState<Declared>(INITIAL_DECLARED);
  const [snap, setSnap] = useState<Applicant | Declared | null>(null);
  const [cmp, setCmp] = useState<Compare | null>(null);
  const [sel, setSel] = useState<string[]>([]);
  const [consent, setConsent] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [ai, setAi] = useState<AiState | null>(null);
  const [sent, setSent] = useState<{ ok: boolean; msg: string } | null>(null);
  const [dir, setDir] = useState<BankDirectory | null>(null);

  useEffect(() => { api.banks().then(setDir).catch(() => setDir(null)); }, []);

  const compare = async () => {
    setErr(""); setBusy(true); setSent(null); setAi(null);
    try {
      const c = customer ? await api.meCompare(d) : await api.compare(f);
      setCmp(c);
      setSnap(customer ? d : c.assessment.applicant);
      setSel(c.offers.filter(o => o.status === "likely" || o.status === "possible").map(o => o.bank_id));
    } catch (x) { setErr((x as Error).message); }
    setBusy(false);
  };
  const advise = async () => {
    setAi({ loading: true });
    try { setAi({ data: customer ? await api.meAdvice(snap as Declared) : await api.advice(snap as Applicant) }); } catch (x) { setAi({ error: (x as Error).message }); }
  };
  const send = async () => {
    setSent(null);
    try {
      const r = customer ? await api.meRequests(snap as Declared, sel, consent) : await api.createRequests(snap as Applicant, sel, consent);
      setSent({ ok: true, msg: r.message });
    } catch (x) { setSent({ ok: false, msg: (x as Error).message }); }
  };
  const toggle = (id: string) => setSel(s => (s.includes(id) ? s.filter(x => x !== id) : [...s, id]));

  return (
    <section>
      <h1>Bank offers</h1>
      <p className="sub">Compare consumer-loan offers of banks in Azerbaijan and record a request. Figures are advertised terms (checked {dir?.as_of ?? "…"}).</p>
      <div className="grid2">
        {customer
          ? <DeclaredForm value={d} onChange={setD} onSubmit={compare} busy={busy} err={err} label="Compare banks" />
          : <ApplicantForm value={f} onChange={setF} onSubmit={compare} busy={busy} err={err} label="Compare banks" />}
        <div>
          {!cmp && <div className="card muted">Enter the loan details and press “Compare banks”.</div>}
          {cmp && (
            <>
              <div className="card">
                <div className="verdict">
                  <div><b>Platform pre-screen</b><div className="muted">PD {pct(cmp.assessment.probability_of_default)} · instalment at platform rate ≈ {fmt(cmp.assessment.installment)} AZN/mo</div></div>
                  <span className={`pill ${cmp.assessment.decision}`}>{nice(cmp.assessment.decision)}</span>
                </div>
                <div className="src">An estimate from this platform's rules and demo model. Every bank makes its own decision with its own criteria.</div>
              </div>
              {ai ? <AiPanel title="AI offer advisor" state={ai} /> : (
                <div className="card ai-card"><span className="ai-badge">✦ AI offer advisor</span>
                  <div className="txt">Ask the AI which of these offers fits you best.</div>
                  <button className="btn ai" onClick={advise}>✦ Ask AI</button></div>
              )}
              {cmp.offers.map(o => (
                <div className="card offer" key={o.bank_id}>
                  <div className="verdict">
                    <span className="pick">
                      <input type="checkbox" aria-label={`Select ${o.name}`} checked={sel.includes(o.bank_id)} onChange={() => toggle(o.bank_id)} />
                      <BankLogo bank={{ id: o.bank_id, name: o.name }} />
                    </span>
                    <span className={`pill ${CLASS[o.status]}`}>{LABEL[o.status]}</span>
                  </div>
                  <div className="src" style={{ marginTop: 8 }}>{productLine(o)}</div>
                  {o.est_monthly_payment !== null && <div>≈ <b>{fmt(o.est_monthly_payment)} AZN</b>/month <span className="muted">at the lowest advertised rate (best case)</span></div>}
                  {o.reasons.map(r => <div className="msg" key={r}>{r}</div>)}
                  {o.notes.map(n => <div className="src" key={n}>{n}</div>)}
                  <div className="src">{o.sources.map((u, i) => <a key={u} href={u} target="_blank" rel="noreferrer">source {i + 1}</a>)}</div>
                </div>
              ))}
              <div className="card">
                <h2>Send a request</h2>
                <label className="consent">
                  <input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} />
                  I agree that my application data (name, income, loan details and the pre-screen result) is recorded for the selected banks.
                  This demo platform does not transmit it to any bank.
                </label>
                <button className="btn" disabled={!consent || sel.length === 0} onClick={send}>Record request for {sel.length} bank(s)</button>
                {sent && <div className={sent.ok ? "src" : "msg"} style={{ marginTop: 8 }}>{sent.msg}</div>}
              </div>
            </>
          )}
        </div>
      </div>
      {dir && (
        <div className="card basis">
          <h2>What banks base lending on <span className="muted" style={{ fontWeight: 400 }}>· only points with a public source</span></h2>
          {dir.basis.map(b => (
            <div className="rule" key={b.title} style={{ display: "block" }}>
              <b>{b.title}</b><div className="src" style={{ fontSize: 14 }}>{b.text}</div>
              <div className="src">{b.sources.map((u, i) => <a key={u} href={u} target="_blank" rel="noreferrer">source {i + 1}</a>)}</div>
            </div>
          ))}
          <div className="src" style={{ marginTop: 10 }}>Banks do not publish their internal score cut-offs, so none are shown here.</div>
        </div>
      )}
    </section>
  );
}
