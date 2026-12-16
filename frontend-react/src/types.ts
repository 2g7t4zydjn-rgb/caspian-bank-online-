export type Decision = "APPROVED" | "MANUAL_REVIEW" | "DECLINED";

export interface Applicant {
  name: string;
  age: number;
  monthly_income: number;
  employment_months: number;
  credit_score: number;
  existing_monthly_debt: number;
  loan_amount: number;
  term_months: number;
  prior_default: boolean;
}
export interface RuleCheck { id: string; name: string; requirement: string; value: string | number; passed: boolean }
export interface Factor { feature: string; effect: string; weight: number }
export interface Assessment {
  id?: number;
  applicant: Applicant;
  installment: number;
  dti: number;
  rule_checks: RuleCheck[];
  probability_of_default: number;
  decision: Decision;
  decision_basis: "policy" | "model";
  key_factors: Factor[];
}
export interface AiText { text: string; source: "claude" | "template"; model: string | null }
export interface Summary {
  total: number; approved: number; manual_review: number; declined: number;
  approval_rate: number; avg_pd: number; approved_amount: number;
  top_decline_reasons: [string, number][];
}
export interface BatchResponse {
  summary: Summary;
  ai_summary: AiText;
  results: Assessment[];
  errors: { row: number; error: string }[];
}
export interface Policy {
  currency: string; annual_rate: number; params: Record<string, number>;
  decision_bands: { approve_below_pd: number; manual_review_below_pd: number };
}
export interface ModelInfo {
  data: string; rows: number; default_rate: number; production_model: string; explainer_baseline: string;
  auc_gradient_boosting: number; auc_logistic_regression: number;
}
export interface Health { status: string; ai_configured: boolean }

export type IdentityStatus = "unverified" | "staff_verified" | "sima_verified";
export type DataStatus = "none" | "self_declared" | "staff_checked" | "mygov_verified";
export interface User { id: number; fin: string; full_name: string; role: Role; identity_status: IdentityStatus; data_status: DataStatus }
export interface AdminUser {
  fin: string; full_name: string; role: Role; active: boolean; created_at: string; phone: string | null; phone_verified: boolean;
  identity_status: IdentityStatus; data_status: DataStatus;
}
export interface AuditRow { id: number; ts: string; user_fin: string | null; action: string; detail: string | null }
export interface RecentAssessment {
  id: number; ts: string; user_fin: string; applicant_name: string; loan_amount: number;
  pd: number; decision: string; basis: string;
}
export interface Stats {
  assessments_total: number; by_decision: Record<string, number>;
  users_total: number; users_active: number; logins_24h: number; failed_logins_24h: number;
  recent_assessments: RecentAssessment[];
}
export interface NewUser { fin: string; full_name: string; role: Role; password: string; phone?: string }

export type Role = "admin" | "officer" | "customer";
export interface BankProduct { name: string; max_amount: number | null; max_term: number | null; rate_from: number | null }
export interface BankInfo { id: string; name: string; verified: boolean; product: BankProduct; notes: string[]; sources: string[] }
export interface BasisItem { title: string; text: string; sources: string[] }
export interface BankDirectory { as_of: string; banks: BankInfo[]; basis: BasisItem[] }
export type OfferStatus = "likely" | "possible" | "unlikely" | "unverified";
export interface Offer {
  bank_id: string; name: string; verified: boolean; status: OfferStatus; reasons: string[];
  product: BankProduct; est_monthly_payment: number | null; notes: string[]; sources: string[];
}
export interface Compare { as_of: string; assessment: Assessment; offers: Offer[] }
export interface LoanRequestRow {
  id: number; ts: string; customer_fin: string; bank: string; applicant_name: string;
  loan_amount: number; term_months: number; decision: string; pd: number; status: string;
}

export interface Declared {
  age: number; monthly_income: number; employment_months: number; loan_amount: number; term_months: number;
  active_loans: number; monthly_obligations: number; late_payments_12m: number; has_default: boolean; stop_credit: boolean;
}
export interface MeStatus {
  identity_status: IdentityStatus; data_status: DataStatus; missing: string[]; can_request: boolean;
  phone_verified: boolean; sms_mode: string; phone_masked: string | null;
  providers: { sima: { mode: string; connected: boolean; note: string }; mygov: { connected: boolean; note: string } };
}
export interface RegisterBody { full_name: string; fin: string; phone: string; password: string; adult: boolean; consent: boolean }
export interface PublicBanks { banks: { id: string; name: string }[]; rules: number }
export interface AuditVerify { ok: boolean; checked: number; first_bad_id: number | null }

export interface AiStatus { configured: boolean; model: string; last_ok: string | null; last_error: { at: string; message: string } | null }
export interface AiTest { ok: boolean; model: string; message: string }
