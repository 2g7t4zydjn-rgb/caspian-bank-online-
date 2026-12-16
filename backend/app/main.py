import csv
import io
import os
import random
import secrets
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from . import ai, auth, banks, crypto, db, identity, model, rules, sms

MAX_BATCH_ROWS = 5000
ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "frontend-react" / "dist"
PROD = auth.PROD


@asynccontextmanager
async def lifespan(_: FastAPI):
    if not db.is_pg():      # PostgreSQL schema + roles are created by `python -m app.db init` (owner account)
        db.init()
    auth.bootstrap_admin()
    yield


# No CORS middleware on purpose: the UI is served from the same origin (or via the Vite dev proxy).
app = FastAPI(title="Caspian Horizon Bank - Credit Risk AI", version="3.0.0", lifespan=lifespan,
              docs_url=None if PROD else "/docs", redoc_url=None, openapi_url=None if PROD else "/openapi.json")

CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; "
       "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.update({"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                         "Referrer-Policy": "no-referrer", "Permissions-Policy": "camera=(), microphone=(), geolocation=()"})
    host = (request.url.hostname or "").lower()
    if PROD and not (host == "localhost" or host.endswith(".localhost") or host in ("127.0.0.1", "::1")):
        # never on localhost: a browser would remember it and then refuse plain-http local development
        resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return resp


# ---------- models ----------
class Applicant(BaseModel):
    name: str = "Applicant"
    age: int = Field(ge=1, le=120)
    monthly_income: float = Field(gt=0)
    employment_months: int = Field(ge=0)
    credit_score: int = Field(ge=300, le=850)
    existing_monthly_debt: float = Field(ge=0)
    loan_amount: float = Field(gt=0)
    term_months: int = Field(ge=6, le=120)
    prior_default: bool = False


class Declared(BaseModel):
    """What a customer declares from their Credit Bureau (AKB) extract. No credit score."""
    age: int = Field(ge=1, le=120)
    monthly_income: float = Field(gt=0)
    employment_months: int = Field(ge=0)
    loan_amount: float = Field(gt=0)
    term_months: int = Field(ge=6, le=120)
    active_loans: int = Field(ge=0, le=50)
    monthly_obligations: float = Field(ge=0)
    late_payments_12m: int = Field(ge=0, le=100)
    has_default: bool = False
    stop_credit: bool = False


def _decide(checks: list[dict], pd_: float) -> tuple[str, str]:
    if any(not c["passed"] for c in checks):
        return "DECLINED", "policy"
    if pd_ < model.APPROVE_BELOW:
        return "APPROVED", "model"
    if pd_ < model.REVIEW_BELOW:
        return "MANUAL_REVIEW", "model"
    return "DECLINED", "model"


def assess(a: dict) -> dict:
    inst = rules.installment(a["loan_amount"], a["term_months"])
    checks = rules.evaluate(a, inst)
    pd_, factors = model.predict(a)
    decision, basis = _decide(checks, pd_)
    return {"applicant": a, "installment": round(inst, 2),
            "dti": round((a["existing_monthly_debt"] + inst) / a["monthly_income"], 4),
            "rule_checks": checks, "probability_of_default": round(pd_, 4),
            "decision": decision, "decision_basis": basis, "key_factors": factors}


def declared_applicant(d: Declared, name: str) -> dict:
    x = d.model_dump()
    return {"name": name, "age": x["age"], "monthly_income": x["monthly_income"], "employment_months": x["employment_months"],
            "loan_amount": x["loan_amount"], "term_months": x["term_months"], "existing_monthly_debt": x["monthly_obligations"],
            "prior_default": x["has_default"], "active_loans": x["active_loans"], "late_payments_12m": x["late_payments_12m"],
            "stop_credit": x["stop_credit"]}


def assess_declared(a: dict) -> dict:
    inst = rules.installment(a["loan_amount"], a["term_months"])
    checks = rules.evaluate_declared(a, inst)
    pd_, factors = model.predict(a, "declared")
    decision, basis = _decide(checks, pd_)
    return {"applicant": a, "installment": round(inst, 2),
            "dti": round((a["existing_monthly_debt"] + inst) / a["monthly_income"], 4),
            "rule_checks": checks, "probability_of_default": round(pd_, 4),
            "decision": decision, "decision_basis": basis, "key_factors": factors}


def summarize(results: list[dict]) -> dict:
    n = len(results)
    cnt = Counter(r["decision"] for r in results)
    reasons = Counter()
    for r in results:
        if r["decision"] == "DECLINED":
            failed = [c["name"] for c in r["rule_checks"] if not c["passed"]]
            reasons.update(failed or ["Model risk (PD too high)"])
    return {"total": n, "approved": cnt["APPROVED"], "manual_review": cnt["MANUAL_REVIEW"], "declined": cnt["DECLINED"],
            "approval_rate": round(cnt["APPROVED"] / n, 4) if n else 0,
            "avg_pd": round(sum(r["probability_of_default"] for r in results) / n, 4) if n else 0,
            "approved_amount": round(sum(r["applicant"]["loan_amount"] for r in results if r["decision"] == "APPROVED"), 2),
            "top_decline_reasons": reasons.most_common(5)}


def save_assessments(user_id: int, results: list[dict]) -> None:
    for r in results:
        db.insert("INSERT INTO assessments(ts, user_id, applicant_name, loan_amount, pd, decision, basis) VALUES (?,?,?,?,?,?,?)",
                  (db.now(), user_id, r["applicant"]["name"], r["applicant"]["loan_amount"],
                   r["probability_of_default"], r["decision"], r["decision_basis"]))


def fin_map(ids) -> dict:
    ids = sorted({i for i in ids if i is not None})
    if not ids:
        return {}
    rows = db.q("SELECT id, fin_enc FROM users WHERE id IN (" + ",".join(["?"] * len(ids)) + ")", tuple(ids))
    return {r["id"]: crypto.decrypt(r["fin_enc"]) for r in rows}


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "?"


# ---------- public ----------
@app.get("/api/health")
def health():
    return {"status": "ok", "ai_configured": bool(os.getenv("ANTHROPIC_API_KEY"))}


@app.get("/api/public/banks")
def public_banks():
    return {"banks": [{"id": b["id"], "name": b["name"]} for b in banks.BANKS], "rules": rules.RULE_COUNT}


# ---------- auth ----------
class LoginIn(BaseModel):
    fin: str = Field(max_length=32)
    password: str = Field(max_length=128)


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=3, max_length=80)
    fin: str = Field(max_length=32)
    phone: str = Field(max_length=32)
    password: str = Field(max_length=128)
    adult: bool
    consent: bool


@app.post("/api/auth/register", status_code=201)
def register(b: RegisterIn, request: Request, response: Response):
    auth.limit(f"register-ip:{client_ip(request)}", int(os.getenv("REGISTER_LIMIT_PER_HOUR", "5")), 3600)
    if not (b.adult and b.consent):
        raise HTTPException(422, "You must confirm that you are 18+ and accept the data-processing notice")
    uid = auth.create_user(b.fin, b.full_name, "customer", b.password, b.phone)   # validates FIN, phone, name, password
    db.audit(uid, "registered")
    user = auth.public(auth.find_by_id(uid))
    auth.set_session(response, user)
    return user


@app.post("/api/auth/login")
def login(b: LoginIn, request: Request, response: Response):
    ip = client_ip(request)
    auth.limit(f"login-ip:{ip}", int(os.getenv("LOGIN_LIMIT_PER_10MIN", "30")), 600)
    user = auth.authenticate(b.fin, b.password)
    auth.set_session(response, user)
    db.audit(user["id"], "login", ip)
    return user


@app.post("/api/auth/logout")
def logout(response: Response, user: dict = Depends(auth.current_user)):
    response.delete_cookie(auth.COOKIE, path="/")
    db.audit(user["id"], "logout")
    return {"ok": True}


@app.get("/api/auth/me")
def me(user: dict = Depends(auth.current_user)):
    return user


# ---------- staff credit assessment (uses the bank-internal credit score) ----------
@app.get("/api/policy")
def policy(_: dict = Depends(auth.staff_only)):
    return {"currency": "AZN", "annual_rate": rules.ANNUAL_RATE, "params": rules.PARAMS,
            "decision_bands": {"approve_below_pd": model.APPROVE_BELOW, "manual_review_below_pd": model.REVIEW_BELOW}}


@app.get("/api/model/info")
def model_info(_: dict = Depends(auth.staff_only)):
    return {**model.info(), "customer_model": model.info("declared")}


@app.post("/api/assess")
def assess_one(a: Applicant, user: dict = Depends(auth.staff_only)):
    r = assess(a.model_dump())
    save_assessments(user["id"], [r])
    db.audit(user["id"], "assess", r["decision"])
    return r


@app.post("/api/explain")
def explain_one(a: Applicant, user: dict = Depends(auth.staff_only)):
    auth.limit(f"explain:{user['id']}", 60, 3600)  # protects the GenAI quota
    return ai.explain(assess(a.model_dump()))      # re-assessed server-side: the AI only explains a genuine result


@app.post("/api/batch")
async def assess_batch(file: UploadFile = File(...), user: dict = Depends(auth.staff_only)):
    auth.limit(f"batch:{user['id']}", 20, 3600)
    raw = (await file.read(5_000_000)).decode("utf-8-sig", errors="replace")
    results, errors = [], []
    for i, row in enumerate(csv.DictReader(io.StringIO(raw)), start=2):
        if len(results) + len(errors) >= MAX_BATCH_ROWS:
            errors.append({"row": i, "error": f"Row limit {MAX_BATCH_ROWS} reached; rest ignored"})
            break
        clean = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k}
        if not clean.get("name"):
            clean.pop("name", None)
        try:
            a = Applicant(**clean)
        except ValidationError as e:
            err = e.errors()[0]
            errors.append({"row": i, "error": f"{'.'.join(map(str, err['loc']))}: {err['msg']}"})
            continue
        r = assess(a.model_dump())
        r["id"] = len(results) + 1
        results.append(r)
    if not results:
        raise HTTPException(400, detail={"message": "No valid rows found", "errors": errors[:10]})
    save_assessments(user["id"], results)
    db.audit(user["id"], "batch", f"{len(results)} rows")
    s = summarize(results)
    return {"summary": s, "ai_summary": ai.summarize_batch(s), "results": results, "errors": errors[:20]}


@app.get("/api/sample.csv", response_class=PlainTextResponse)
def sample_csv(_: dict = Depends(auth.staff_only)):
    rng = random.Random(7)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["name", "age", "monthly_income", "employment_months", "credit_score", "existing_monthly_debt",
                "loan_amount", "term_months", "prior_default"])
    for i in range(1, 31):
        inc = rng.choice([450, 700, 900, 1200, 1600, 2200, 3000])
        w.writerow([f"Applicant {i:02d}", rng.randint(19, 62), inc, rng.choice([3, 8, 18, 36, 72, 120]), rng.randint(480, 800),
                    round(inc * rng.uniform(0, 0.35)), round(inc * rng.uniform(1, 12), -2), rng.choice([12, 24, 36, 48, 60]),
                    "true" if rng.random() < 0.05 else "false"])
    return PlainTextResponse(out.getvalue(), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=sample_applications.csv"})


# ---------- bank directory + staff marketplace tools ----------
class LoanRequestIn(BaseModel):
    applicant: Applicant
    bank_ids: list[str] = Field(min_length=1, max_length=len(banks.BANKS))
    consent: bool


def _validated_bank_ids(ids: list[str]) -> list[str]:
    ids = sorted(set(ids))
    if any(i not in banks.BY_ID for i in ids):
        raise HTTPException(422, "Unknown bank")
    return ids


def _store_requests(user_id: int, ids: list[str], r: dict) -> None:
    a = r["applicant"]
    for i in ids:
        db.insert("INSERT INTO loan_requests(ts, customer_id, bank_id, applicant_name, loan_amount, term_months, decision, pd, consent)"
                  " VALUES (?,?,?,?,?,?,?,?,1)",
                  (db.now(), user_id, i, a["name"], a["loan_amount"], a["term_months"], r["decision"], r["probability_of_default"]))


_NOT_SENT = {"transmitted": False, "message": "Recorded in this demo platform. Requests are NOT transmitted to the banks."}


@app.get("/api/banks")
def list_banks(_: dict = Depends(auth.current_user)):
    return {"as_of": banks.AS_OF, "banks": [{k: b[k] for k in ("id", "name", "verified", "product", "notes", "sources")}
                                            for b in banks.BANKS], "basis": banks.BASIS}


def _compare(r: dict) -> dict:
    return {"as_of": banks.AS_OF, "assessment": r, "offers": banks.prescreen(r["applicant"], r)}


def _advice(c: dict) -> dict:
    a = c["assessment"]["applicant"]
    facts = {"platform_decision": c["assessment"]["decision"], "pd": c["assessment"]["probability_of_default"],
             "requested_amount": a["loan_amount"], "term_months": a["term_months"],
             "offers": [{k: o[k] for k in ("name", "status", "reasons", "est_monthly_payment")} | {"rate_from": o["product"]["rate_from"]}
                        for o in c["offers"]]}
    return ai.compare_advice(facts)


@app.post("/api/banks/compare")
def compare_banks(a: Applicant, user: dict = Depends(auth.staff_only)):
    db.audit(user["id"], "compare_banks")
    return _compare(assess(a.model_dump()))


@app.post("/api/banks/advice")
def bank_advice(a: Applicant, user: dict = Depends(auth.staff_only)):
    auth.limit(f"explain:{user['id']}", 60, 3600)
    return _advice(_compare(assess(a.model_dump())))


@app.post("/api/loan-requests", status_code=201)
def create_loan_requests(b: LoanRequestIn, user: dict = Depends(auth.staff_only)):
    if not b.consent:
        raise HTTPException(422, "Consent is required before a request can be recorded")
    ids = _validated_bank_ids(b.bank_ids)
    auth.limit(f"loanreq:{user['id']}", 10, 3600)
    _store_requests(user["id"], ids, assess(b.applicant.model_dump()))
    db.audit(user["id"], "loan_request", f"{len(ids)} bank(s)")
    return {"recorded": len(ids), **_NOT_SENT}


@app.get("/api/loan-requests")
def list_loan_requests(user: dict = Depends(auth.current_user)):
    if user["role"] == "customer":
        rows = db.q("SELECT * FROM loan_requests WHERE customer_id=? ORDER BY id DESC LIMIT 200", (user["id"],))
    else:
        rows = db.q("SELECT * FROM loan_requests ORDER BY id DESC LIMIT 500")
    fins = fin_map(r["customer_id"] for r in rows)
    return [{"id": r["id"], "ts": r["ts"], "customer_fin": fins.get(r["customer_id"], "?"), "bank": banks.BY_ID[r["bank_id"]]["name"],
             "applicant_name": r["applicant_name"], "loan_amount": r["loan_amount"], "term_months": r["term_months"],
             "decision": r["decision"], "pd": r["pd"], "status": "recorded (demo, not transmitted)"} for r in rows]


# ---------- customer flow (/api/me/*): no credit score, identity + declared bureau data ----------
class DeclaredRequestIn(BaseModel):
    declaration: Declared
    bank_ids: list[str] = Field(min_length=1, max_length=len(banks.BANKS))
    consent: bool


def _readiness(u: dict) -> list[str]:
    missing = []
    if u["identity_status"] not in ("staff_verified", "sima_verified"):
        missing.append("identity verification")
    if sms.enabled() and not u["phone_verified"]:
        missing.append("phone verification")
    if u["data_status"] == "none":
        missing.append("credit data declaration")
    return missing


@app.get("/api/me/status")
def me_status(user: dict = Depends(auth.customer_only)):
    missing = _readiness(user)
    row = auth.find_by_id(user["id"])
    return {"identity_status": user["identity_status"], "data_status": user["data_status"], "missing": missing,
            "can_request": not missing, "phone_verified": user["phone_verified"], "sms_mode": sms.PROVIDER,
            "phone_masked": auth.mask_phone(row),
            "providers": {"sima": identity.sima_status(), "mygov": identity.mygov_status()}}


class CodeIn(BaseModel):
    code: str = Field(min_length=4, max_length=8, pattern=r"^\d+$")


@app.post("/api/me/phone/send-code")
def me_phone_send(user: dict = Depends(auth.customer_only)):
    return sms.start(user)


@app.post("/api/me/phone/verify")
def me_phone_verify(b: CodeIn, user: dict = Depends(auth.customer_only)):
    return sms.check(user, b.code)


@app.post("/api/me/identity/sima/mock-verify")
def sima_mock(user: dict = Depends(auth.customer_only)):
    st = identity.sima_status()
    if st["mode"] == "live":
        raise HTTPException(501, st["note"])
    if not identity.mock_allowed():
        raise HTTPException(404, "Not available")
    identity.apply_result(user["id"], identity.IdentityResult("mock", "mock-" + secrets.token_hex(4), user["fin"], user["full_name"]))
    return {"identity_status": "sima_verified", "note": st["note"]}


def _save_declaration(user: dict, d: Declared) -> None:
    db.insert("INSERT INTO declarations(ts, user_id, active_loans, monthly_obligations, late_payments_12m, has_default, stop_credit)"
              " VALUES (?,?,?,?,?,?,?)", (db.now(), user["id"], d.active_loans, d.monthly_obligations, d.late_payments_12m,
                                          int(d.has_default), int(d.stop_credit)))
    if user["data_status"] == "none":
        db.x("UPDATE users SET data_status='self_declared' WHERE id=?", (user["id"],))


@app.post("/api/me/assess")
def me_assess(d: Declared, user: dict = Depends(auth.customer_only)):
    r = assess_declared(declared_applicant(d, user["full_name"]))
    _save_declaration(user, d)
    save_assessments(user["id"], [r])
    db.audit(user["id"], "assess_declared", r["decision"])
    return r


@app.post("/api/me/explain")
def me_explain(d: Declared, user: dict = Depends(auth.customer_only)):
    auth.limit(f"explain:{user['id']}", 60, 3600)
    return ai.explain(assess_declared(declared_applicant(d, user["full_name"])))


@app.post("/api/me/banks/compare")
def me_compare(d: Declared, user: dict = Depends(auth.customer_only)):
    db.audit(user["id"], "compare_banks")
    return _compare(assess_declared(declared_applicant(d, user["full_name"])))


@app.post("/api/me/banks/advice")
def me_advice(d: Declared, user: dict = Depends(auth.customer_only)):
    auth.limit(f"explain:{user['id']}", 60, 3600)
    return _advice(_compare(assess_declared(declared_applicant(d, user["full_name"]))))


@app.post("/api/me/loan-requests", status_code=201)
def me_loan_requests(b: DeclaredRequestIn, user: dict = Depends(auth.customer_only)):
    if not b.consent:
        raise HTTPException(422, "Consent is required before a request can be recorded")
    missing = _readiness(user)
    if missing:
        raise HTTPException(403, detail={"message": "Before you can send a request you need: " + ", ".join(missing) + ".", "missing": missing})
    ids = _validated_bank_ids(b.bank_ids)
    auth.limit(f"loanreq:{user['id']}", 10, 3600)
    _save_declaration(user, b.declaration)
    _store_requests(user["id"], ids, assess_declared(declared_applicant(b.declaration, user["full_name"])))
    db.audit(user["id"], "loan_request", f"{len(ids)} bank(s)")
    return {"recorded": len(ids), **_NOT_SENT}


# ---------- admin panel API ----------
class NewUser(BaseModel):
    fin: str = Field(max_length=32)
    full_name: str = Field(min_length=2, max_length=80)
    role: Literal["admin", "officer", "customer"] = "officer"
    password: str = Field(max_length=128)
    phone: str | None = Field(default=None, max_length=32)


class UserPatch(BaseModel):
    active: bool | None = None
    role: Literal["admin", "officer", "customer"] | None = None
    password: str | None = Field(default=None, max_length=128)
    identity_status: Literal["unverified", "staff_verified"] | None = None
    data_status: Literal["none", "self_declared", "staff_checked"] | None = None


@app.get("/api/admin/users")
def admin_users(_: dict = Depends(auth.admin_only)):
    out = []
    for u in db.q("SELECT * FROM users ORDER BY id"):
        p = auth.public(u)
        out.append({"fin": p["fin"], "full_name": p["full_name"], "role": p["role"], "active": bool(u["active"]),
                    "created_at": u["created_at"], "phone": auth.mask_phone(u), "phone_verified": bool(u["phone_verified"]),
                    "identity_status": u["identity_status"], "data_status": u["data_status"]})
    return out


@app.post("/api/admin/users", status_code=201)
def admin_create_user(b: NewUser, admin: dict = Depends(auth.admin_only)):
    uid = auth.create_user(b.fin, b.full_name, b.role, b.password, b.phone)
    db.audit(admin["id"], "user_created", f"user#{uid} ({b.role})")
    return {"fin": auth.norm_fin(b.fin), "role": b.role}


@app.patch("/api/admin/users/{fin}")
def admin_update_user(fin: str, b: UserPatch, admin: dict = Depends(auth.admin_only)):
    try:
        fin = auth.norm_fin(fin)
    except ValueError as e:
        raise HTTPException(422, str(e))
    u = auth.find_by_fin(fin)
    if not u:
        raise HTTPException(404, "User not found")
    uid = u["id"]
    if uid == admin["id"] and (b.active is False or b.role not in (None, "admin")):
        raise HTTPException(400, "You cannot deactivate or demote your own account")
    if b.active is not None:
        db.x("UPDATE users SET active=? WHERE id=?", (int(b.active), uid))
        db.audit(admin["id"], "user_active_changed", f"user#{uid} -> {b.active}")
    if b.role is not None:
        db.x("UPDATE users SET role=? WHERE id=?", (b.role, uid))
        db.audit(admin["id"], "user_role_changed", f"user#{uid} -> {b.role}")
    if b.password is not None:
        auth.check_password_policy(b.password)
        db.x("UPDATE users SET pw_hash=?, failed_attempts=0, locked_until=0 WHERE id=?", (auth.hash_pw(b.password), uid))
        db.audit(admin["id"], "password_reset", f"user#{uid}")
    if b.identity_status is not None:
        db.x("UPDATE users SET identity_status=? WHERE id=?", (b.identity_status, uid))
        db.audit(admin["id"], "identity_status_changed", f"user#{uid} -> {b.identity_status}")
    if b.data_status is not None:
        db.x("UPDATE users SET data_status=? WHERE id=?", (b.data_status, uid))
        db.audit(admin["id"], "data_status_changed", f"user#{uid} -> {b.data_status}")
    return {"ok": True}


@app.get("/api/admin/stats")
def admin_stats(_: dict = Depends(auth.admin_only)):
    by = {r["decision"]: r["n"] for r in db.q("SELECT decision, COUNT(*) AS n FROM assessments GROUP BY decision")}
    one = lambda sql, a=(): db.q(sql, a, one=True)["n"]  # noqa: E731
    cutoff = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    rows = db.q("SELECT id, ts, user_id, applicant_name, loan_amount, pd, decision, basis FROM assessments ORDER BY id DESC LIMIT 20")
    fins = fin_map(r["user_id"] for r in rows)
    recent = [{"id": r["id"], "ts": r["ts"], "user_fin": fins.get(r["user_id"], "?"), "applicant_name": r["applicant_name"],
               "loan_amount": r["loan_amount"], "pd": r["pd"], "decision": r["decision"], "basis": r["basis"]} for r in rows]
    return {"assessments_total": sum(by.values()), "by_decision": by,
            "users_total": one("SELECT COUNT(*) AS n FROM users"), "users_active": one("SELECT COUNT(*) AS n FROM users WHERE active=1"),
            "logins_24h": one("SELECT COUNT(*) AS n FROM audit WHERE action='login' AND ts >= ?", (cutoff,)),
            "failed_logins_24h": one("SELECT COUNT(*) AS n FROM audit WHERE action='login_failed' AND ts >= ?", (cutoff,)),
            "recent_assessments": recent}


@app.get("/api/admin/audit")
def admin_audit(limit: int = 100, _: dict = Depends(auth.admin_only)):
    limit = max(1, min(limit, 500))
    rows = db.q("SELECT id, ts, user_id, action, detail FROM audit ORDER BY id DESC LIMIT ?", (limit,))
    fins = fin_map(r["user_id"] for r in rows)
    return [{"id": r["id"], "ts": r["ts"], "user_fin": fins.get(r["user_id"]), "action": r["action"], "detail": r["detail"]} for r in rows]


@app.get("/api/admin/audit/verify")
def admin_audit_verify(_: dict = Depends(auth.admin_only)):
    return db.verify_audit()


@app.get("/api/admin/ai/status")
def admin_ai_status(_: dict = Depends(auth.admin_only)):
    return ai.status()


@app.post("/api/admin/ai/test")
def admin_ai_test(user: dict = Depends(auth.admin_only)):
    auth.limit(f"aitest:{user['id']}", 10, 3600)
    r = ai.test_connection()
    db.audit(user["id"], "ai_test", "ok" if r["ok"] else "failed")
    return r


# ---------- frontend ----------
if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
else:
    @app.get("/")
    def no_frontend():
        return {"detail": "Frontend not built. Run: cd frontend-react && npm install && npm run build"}
