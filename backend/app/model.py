"""ML layer. Trains on clearly labeled SYNTHETIC data at first start.
Two variants:
  staff    - uses a bank-internal credit score (300-850, demo scale)   -> staff tools
  declared - NO credit score; uses what a customer declares from the Credit Bureau extract -> customer flow
Gradient Boosting scores probability of default (PD); a Logistic Regression baseline gives readable factor weights."""
import numpy as np
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .rules import installment

VARIANTS = {
    "staff": {
        "features": ["age", "monthly_income", "employment_months", "credit_score", "dti", "loan_to_annual_income", "term_months", "prior_default"],
        "labels": {"age": "Age", "monthly_income": "Monthly income", "employment_months": "Employment length", "credit_score": "Credit score",
                   "dti": "Debt-to-income", "loan_to_annual_income": "Loan vs. annual income", "term_months": "Loan term", "prior_default": "Prior default"},
    },
    "declared": {
        "features": ["age", "monthly_income", "employment_months", "dti", "loan_to_annual_income", "term_months",
                     "active_loans", "late_payments_12m", "prior_default"],
        "labels": {"age": "Age", "monthly_income": "Monthly income", "employment_months": "Employment length", "dti": "Debt-to-income",
                   "loan_to_annual_income": "Loan vs. annual income", "term_months": "Loan term", "active_loans": "Active loans",
                   "late_payments_12m": "Overdue payments (12 months)", "prior_default": "Past default"},
    },
}
APPROVE_BELOW = 0.15
REVIEW_BELOW = 0.35
_state: dict = {}


def features(a: dict, variant: str = "staff") -> list[float]:
    inst = installment(a["loan_amount"], a["term_months"])
    dti = (a["existing_monthly_debt"] + inst) / a["monthly_income"]
    lti = a["loan_amount"] / (a["monthly_income"] * 12)
    if variant == "staff":
        return [a["age"], a["monthly_income"], a["employment_months"], a["credit_score"], dti, lti, a["term_months"], int(a["prior_default"])]
    return [a["age"], a["monthly_income"], a["employment_months"], dti, lti, a["term_months"],
            a["active_loans"], a["late_payments_12m"], int(a["prior_default"])]


def _synthetic(variant: str, n: int = 6000, seed: int = 42):
    rng = np.random.default_rng(seed if variant == "staff" else seed + 1)
    age = rng.integers(18, 71, n)
    income = np.clip(rng.lognormal(7.0, 0.45, n), 400, 8000)
    emp = np.minimum(rng.integers(0, 240, n), (age - 18) * 12)
    loan = income * rng.uniform(0.5, 10, n)
    term = rng.choice([12, 24, 36, 48, 60], n)
    prior = rng.random(n) < 0.06
    inst = np.array([installment(l, t) for l, t in zip(loan, term)])
    lti = loan / (income * 12)
    if variant == "staff":
        score = np.clip(rng.normal(660, 80, n), 300, 850)
        debt = income * rng.uniform(0, 0.4, n)
        dti = (debt + inst) / income
        z = (-2.6 + 3.5 * (dti - 0.3) - 0.009 * (score - 650) - 0.004 * np.minimum(emp, 60) + 1.5 * prior
             + 1.0 * (lti - 0.5) + rng.normal(0, 0.3, n))
        X = np.column_stack([age, income, emp, score, dti, lti, term, prior.astype(int)])
    else:
        active = np.clip(rng.poisson(1.3, n), 0, 8)
        late = np.clip(rng.poisson(0.35, n) + (prior * rng.integers(1, 4, n)), 0, 12)
        debt = np.where(active > 0, income * rng.uniform(0.02, 0.4, n), 0.0)
        dti = (debt + inst) / income
        z = (-2.9 + 3.5 * (dti - 0.3) - 0.004 * np.minimum(emp, 60) + 1.2 * prior + 1.0 * (lti - 0.5)
             + 0.55 * late + 0.12 * active + rng.normal(0, 0.3, n))
        X = np.column_stack([age, income, emp, dti, lti, term, active, late, prior.astype(int)])
    y = (rng.random(n) < 1 / (1 + np.exp(-z))).astype(int)
    return X, y


def train(variant: str = "staff") -> dict:
    X, y = _synthetic(variant)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)
    gb = GradientBoostingClassifier(random_state=42).fit(Xtr, ytr)
    lr = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)).fit(Xtr, ytr)
    _state[variant] = {"gb": gb, "lr": lr, "info": {
        "data": "synthetic (generated at startup, seeded) - NOT real customer data",
        "rows": int(len(y)), "default_rate": round(float(y.mean()), 4),
        "production_model": "GradientBoostingClassifier", "explainer_baseline": "LogisticRegression (standardized)",
        "auc_gradient_boosting": round(float(roc_auc_score(yte, gb.predict_proba(Xte)[:, 1])), 4),
        "auc_logistic_regression": round(float(roc_auc_score(yte, lr.predict_proba(Xte)[:, 1])), 4),
        "thresholds": {"approve_below_pd": APPROVE_BELOW, "manual_review_below_pd": REVIEW_BELOW},
        "features": VARIANTS[variant]["features"]}}
    return _state[variant]


def info(variant: str = "staff") -> dict:
    if variant not in _state:
        train(variant)
    return _state[variant]["info"]


def predict(a: dict, variant: str = "staff") -> tuple[float, list[dict]]:
    if variant not in _state:
        train(variant)
    st, v = _state[variant], VARIANTS[variant]
    x = np.array([features(a, variant)])
    pd_ = float(st["gb"].predict_proba(x)[0, 1])
    scaler, clf = st["lr"].steps[0][1], st["lr"].steps[1][1]
    contrib = clf.coef_[0] * scaler.transform(x)[0]
    top = np.argsort(-np.abs(contrib))[:3]
    factors = [{"feature": v["labels"][v["features"][i]], "effect": "raises risk" if contrib[i] > 0 else "lowers risk",
                "weight": round(float(abs(contrib[i])), 3)} for i in top]
    return pd_, factors
