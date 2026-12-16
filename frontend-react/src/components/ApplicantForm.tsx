import type { ReactNode } from "react";
import type { Applicant } from "../types";

export const INITIAL_APPLICANT: Applicant = {
  name: "Leyla Aliyeva", age: 34, credit_score: 690, monthly_income: 1800, employment_months: 48,
  existing_monthly_debt: 150, loan_amount: 9000, term_months: 36, prior_default: false,
};

function Field({ label, children, span2 }: { label: string; children: ReactNode; span2?: boolean }) {
  return <label className={span2 ? "span2" : undefined}>{label}{children}</label>;
}

interface Props { value: Applicant; onChange: (a: Applicant) => void; onSubmit: () => void; busy: boolean; err: string; label: string }

export default function ApplicantForm({ value: f, onChange, onSubmit, busy, err, label }: Props) {
  const num = (k: keyof Applicant) => (
    <input type="number" required step="any" value={f[k] as number} onChange={e => onChange({ ...f, [k]: Number(e.target.value) })} />
  );
  return (
    <div className="card">
      <form className="fields" onSubmit={e => { e.preventDefault(); onSubmit(); }}>
        <Field label="Applicant name" span2><input value={f.name} onChange={e => onChange({ ...f, name: e.target.value })} /></Field>
        <Field label="Age">{num("age")}</Field>
        <Field label="Credit score">{num("credit_score")}</Field>
        <Field label="Monthly income">{num("monthly_income")}</Field>
        <Field label="Employment (months)">{num("employment_months")}</Field>
        <Field label="Existing monthly debt">{num("existing_monthly_debt")}</Field>
        <Field label="Loan amount">{num("loan_amount")}</Field>
        <Field label="Term">
          <select value={f.term_months} onChange={e => onChange({ ...f, term_months: Number(e.target.value) })}>
            {[12, 24, 36, 48, 60, 84].map(t => <option key={t}>{t}</option>)}
          </select>
        </Field>
        <Field label="Prior default">
          <select value={String(f.prior_default)} onChange={e => onChange({ ...f, prior_default: e.target.value === "true" })}>
            <option value="false">No</option><option value="true">Yes</option>
          </select>
        </Field>
        <div className="span2"><button className="btn" disabled={busy}>{label}</button><div className="msg">{err}</div></div>
      </form>
    </div>
  );
}
