import type {
  AdminUser, AiStatus, AiTest, Applicant, AuditVerify, BankDirectory, Compare, Declared, LoanRequestRow, MeStatus, PublicBanks, RegisterBody, Role, Assessment, AiText, AuditRow, BatchResponse, Health, ModelInfo, NewUser, Policy, Stats, User,
} from "./types";

let onUnauthorized: (() => void) | null = null;
/** App registers a callback so an expired session sends the user back to the login screen. */
export const setUnauthorizedHandler = (f: () => void) => { onUnauthorized = f; };

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, { credentials: "same-origin", ...init });
  if (r.status === 401 && !path.startsWith("/api/auth/")) onUnauthorized?.();
  if (!r.ok) {
    let msg = r.statusText;
    try {
      const j = await r.json();
      const d = j.detail;
      msg = typeof d === "string" ? d : Array.isArray(d) ? d.map((x: { msg: string }) => x.msg).join("; ") : d?.message ?? JSON.stringify(d);
    } catch { /* keep statusText */ }
    throw new Error(msg);
  }
  return r.json() as Promise<T>;
}

const send = (method: string, body: unknown): RequestInit => ({
  method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

export const api = {
  register: (b: RegisterBody) => req<User>("/api/auth/register", send("POST", b)),
  publicBanks: () => req<PublicBanks>("/api/public/banks"),
  meStatus: () => req<MeStatus>("/api/me/status"),
  meAssess: (d: Declared) => req<Assessment>("/api/me/assess", send("POST", d)),
  meExplain: (d: Declared) => req<AiText>("/api/me/explain", send("POST", d)),
  meCompare: (d: Declared) => req<Compare>("/api/me/banks/compare", send("POST", d)),
  meAdvice: (d: Declared) => req<AiText>("/api/me/banks/advice", send("POST", d)),
  meRequests: (declaration: Declared, bank_ids: string[], consent: boolean) =>
    req<{ recorded: number; transmitted: boolean; message: string }>("/api/me/loan-requests", send("POST", { declaration, bank_ids, consent })),
  sendPhoneCode: () => req<{ sent: boolean; expires_in: number; phone: string }>("/api/me/phone/send-code", { method: "POST" }),
  verifyPhoneCode: (code: string) => req<{ phone_verified: boolean }>("/api/me/phone/verify", send("POST", { code })),
  simaMock: () => req<{ identity_status: string }>("/api/me/identity/sima/mock-verify", { method: "POST" }),
  aiStatus: () => req<AiStatus>("/api/admin/ai/status"),
  aiTest: () => req<AiTest>("/api/admin/ai/test", { method: "POST" }),
  auditVerify: () => req<AuditVerify>("/api/admin/audit/verify"),
  login: (fin: string, password: string) => req<User>("/api/auth/login", send("POST", { fin, password })),
  logout: () => req<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),
  me: () => req<User>("/api/auth/me"),
  assess: (a: Applicant) => req<Assessment>("/api/assess", send("POST", a)),
  explain: (a: Applicant) => req<AiText>("/api/explain", send("POST", a)),
  batch: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<BatchResponse>("/api/batch", { method: "POST", body: fd });
  },
  policy: () => req<Policy>("/api/policy"),
  model: () => req<ModelInfo>("/api/model/info"),
  health: () => req<Health>("/api/health"),
  banks: () => req<BankDirectory>("/api/banks"),
  compare: (a: Applicant) => req<Compare>("/api/banks/compare", send("POST", a)),
  advice: (a: Applicant) => req<AiText>("/api/banks/advice", send("POST", a)),
  createRequests: (applicant: Applicant, bank_ids: string[], consent: boolean) =>
    req<{ recorded: number; transmitted: boolean; message: string }>("/api/loan-requests", send("POST", { applicant, bank_ids, consent })),
  requests: () => req<LoanRequestRow[]>("/api/loan-requests"),
  adminStats: () => req<Stats>("/api/admin/stats"),
  adminUsers: () => req<AdminUser[]>("/api/admin/users"),
  adminAudit: () => req<AuditRow[]>("/api/admin/audit?limit=200"),
  createUser: (u: NewUser) => req<{ fin: string }>("/api/admin/users", send("POST", u)),
  updateUser: (fin: string, patch: { active?: boolean; role?: Role; password?: string; identity_status?: "unverified" | "staff_verified"; data_status?: "none" | "self_declared" | "staff_checked" }) =>
    req<{ ok: boolean }>(`/api/admin/users/${fin}`, send("PATCH", patch)),
};
