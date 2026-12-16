import io
import os
import re
import sqlite3
import sys
import tempfile
from pathlib import Path

# Environment must be set BEFORE the app is imported.
os.environ.setdefault("DATA_KEY", "dGVzdC1kYXRhLWtleS0zMi1ieXRlcy1sb25nLWZvci1jaGItMTIz")
os.environ["ADMIN_FIN"] = "ADM1234"
os.environ["ADMIN_PASSWORD"] = "correct-horse-1"
os.environ["REGISTER_LIMIT_PER_HOUR"] = "1000"
os.environ["LOGIN_LIMIT_PER_10MIN"] = "1000"
os.environ.pop("APP_ENV", None)
os.environ.pop("SIMA_MODE", None)
if not os.getenv("DATABASE_URL"):                      # default: SQLite in a temp dir; set DATABASE_URL to test PostgreSQL
    os.environ["DB_PATH"] = str(Path(tempfile.mkdtemp()) / "test.db")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import ai, crypto, db, identity, sms  # noqa: E402
from app.main import app  # noqa: E402

GOOD = dict(name="T", age=34, monthly_income=1800, employment_months=48, credit_score=690,
            existing_monthly_debt=150, loan_amount=9000, term_months=36, prior_default=False)
DECL = dict(age=34, monthly_income=1800, employment_months=48, loan_amount=9000, term_months=36, active_loans=1,
            monthly_obligations=150, late_payments_12m=0, has_default=False, stop_credit=False)
PW = "customer-pass-12"
_n = [0]


def new_customer(c=None, **over):
    """Registers a fresh customer through the public endpoint; returns (client, response, fin, phone)."""
    _n[0] += 1
    fin = f"C{_n[0]:06d}"
    phone = f"+99450{_n[0]:07d}"
    body = dict(full_name="Leyla Aliyeva", fin=fin, phone=phone, password=PW, adult=True, consent=True) | over
    c = c or TestClient(app)
    return c, c.post("/api/auth/register", json=body), body["fin"], body["phone"]


def login(fin, pw):
    c = TestClient(app)
    return c, c.post("/api/auth/login", json={"fin": fin, "password": pw})


@pytest.fixture(scope="module")
def admin():
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"fin": "adm1234", "password": "correct-horse-1"})
        assert r.status_code == 200 and r.json()["role"] == "admin"
        yield c


# ---------- public surface & headers ----------
def test_public_and_protected(admin):
    anon = TestClient(app)
    assert anon.get("/api/health").json()["status"] == "ok"
    pub = anon.get("/api/public/banks").json()
    assert len(pub["banks"]) == 7 and pub["rules"] == 8
    for path in ("/api/policy", "/api/model/info", "/api/auth/me", "/api/admin/users", "/api/banks", "/api/me/status"):
        assert anon.get(path).status_code == 401
    assert anon.post("/api/assess", json=GOOD).status_code == 401


def test_security_headers(admin):
    h = TestClient(app).get("/api/health").headers
    assert "default-src 'self'" in h["content-security-policy"] and "frame-ancestors 'none'" in h["content-security-policy"]
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"


# ---------- registration ----------
def test_registration_validation(admin):
    assert new_customer(adult=False)[1].status_code == 422
    assert new_customer(consent=False)[1].status_code == 422
    assert new_customer(fin="BAD")[1].status_code == 422
    assert new_customer(phone="12345")[1].status_code == 422
    assert new_customer(password="short")[1].status_code == 422
    assert new_customer(full_name="Leyla")[1].status_code == 422            # first name + surname required
    assert new_customer(full_name="Leyla123 Aliyeva")[1].status_code == 422


def test_registration_flow_and_duplicates(admin):
    c, r, fin, phone = new_customer(phone="050 111 22 33")
    assert r.status_code == 201
    u = r.json()
    assert u["role"] == "customer" and u["identity_status"] == "unverified" and u["data_status"] == "none"
    assert c.get("/api/auth/me").json()["fin"] == fin                       # registration signs the user in
    assert new_customer(fin=fin)[1].status_code == 409                      # same FIN
    assert new_customer(phone="+994501112233")[1].status_code == 409        # same phone, different number format
    # role cannot be chosen by the registrant
    _, r2, _, _ = new_customer(role="admin")
    assert r2.status_code == 201 and r2.json()["role"] == "customer"


def test_registration_is_rate_limited(admin, monkeypatch):
    monkeypatch.setenv("REGISTER_LIMIT_PER_HOUR", "3")
    codes = [new_customer()[1].status_code for _ in range(6)]
    assert 429 in codes


# ---------- personal data is encrypted at rest ----------
def test_personal_data_encrypted_at_rest(admin):
    _, r, fin, phone = new_customer(full_name="Nigar Hasanova")
    assert r.status_code == 201
    rows = db.q("SELECT fin_hash, fin_enc, name_enc, phone_hash, phone_enc FROM users WHERE fin_hash=?", (crypto.lookup("fin", fin),))
    assert len(rows) == 1
    blob = " ".join(str(v) for v in dict(rows[0]).values())
    assert fin not in blob and phone not in blob and "Nigar" not in blob and "Hasanova" not in blob
    assert crypto.decrypt(rows[0]["fin_enc"]) == fin and crypto.decrypt(rows[0]["phone_enc"]) == phone
    assert crypto.decrypt(rows[0]["name_enc"]) == "Nigar Hasanova"


# ---------- permissions ----------
def test_staff_and_customer_separation(admin):
    cus, r, _, _ = new_customer()
    for path in ("/api/policy", "/api/model/info", "/api/sample.csv", "/api/admin/users", "/api/admin/audit"):
        assert cus.get(path).status_code == 403
    assert cus.post("/api/assess", json=GOOD).status_code == 403
    assert cus.post("/api/banks/compare", json=GOOD).status_code == 403
    csv_text = admin.get("/api/sample.csv").text
    assert cus.post("/api/batch", files={"file": ("a.csv", io.BytesIO(csv_text.encode()), "text/csv")}).status_code == 403
    assert admin.get("/api/me/status").status_code == 403                    # staff do not use the customer flow


def test_staff_assessment_batch_and_ai(admin):
    r = admin.post("/api/assess", json=GOOD).json()
    assert all(c["passed"] for c in r["rule_checks"])
    d = admin.post("/api/assess", json={**GOOD, "prior_default": True}).json()
    assert d["decision"] == "DECLINED" and d["decision_basis"] == "policy"
    e = admin.post("/api/explain", json=GOOD).json()
    assert e["text"] and e["source"] in ("claude", "template")
    csv_text = admin.get("/api/sample.csv").text + "bad,abc,1,1,1,1,1,1,false\n"
    b = admin.post("/api/batch", files={"file": ("a.csv", io.BytesIO(csv_text.encode()), "text/csv")}).json()
    assert b["summary"]["total"] == 30 and len(b["errors"]) == 1


# ---------- customer flow: declared data, verification gate, requests ----------
def test_customer_flow_end_to_end(admin):
    cus, r, fin, _ = new_customer()
    st = cus.get("/api/me/status").json()
    assert st["identity_status"] == "unverified" and st["data_status"] == "none" and not st["can_request"]
    assert st["providers"]["sima"]["connected"] is False and st["providers"]["mygov"]["connected"] is False

    a = cus.post("/api/me/assess", json=DECL).json()
    assert a["decision"] in ("APPROVED", "MANUAL_REVIEW", "DECLINED") and len(a["rule_checks"]) == 9
    assert "credit_score" not in a["applicant"]                              # customers are never scored with a "credit score"
    assert cus.get("/api/me/status").json()["data_status"] == "self_declared"

    blocked = cus.post("/api/me/assess", json={**DECL, "stop_credit": True}).json()
    assert blocked["decision"] == "DECLINED" and blocked["decision_basis"] == "policy"

    cmp = cus.post("/api/me/banks/compare", json=DECL).json()
    assert len(cmp["offers"]) == 7
    assert cus.post("/api/me/banks/advice", json=DECL).json()["source"] in ("claude", "template")

    body = {"declaration": DECL, "bank_ids": ["kapital", "abb"], "consent": True}
    r = cus.post("/api/me/loan-requests", json=body)
    assert r.status_code == 403 and "identity verification" in r.json()["detail"]["missing"]           # identity gate
    assert admin.patch(f"/api/admin/users/{fin}", json={"identity_status": "staff_verified"}).status_code == 200
    assert cus.post("/api/me/loan-requests", json={**body, "consent": False}).status_code == 422
    assert cus.post("/api/me/loan-requests", json={**body, "bank_ids": ["nope"]}).status_code == 422
    ok = cus.post("/api/me/loan-requests", json=body)
    assert ok.status_code == 201 and ok.json()["recorded"] == 2 and ok.json()["transmitted"] is False
    mine = cus.get("/api/loan-requests").json()
    assert len(mine) == 2 and all(x["customer_fin"] == fin for x in mine)
    other, _, _, _ = new_customer()
    assert other.get("/api/loan-requests").json() == []                      # customers never see each other's requests
    assert any(x["customer_fin"] == fin for x in admin.get("/api/loan-requests").json())


def test_customer_name_is_not_sent_to_the_llm(admin, monkeypatch):
    seen = []
    monkeypatch.setattr(ai, "_ask", lambda prompt: seen.append(prompt))
    cus, _, _, _ = new_customer(full_name="Zaur Quliyev")
    assert cus.post("/api/me/explain", json=DECL).status_code == 200
    assert seen and "Zaur" not in seen[0] and "Quliyev" not in seen[0]


def test_sima_is_not_connected_but_mock_mode_works_for_demos(admin, monkeypatch):
    cus, _, _, _ = new_customer()
    assert cus.post("/api/me/identity/sima/mock-verify").status_code == 404   # default: off
    monkeypatch.setattr(identity, "MODE", "mock")
    assert cus.get("/api/me/status").json()["providers"]["sima"]["connected"] is False   # a mock is never "connected"
    assert cus.post("/api/me/identity/sima/mock-verify").status_code == 200
    assert cus.get("/api/me/status").json()["identity_status"] == "sima_verified"
    monkeypatch.setattr(identity, "MODE", "live")
    assert cus.post("/api/me/identity/sima/mock-verify").status_code == 501


# ---------- admin ----------
def test_admin_user_management_and_roles(admin):
    body = dict(fin="OFF5678", full_name="Test Officer", role="officer", password="officer-pass-12")
    assert admin.post("/api/admin/users", json=body).status_code == 201
    assert admin.post("/api/admin/users", json=body).status_code == 409
    assert admin.post("/api/admin/users", json={**body, "fin": "BAD", "password": "x" * 12}).status_code == 422
    assert admin.post("/api/admin/users", json={**body, "fin": "OFF9999", "password": "short"}).status_code == 422
    off, r = login("OFF5678", "officer-pass-12")
    assert r.status_code == 200
    assert off.post("/api/assess", json=GOOD).status_code == 200
    assert off.get("/api/admin/users").status_code == 403 and off.get("/api/admin/audit").status_code == 403
    users = admin.get("/api/admin/users").json()
    assert any(u["fin"] == "OFF5678" and u["role"] == "officer" for u in users)


def test_deactivated_user_loses_access_immediately(admin):
    admin.post("/api/admin/users", json=dict(fin="OFF1111", full_name="O One", role="officer", password="officer-pass-12"))
    off, _ = login("OFF1111", "officer-pass-12")
    assert off.get("/api/auth/me").status_code == 200
    assert admin.patch("/api/admin/users/OFF1111", json={"active": False}).status_code == 200
    assert off.get("/api/auth/me").status_code == 401
    assert login("OFF1111", "officer-pass-12")[1].status_code == 401


def test_lockout_after_five_failures(admin):
    admin.post("/api/admin/users", json=dict(fin="OFF2222", full_name="O Two", role="officer", password="officer-pass-12"))
    for _ in range(5):
        assert login("OFF2222", "wrong-password")[1].status_code == 401
    assert login("OFF2222", "officer-pass-12")[1].status_code == 429
    assert admin.patch("/api/admin/users/OFF2222", json={"password": "brand-new-pass-1"}).status_code == 200
    assert login("OFF2222", "brand-new-pass-1")[1].status_code == 200


def test_admin_cannot_lock_self_out(admin):
    assert admin.patch("/api/admin/users/ADM1234", json={"active": False}).status_code == 400
    assert admin.patch("/api/admin/users/ADM1234", json={"role": "officer"}).status_code == 400


# ---------- audit log ----------
def test_audit_log_contents_and_privacy(admin):
    rows = admin.get("/api/admin/audit?limit=500").json()
    assert {"login", "assess", "user_created", "login_failed", "registered"} <= {r["action"] for r in rows}
    text = str(rows)
    assert "correct-horse-1" not in text and PW not in text


def test_audit_chain_detects_tampering_and_pg_blocks_edits(admin):
    assert db.verify_audit()["ok"] is True
    rid = db.q("SELECT id FROM audit ORDER BY id LIMIT 1 OFFSET 2", one=True)["id"]
    if db.is_pg():     # the application's database role may only INSERT/SELECT audit rows
        with pytest.raises(Exception):
            db.x("UPDATE audit SET detail='x' WHERE id=?", (rid,))
        with pytest.raises(Exception):
            db.x("DELETE FROM audit WHERE id=?", (rid,))
    with db.tx(admin=True) as c:                # an attacker with full database access edits a row...
        c.execute(db._sql("UPDATE audit SET detail='tampered' WHERE id=?"), (rid,))
    bad = admin.get("/api/admin/audit/verify").json()
    assert bad["ok"] is False and bad["first_bad_id"] == rid                # ...and the chain exposes it
    with db.tx(admin=True) as c:
        c.execute(db._sql("UPDATE audit SET detail='' WHERE id=?"), (rid,))
    assert admin.get("/api/admin/audit/verify").json()["ok"] is True


# ---------- injection / SQL safety ----------
def test_sql_injection_attempts_fail_safely(admin):
    anon = TestClient(app)
    for evil in ("' OR '1'='1", "ADM1234'--", "x'; DROP TABLE users;--"):
        r = anon.post("/api/auth/login", json={"fin": evil, "password": "' OR '1'='1"})
        assert r.status_code == 401
    assert new_customer(full_name="Robert'); DROP TABLE users;-- x")[1].status_code == 422
    assert admin.get("/api/admin/audit?limit=1;DROP TABLE audit").status_code == 422
    assert admin.get("/api/admin/users").status_code == 200                  # tables are intact


def test_no_sql_is_built_from_strings():
    pattern = re.compile(r"""\b(?:q|x|insert|execute)\(\s*f["']""")
    offenders = [p.name for p in (Path(__file__).resolve().parents[1] / "backend" / "app").glob("*.py")
                 if pattern.search(p.read_text())]
    assert offenders == []


# ---------- migration of a database created by the previous version ----------
OLD_SCHEMA = """
CREATE TABLE users(fin TEXT PRIMARY KEY, full_name TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','officer','customer')),
  pw_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, failed_attempts INTEGER NOT NULL DEFAULT 0,
  locked_until INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE audit(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, user_fin TEXT, action TEXT NOT NULL, detail TEXT);
CREATE TABLE assessments(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, user_fin TEXT NOT NULL,
  applicant_name TEXT, loan_amount REAL, pd REAL, decision TEXT, basis TEXT);
CREATE TABLE loan_requests(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, customer_fin TEXT NOT NULL,
  bank_id TEXT NOT NULL, applicant_name TEXT, loan_amount REAL, term_months INTEGER, decision TEXT, pd REAL, consent INTEGER NOT NULL);
"""


@pytest.mark.skipif(bool(os.getenv("DATABASE_URL")), reason="legacy migration is SQLite-only")
def test_legacy_database_is_migrated_and_encrypted():
    from app import auth
    path = Path(tempfile.mkdtemp()) / "old.db"
    c = sqlite3.connect(path)
    c.executescript(OLD_SCHEMA)
    c.execute("INSERT INTO users(fin, full_name, role, pw_hash) VALUES (?,?,?,?)", ("OLD1234", "Old Admin", "admin", auth.hash_pw("legacy-password-1")))
    c.execute("INSERT INTO audit(user_fin, action, detail) VALUES ('OLD1234','login','1.2.3.4')")
    c.execute("INSERT INTO assessments(user_fin, applicant_name, loan_amount, pd, decision, basis) VALUES ('OLD1234','X',5000,0.1,'APPROVED','model')")
    c.commit(); c.close()
    prev = os.environ["DB_PATH"]
    os.environ["DB_PATH"] = str(path)
    try:
        db.init()
        u = db.q("SELECT * FROM users", one=True)
        assert "OLD1234" not in str(dict(u)) and auth.public(u)["fin"] == "OLD1234"
        assert auth.authenticate("OLD1234", "legacy-password-1")["role"] == "admin"      # same password still works
        assert db.q("SELECT COUNT(*) AS n FROM assessments", one=True)["n"] == 1
        assert db.verify_audit()["ok"] is True
        assert not any(r[0].endswith("_old") for r in sqlite3.connect(path).execute("SELECT name FROM sqlite_master WHERE type='table'"))
    finally:
        os.environ["DB_PATH"] = prev


# ---------- GenAI connection: visible status, redacted errors, .env loader ----------
class _FakeMessages:
    def __init__(self, fail=None, text="OK"):
        self.fail, self.text = fail, text

    def create(self, **kw):
        if self.fail:
            raise self.fail
        from types import SimpleNamespace
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.text)])


class _FakeClient:
    def __init__(self, **kw):
        self.messages = _FakeMessages(**kw)


def test_ai_admin_endpoints_and_permissions(admin, monkeypatch):
    cus, _, _, _ = new_customer()
    assert cus.get("/api/admin/ai/status").status_code == 403 and cus.post("/api/admin/ai/test").status_code == 403
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert admin.get("/api/admin/ai/status").json()["configured"] is False
    r = admin.post("/api/admin/ai/test").json()
    assert r["ok"] is False and "ANTHROPIC_API_KEY" in r["message"]


def test_ai_connected_path_and_error_reporting(admin, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key-not-real")
    monkeypatch.setattr(ai, "_client", lambda: _FakeClient(text="OK"))
    assert admin.post("/api/admin/ai/test").json()["ok"] is True
    assert admin.post("/api/explain", json=GOOD).json()["source"] == "claude"          # real-model path is used when a client works
    st = admin.get("/api/admin/ai/status").json()
    assert st["configured"] is True and st["last_ok"] and st["last_error"] is None
    # a failing API: the app falls back to the template but the reason is visible, and any key text is redacted
    monkeypatch.setattr(ai, "_client", lambda: _FakeClient(fail=RuntimeError("401 invalid x-api-key sk-ant-api03-SECRETSECRET")))
    assert admin.post("/api/explain", json=GOOD).json()["source"] == "template"
    r = admin.post("/api/admin/ai/test").json()
    assert r["ok"] is False and "401" in r["message"] and "SECRETSECRET" not in r["message"]
    assert "SECRETSECRET" not in str(admin.get("/api/admin/ai/status").json())


def test_env_file_loader(tmp_path, monkeypatch):
    from app.envfile import load_env
    f = tmp_path / ".env"
    f.write_text("# comment\nCHB_T1=abc\nexport CHB_T2='quoted value'\nCHB_T3=plain # trailing\nCHB_T4=fromfile\n\nbadline\n")
    monkeypatch.setenv("CHB_T4", "already-set")
    for k in ("CHB_T1", "CHB_T2", "CHB_T3"):
        monkeypatch.delenv(k, raising=False)
    assert load_env(f) == 3
    assert os.environ["CHB_T1"] == "abc" and os.environ["CHB_T2"] == "quoted value" and os.environ["CHB_T3"] == "plain"
    assert os.environ["CHB_T4"] == "already-set"          # real environment variables always win
    for k in ("CHB_T1", "CHB_T2", "CHB_T3"):
        os.environ.pop(k, None)


# ---------- SMS phone verification ----------
def _capture_sms(monkeypatch, provider="console"):
    sent = []
    monkeypatch.setattr(sms, "PROVIDER", provider)
    monkeypatch.setattr(sms, "send", lambda phone, text: sent.append((phone, text)))
    return sent


def _code(sent):
    return re.search(r"(\d{6})", sent[-1][1]).group(1)


def test_sms_is_optional_and_off_by_default(admin):
    cus, _, _, _ = new_customer()
    st = cus.get("/api/me/status").json()
    assert st["sms_mode"] == "off" and "phone verification" not in st["missing"]
    assert cus.post("/api/me/phone/send-code").status_code == 409


def test_sms_code_flow(admin, monkeypatch):
    sent = _capture_sms(monkeypatch)
    cus, _, _, phone = new_customer()
    assert "phone verification" in cus.get("/api/me/status").json()["missing"]
    assert cus.post("/api/me/phone/send-code").status_code == 200
    assert sent[0][0] == phone and "tesdiq kodu" in sent[0][1]
    code = _code(sent)
    assert code not in str([dict(r) for r in db.q("SELECT code_hash FROM otp_codes")])      # only a hash is stored
    assert cus.post("/api/me/phone/send-code").status_code == 429                          # 60 s cooldown
    wrong = "000000" if code != "000000" else "111111"
    assert cus.post("/api/me/phone/verify", json={"code": wrong}).status_code == 400
    assert cus.post("/api/me/phone/verify", json={"code": "12ab"}).status_code == 422
    assert cus.post("/api/me/phone/verify", json={"code": code}).json()["phone_verified"] is True
    st = cus.get("/api/me/status").json()
    assert st["phone_verified"] is True and "phone verification" not in st["missing"]
    assert cus.post("/api/me/phone/verify", json={"code": code}).status_code == 400          # a code works once


def test_sms_code_is_burned_after_five_wrong_attempts(admin, monkeypatch):
    sent = _capture_sms(monkeypatch)
    cus, _, _, _ = new_customer()
    cus.post("/api/me/phone/send-code")
    code = _code(sent)
    wrong = "000000" if code != "000000" else "111111"
    assert [cus.post("/api/me/phone/verify", json={"code": wrong}).status_code for _ in range(5)] == [400] * 5
    assert cus.post("/api/me/phone/verify", json={"code": code}).status_code == 429          # even the right code is refused now
    assert cus.post("/api/me/phone/verify", json={"code": code}).status_code == 400


def test_sms_code_expires(admin, monkeypatch):
    sent = _capture_sms(monkeypatch)
    cus, _, _, _ = new_customer()
    uid = cus.get("/api/auth/me").json()["id"]
    cus.post("/api/me/phone/send-code")
    with db.tx(admin=True) as c:
        c.execute(db._sql("UPDATE otp_codes SET expires_at=1 WHERE user_id=?"), (uid,))
    assert cus.post("/api/me/phone/verify", json={"code": _code(sent)}).status_code == 400


def test_sms_http_provider_payload_and_failure(admin, monkeypatch):
    monkeypatch.setattr(sms, "PROVIDER", "http")
    for k, v in {"SMS_API_URL": "https://sms.example/send", "SMS_API_KEY": "key123", "SMS_SENDER": "CHBank"}.items():
        monkeypatch.setenv(k, v)
    calls = []

    class Resp:
        def raise_for_status(self):
            pass

    monkeypatch.setattr(sms.httpx, "post", lambda url, json, headers, timeout: calls.append((url, json, headers)) or Resp())
    cus, _, _, phone = new_customer()
    assert cus.post("/api/me/phone/send-code").status_code == 200
    url, body, headers = calls[0]
    assert url == "https://sms.example/send" and body["to"] == phone and body["sender_id"] == "CHBank"
    assert headers["Authorization"] == "Bearer key123" and re.search(r"\d{6}", body["message"])

    def boom(*a, **k):
        raise sms.httpx.ConnectError("provider down")

    monkeypatch.setattr(sms.httpx, "post", boom)
    cus2, _, _, _ = new_customer()
    assert cus2.post("/api/me/phone/send-code").status_code == 502
    assert cus2.post("/api/me/phone/verify", json={"code": "123456"}).status_code == 400    # no usable code was left behind


def test_console_sms_provider_is_refused_in_production(admin, monkeypatch):
    monkeypatch.setattr(sms, "PROVIDER", "console")
    monkeypatch.setattr(sms, "PROD", True)
    cus, _, _, _ = new_customer()
    assert cus.post("/api/me/phone/send-code").status_code == 502


# ---------- identity providers (SİMA / myGov plug-in point) ----------
def test_identity_result_must_match_the_account_fin(admin):
    from fastapi import HTTPException
    cus, _, fin, _ = new_customer()
    uid = cus.get("/api/auth/me").json()["id"]
    with pytest.raises(HTTPException) as e:
        identity.apply_result(uid, identity.IdentityResult("sima_kyc", "ref-1", "ZZZ9999", "Somebody Else"))
    assert e.value.status_code == 409 and cus.get("/api/auth/me").json()["identity_status"] == "unverified"
    identity.apply_result(uid, identity.IdentityResult("sima_kyc", "ref-2", fin.lower(), "LEYLA ƏLİYEVA"))
    me = cus.get("/api/auth/me").json()
    assert me["identity_status"] == "sima_verified" and me["full_name"] == "LEYLA ƏLİYEVA"   # official name replaces the typed one


def test_hsts_only_on_real_domains(admin, monkeypatch):
    from app import main
    monkeypatch.setattr(main, "PROD", True)
    assert "strict-transport-security" not in TestClient(app).get("/api/health", headers={"host": "localhost"}).headers
    assert "strict-transport-security" not in TestClient(app).get("/api/health", headers={"host": "chb.localhost"}).headers
    assert "strict-transport-security" in TestClient(app).get("/api/health", headers={"host": "bank.example.com"}).headers


def test_every_bank_has_a_clean_logo_file():
    from app import banks
    d = Path(__file__).resolve().parents[1] / "frontend-react" / "public" / "logos"
    risky = re.compile(r"<script|foreignObject|\son\w+\s*=|javascript:|href=[\"']https?:|@import|<!ENTITY|data:text/html", re.I)
    for b in banks.BANKS:
        f = d / f"{b['id']}.svg"
        assert f.is_file(), f"missing logo for {b['id']}"
        text = f.read_text(encoding="utf-8")
        assert "<svg" in text and "viewBox" in text and not risky.search(text), f"unsafe or invalid logo: {f.name}"
