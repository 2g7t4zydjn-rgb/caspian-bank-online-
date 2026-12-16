"""GenAI layer. The LLM EXPLAINS and SUMMARIZES - it never makes or changes a decision.
Decisions come only from policy rules + the ML model. Without ANTHROPIC_API_KEY (or on any
API error) a deterministic template is used and the response says so (source='template')."""
import json
import logging
import os
import re
from datetime import datetime, timezone

log = logging.getLogger("chb.ai")
_state: dict = {"last_ok": None, "last_error": None}
_KEY_RE = re.compile(r"sk-ant-[A-Za-z0-9_\-]+")
MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
SYSTEM = (
    "You are the credit-risk analyst assistant at Caspian Horizon Bank. The decision has already "
    "been made by policy rules and an ML model; you never change it. Use ONLY the facts provided. "
    "Write plain English for a loan officer, at most 4 sentences, no markdown. Mention which policy "
    "rules failed (if any) and the main risk factors. If the case is MANUAL_REVIEW, say what the officer should verify."
)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _redact(text: str) -> str:
    return _KEY_RE.sub("[redacted]", text)[:300]


def _client():
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key:
        return None
    try:
        import anthropic
        return anthropic.Anthropic(api_key=key)
    except ImportError:
        return None


def _ask(prompt: str, max_tokens: int = 400, system: str = SYSTEM) -> str | None:
    c = _client()
    if c is None:
        return None
    try:
        msg = c.messages.create(model=MODEL, max_tokens=max_tokens, system=system,
                                messages=[{"role": "user", "content": prompt}])
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()
        _state["last_ok"], _state["last_error"] = _now(), None
        return text or None
    except Exception as e:  # never break the app, but never hide the reason either
        err = f"{type(e).__name__}: {_redact(str(e))}"
        _state["last_error"] = {"at": _now(), "message": err}
        log.warning("GenAI call failed: %s", err)
        return None


def status() -> dict:
    return {"configured": bool(os.getenv("ANTHROPIC_API_KEY")), "model": MODEL,
            "last_ok": _state["last_ok"], "last_error": _state["last_error"]}


def test_connection() -> dict:
    """Makes one tiny real call so an admin can see whether the key, model name and billing work."""
    if not os.getenv("ANTHROPIC_API_KEY"):
        return {"ok": False, "model": MODEL, "message": "ANTHROPIC_API_KEY is not set on the server."}
    if _client() is None:
        return {"ok": False, "model": MODEL, "message": "The 'anthropic' Python package is not installed."}
    text = _ask("Reply with the single word OK.", max_tokens=10, system="You are a connectivity check.")
    if text:
        return {"ok": True, "model": MODEL, "message": f"Claude answered: {text[:40]}"}
    err = _state["last_error"]
    return {"ok": False, "model": MODEL, "message": err["message"] if err else "The model returned no text."}


def explain(r: dict) -> dict:
    facts = {k: r[k] for k in ("applicant", "installment", "dti", "probability_of_default",
                               "decision", "decision_basis", "key_factors")}
    facts["applicant"] = {k: v for k, v in r["applicant"].items() if k != "name"}  # personal data is never sent to the LLM
    facts["failed_rules"] = [c["name"] + f" (value {c['value']}, requirement {c['requirement']})"
                             for c in r["rule_checks"] if not c["passed"]]
    text = _ask("Explain this credit decision:\n" + json.dumps(facts, default=str))
    if text:
        return {"text": text, "source": "claude", "model": MODEL}
    failed = facts["failed_rules"]
    pd_ = r["probability_of_default"]
    if failed:
        text = "Declined by policy: " + "; ".join(failed) + f". Estimated default probability is {pd_:.1%}."
    else:
        f = ", ".join(f"{x['feature']} ({x['effect']})" for x in r["key_factors"])
        text = (f"All policy rules passed. The model estimates a {pd_:.1%} default probability "
                f"-> {r['decision']}. Main factors: {f}.")
    return {"text": text, "source": "template", "model": None}


def summarize_batch(s: dict) -> dict:
    text = _ask("Summarize this loan batch for a credit committee in 4 sentences or fewer:\n" + json.dumps(s))
    if text:
        return {"text": text, "source": "claude", "model": MODEL}
    top = ", ".join(f"{k} ({v})" for k, v in s["top_decline_reasons"][:3]) or "none"
    return {"text": (f"{s['total']} applications: {s['approved']} approved, {s['manual_review']} for manual review, "
                     f"{s['declined']} declined. Average PD {s['avg_pd']:.1%}. Top decline reasons: {top}."),
            "source": "template", "model": None}


def compare_advice(facts: dict) -> dict:
    """Short advice on which advertised bank offer fits best. Indicative only; banks decide."""
    text = _ask("Advise which of these bank offers fits the applicant best, in 4 sentences or fewer. State clearly that "
                "limits and rates are advertised figures and each bank makes its own decision:\n" + json.dumps(facts, default=str))
    if text:
        return {"text": text, "source": "claude", "model": MODEL}
    ok = [o for o in facts["offers"] if o["status"] in ("likely", "possible") and o["est_monthly_payment"]]
    if ok:
        best = min(ok, key=lambda o: o["est_monthly_payment"])
        text = (f"Platform pre-screen: {facts['platform_decision']}. Lowest advertised-rate payment among fitting offers: "
                f"{best['name']} at about {best['est_monthly_payment']:.0f} AZN/month (best case). "
                "Rates and limits are advertised figures; each bank makes its own decision.")
    else:
        text = (f"Platform pre-screen: {facts['platform_decision']}. No bank with verified limits looks like a fit for this "
                "request; consider a smaller amount or shorter term, or ask the banks directly.")
    return {"text": text, "source": "template", "model": None}
