import type { ReactNode } from "react";
import type { Declared } from "../types";

export const INITIAL_DECLARED: Declared = {
  age: 34, monthly_income: 1800, employment_months: 48, loan_amount: 9000, term_months: 36,
  active_loans: 1, monthly_obligations: 150, late_payments_12m: 0, has_default: false, stop_credit: false,
};

function Field({ label, children, span2 }: { label: string; children: ReactNode; span2?: boolean }) {
  return <label className={span2 ? "span2" : undefined}>{label}{children}</label>;
}

interface Props { value: Declared; onChange: (d: Declared) => void; onSubmit: () => void; busy: boolean; err: string; label: string }

/** Customer form: no credit score. The credit-history part is what the customer reads from their Credit Bureau extract. */
export default function DeclaredForm({ value: f, onChange, onSubmit, busy, err, label }: Props) {
  const num = (k: keyof Declared) => (
    <input type="number" required step="any" min={0} value={f[k] as number} onChange={e => onChange({ ...f, [k]: Number(e.target.value) })} />
  );
  const yn = (k: "has_default" | "stop_credit") => (
    <select value={String(f[k])} onChange={e => onChange({ ...f, [k]: e.target.value === "true" })}>
      <option value="false">No</option><option value="true">Yes</option>
    </select>
  );
  return (
    <div className="card">
      <form className="fields" onSubmit={e => { e.preventDefault(); onSubmit(); }}>
        <Field label="Age">{num("age")}</Field>
        <Field label="Monthly income (AZN)">{num("monthly_income")}</Field>
        <Field label="Employment (months)">{num("employment_months")}</Field>
        <Field label="Loan amount (AZN)">{num("loan_amount")}</Field>
        <Field label="Term (months)">
          <select value={f.term_months} onChange={e => onChange({ ...f, term_months: Number(e.target.value) })}>
            {[12, 24, 36, 48, 60, 84].map(t => <option key={t}>{t}</option>)}
          </select>
        </Field>
        <div className="span2 src"><b>Your Credit Bureau extract</b> (get it from Findoc or ASAN). Declared values are not verified until bank staff check them.</div>
        <Field label="Active loans">{num("active_loans")}</Field>
        <Field label="Monthly payments on them (AZN)">{num("monthly_obligations")}</Field>
        <Field label="Overdue payments, last 12 months">{num("late_payments_12m")}</Field>
        <Field label="Any past default / write-off">{yn("has_default")}</Field>
        <Field label="Stop-Kredit is active">{yn("stop_credit")}</Field>
        <div className="span2"><button className="btn" disabled={busy}>{label}</button><div className="msg">{err}</div></div>
      </form>
    </div>
  );
}
