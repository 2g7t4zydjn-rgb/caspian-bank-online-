"""Bank credit policy: hard rules. If any rule fails, the application is declined,
no matter what the ML model says. Policy is deterministic and auditable."""

ANNUAL_RATE = 0.14  # flat product rate used for installment math
RULE_COUNT = 8

PARAMS = {
    "MIN_AGE": 18,
    "MAX_AGE": 70,
    "MIN_INCOME": 500,            # AZN / month
    "MIN_EMPLOYMENT_MONTHS": 6,
    "MIN_CREDIT_SCORE": 550,
    "MAX_DTI": 0.50,              # (existing debt + new installment) / income
    "MIN_LOAN": 500,
    "MAX_LOAN": 50_000,
    "MAX_LOAN_TO_ANNUAL_INCOME": 1.0,
}


def installment(loan_amount: float, term_months: int, annual_rate: float = ANNUAL_RATE) -> float:
    r = annual_rate / 12
    return loan_amount * r / (1 - (1 + r) ** -term_months)


def evaluate(a: dict, inst: float) -> list[dict]:
    p = PARAMS
    dti = (a["existing_monthly_debt"] + inst) / a["monthly_income"]
    lti = a["loan_amount"] / (a["monthly_income"] * 12)
    checks = [
        ("R1", "Applicant age", f"{p['MIN_AGE']}-{p['MAX_AGE']} years",
         a["age"], p["MIN_AGE"] <= a["age"] <= p["MAX_AGE"]),
        ("R2", "Monthly income", f">= {p['MIN_INCOME']} AZN",
         a["monthly_income"], a["monthly_income"] >= p["MIN_INCOME"]),
        ("R3", "Employment length", f">= {p['MIN_EMPLOYMENT_MONTHS']} months",
         a["employment_months"], a["employment_months"] >= p["MIN_EMPLOYMENT_MONTHS"]),
        ("R4", "Credit score", f">= {p['MIN_CREDIT_SCORE']}",
         a["credit_score"], a["credit_score"] >= p["MIN_CREDIT_SCORE"]),
        ("R5", "Debt-to-income (after loan)", f"<= {int(p['MAX_DTI'] * 100)}%",
         f"{dti:.0%}", dti <= p["MAX_DTI"]),
        ("R6", "Loan amount", f"{p['MIN_LOAN']}-{p['MAX_LOAN']} AZN",
         a["loan_amount"], p["MIN_LOAN"] <= a["loan_amount"] <= p["MAX_LOAN"]),
        ("R7", "Loan vs. annual income", f"<= {p['MAX_LOAN_TO_ANNUAL_INCOME']:.0f}x",
         f"{lti:.2f}x", lti <= p["MAX_LOAN_TO_ANNUAL_INCOME"]),
        ("R8", "Prior default", "none allowed",
         "yes" if a["prior_default"] else "no", not a["prior_default"]),
    ]
    return [{"id": i, "name": n, "requirement": req, "value": v, "passed": bool(ok)}
            for i, n, req, v, ok in checks]


def evaluate_declared(d: dict, inst: float) -> list[dict]:
    """Rules for customers: based on data they declared from their credit bureau extract (no credit score)."""
    p = PARAMS
    dti = (d["existing_monthly_debt"] + inst) / d["monthly_income"]
    lti = d["loan_amount"] / (d["monthly_income"] * 12)
    checks = [
        ("R1", "Applicant age", f"{p['MIN_AGE']}-{p['MAX_AGE']} years", d["age"], p["MIN_AGE"] <= d["age"] <= p["MAX_AGE"]),
        ("R2", "Monthly income", f">= {p['MIN_INCOME']} AZN", d["monthly_income"], d["monthly_income"] >= p["MIN_INCOME"]),
        ("R3", "Employment length", f">= {p['MIN_EMPLOYMENT_MONTHS']} months", d["employment_months"],
         d["employment_months"] >= p["MIN_EMPLOYMENT_MONTHS"]),
        ("R4", "Overdue payments (last 12 months)", "<= 2", d["late_payments_12m"], d["late_payments_12m"] <= 2),
        ("R5", "Debt-to-income (after loan)", f"<= {int(p['MAX_DTI'] * 100)}%", f"{dti:.0%}", dti <= p["MAX_DTI"]),
        ("R6", "Loan amount", f"{p['MIN_LOAN']}-{p['MAX_LOAN']} AZN", d["loan_amount"], p["MIN_LOAN"] <= d["loan_amount"] <= p["MAX_LOAN"]),
        ("R7", "Loan vs. annual income", f"<= {p['MAX_LOAN_TO_ANNUAL_INCOME']:.0f}x", f"{lti:.2f}x", lti <= p["MAX_LOAN_TO_ANNUAL_INCOME"]),
        ("R8", "Past default / write-off", "none", "yes" if d["prior_default"] else "no", not d["prior_default"]),
        ("R9", "Stop-Kredit (remote loans)", "not active", "active" if d["stop_credit"] else "off", not d["stop_credit"]),
    ]
    return [{"id": i, "name": n, "requirement": req, "value": v, "passed": bool(ok)} for i, n, req, v, ok in checks]
