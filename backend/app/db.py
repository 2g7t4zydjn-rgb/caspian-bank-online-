"""Database layer. SQLite for local development/tests, PostgreSQL in production (set DATABASE_URL).
Every query is parameterized ('?' placeholders; converted to %s for PostgreSQL) - never string-built from user input.
Production roles: DATABASE_ADMIN_URL (owner) is used only by `python -m app.db init`; the app itself connects as
`app_user`, which can INSERT/SELECT on `audit` but not UPDATE/DELETE it."""
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

_TABLES = """
CREATE TABLE IF NOT EXISTS users(
  id {pk}, fin_hash TEXT NOT NULL UNIQUE, fin_enc TEXT NOT NULL, name_enc TEXT NOT NULL,
  phone_hash TEXT UNIQUE, phone_enc TEXT,
  role TEXT NOT NULL CHECK(role IN ('admin','officer','customer')),
  pw_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
  failed_attempts INTEGER NOT NULL DEFAULT 0, locked_until BIGINT NOT NULL DEFAULT 0, phone_verified INTEGER NOT NULL DEFAULT 0,
  identity_status TEXT NOT NULL DEFAULT 'unverified' CHECK(identity_status IN ('unverified','staff_verified','sima_verified')),
  data_status TEXT NOT NULL DEFAULT 'none' CHECK(data_status IN ('none','self_declared','staff_checked','mygov_verified')),
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit(
  id {pk}, ts TEXT NOT NULL, user_id BIGINT, action TEXT NOT NULL, detail TEXT,
  prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS assessments(
  id {pk}, ts TEXT NOT NULL, user_id BIGINT NOT NULL, applicant_name TEXT, loan_amount DOUBLE PRECISION,
  pd DOUBLE PRECISION, decision TEXT, basis TEXT);
CREATE TABLE IF NOT EXISTS declarations(
  id {pk}, ts TEXT NOT NULL, user_id BIGINT NOT NULL, active_loans INTEGER, monthly_obligations DOUBLE PRECISION,
  late_payments_12m INTEGER, has_default INTEGER, stop_credit INTEGER);
CREATE TABLE IF NOT EXISTS loan_requests(
  id {pk}, ts TEXT NOT NULL, customer_id BIGINT NOT NULL, bank_id TEXT NOT NULL, applicant_name TEXT,
  loan_amount DOUBLE PRECISION, term_months INTEGER, decision TEXT, pd DOUBLE PRECISION, consent INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS otp_codes(
  id {pk}, user_id BIGINT NOT NULL, code_hash TEXT NOT NULL, created_at BIGINT NOT NULL, expires_at BIGINT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0, used INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS rl_events(id {pk}, key TEXT NOT NULL, ts BIGINT NOT NULL);
CREATE INDEX IF NOT EXISTS rl_key_ts ON rl_events(key, ts);
"""


def is_pg() -> bool:
    return bool(os.getenv("DATABASE_URL"))


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _sql(s: str) -> str:
    return s.replace("?", "%s") if is_pg() else s


def _conn(admin: bool = False):
    if is_pg():
        import psycopg
        from psycopg.rows import dict_row
        url = (os.getenv("DATABASE_ADMIN_URL") if admin else None) or os.getenv("DATABASE_URL")
        return psycopg.connect(url, row_factory=dict_row)
    path = os.getenv("DB_PATH") or str(Path(__file__).resolve().parents[1] / "data" / "app.db")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(path, timeout=10, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c


@contextmanager
def tx(audit_lock: bool = False, admin: bool = False):
    c = _conn(admin)
    try:
        if is_pg():
            if audit_lock:
                c.execute("SELECT pg_advisory_xact_lock(7001)")
        else:
            c.execute("BEGIN IMMEDIATE" if audit_lock else "BEGIN")
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()


def q(sql: str, args: tuple = (), one: bool = False):
    with tx() as c:
        rows = c.execute(_sql(sql), args).fetchall()
    return (rows[0] if rows else None) if one else rows


def x(sql: str, args: tuple = ()) -> None:
    with tx() as c:
        c.execute(_sql(sql), args)


def insert(sql: str, args: tuple = ()) -> int:
    with tx() as c:
        if is_pg():
            return c.execute(_sql(sql) + " RETURNING id", args).fetchone()["id"]
        return c.execute(sql, args).lastrowid


# ---------- tamper-evident audit log (HMAC hash chain) ----------
def _audit_write(c, ts: str, user_id, action: str, detail: str) -> None:
    from . import crypto
    last = c.execute(_sql("SELECT hash FROM audit ORDER BY id DESC LIMIT 1")).fetchone()
    prev = last["hash"] if last else "GENESIS"
    h = crypto.audit_mac(f"{prev}|{ts}|{user_id}|{action}|{detail}")
    c.execute(_sql("INSERT INTO audit(ts, user_id, action, detail, prev_hash, hash) VALUES (?,?,?,?,?,?)"),
              (ts, user_id, action, detail, prev, h))


def audit(user_id, action: str, detail: str = "") -> None:
    with tx(audit_lock=True) as c:
        _audit_write(c, now(), user_id, action, detail or "")


def verify_audit() -> dict:
    from . import crypto
    rows = q("SELECT id, ts, user_id, action, detail, prev_hash, hash FROM audit ORDER BY id")
    prev = "GENESIS"
    for r in rows:
        exp = crypto.audit_mac(f"{prev}|{r['ts']}|{r['user_id']}|{r['action']}|{r['detail'] or ''}")
        if r["prev_hash"] != prev or r["hash"] != exp:
            return {"ok": False, "checked": len(rows), "first_bad_id": r["id"]}
        prev = r["hash"]
    return {"ok": True, "checked": len(rows), "first_bad_id": None}


# ---------- rate limiting stored in the database (survives restarts, shared by all workers) ----------
def rl_hit(key: str, n: int, window: int) -> bool:
    t = int(time.time())
    with tx() as c:
        cnt = c.execute(_sql("SELECT COUNT(*) AS n FROM rl_events WHERE key=? AND ts>?"), (key, t - window)).fetchone()["n"]
        if cnt >= n:
            return False
        c.execute(_sql("INSERT INTO rl_events(key, ts) VALUES (?,?)"), (key, t))
        if t % 50 == 0:
            c.execute(_sql("DELETE FROM rl_events WHERE ts<?"), (t - 86400,))
    return True


# ---------- schema / migration ----------
def _has_table(c, name: str) -> bool:
    if is_pg():
        return bool(c.execute("SELECT 1 FROM information_schema.tables WHERE table_name=%s", (name,)).fetchone())
    return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def _legacy_sqlite(c) -> bool:
    """Old databases kept the FIN in clear text as the primary key of `users`."""
    if is_pg() or not _has_table(c, "users"):
        return False
    return "fin_hash" not in [r[1] for r in c.execute("PRAGMA table_info(users)").fetchall()]


def _rename_legacy(c) -> None:
    if _has_table(c, "users"):
        c.execute("ALTER TABLE users RENAME TO users_old")
    if _has_table(c, "audit"):
        c.execute("ALTER TABLE audit RENAME TO audit_old")
    if _has_table(c, "assessments"):
        c.execute("ALTER TABLE assessments RENAME TO assessments_old")
    if _has_table(c, "loan_requests"):
        c.execute("ALTER TABLE loan_requests RENAME TO loan_requests_old")


def _copy_legacy(c) -> None:
    from . import crypto
    ids: dict[str, int] = {}
    for u in c.execute("SELECT * FROM users_old").fetchall():
        cur = c.execute(
            "INSERT INTO users(fin_hash, fin_enc, name_enc, role, pw_hash, active, failed_attempts, locked_until, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (crypto.lookup("fin", u["fin"]), crypto.encrypt(u["fin"]), crypto.encrypt(u["full_name"]), u["role"],
             u["pw_hash"], u["active"], u["failed_attempts"], u["locked_until"], u["created_at"]))
        ids[u["fin"]] = cur.lastrowid
    if _has_table(c, "assessments_old"):
        for a in c.execute("SELECT * FROM assessments_old ORDER BY id").fetchall():
            if a["user_fin"] in ids:
                c.execute("INSERT INTO assessments(ts, user_id, applicant_name, loan_amount, pd, decision, basis) VALUES (?,?,?,?,?,?,?)",
                          (a["ts"], ids[a["user_fin"]], a["applicant_name"], a["loan_amount"], a["pd"], a["decision"], a["basis"]))
    if _has_table(c, "loan_requests_old"):
        for r in c.execute("SELECT * FROM loan_requests_old ORDER BY id").fetchall():
            if r["customer_fin"] in ids:
                c.execute("INSERT INTO loan_requests(ts, customer_id, bank_id, applicant_name, loan_amount, term_months, decision, pd, consent) "
                          "VALUES (?,?,?,?,?,?,?,?,?)",
                          (r["ts"], ids[r["customer_fin"]], r["bank_id"], r["applicant_name"], r["loan_amount"],
                           r["term_months"], r["decision"], r["pd"], r["consent"]))
    if _has_table(c, "audit_old"):
        for a in c.execute("SELECT * FROM audit_old ORDER BY id").fetchall():
            detail = "" if a["action"] in ("login", "user_created", "password_reset") else (a["detail"] or "")
            _audit_write(c, a["ts"], ids.get(a["user_fin"]), a["action"], detail)  # chain rebuilt; clear-text FINs dropped
    for t in ("users_old", "audit_old", "assessments_old", "loan_requests_old"):
        if _has_table(c, t):
            c.execute("DROP TABLE " + t)  # t comes from the fixed tuple above, never from user input


def _ensure_columns(c) -> None:
    """Adds columns introduced after a database was first created (safe to run on every start)."""
    if is_pg():
        have = {r["column_name"] for r in c.execute("SELECT column_name FROM information_schema.columns WHERE table_name='users'").fetchall()}
    else:
        have = {r[1] for r in c.execute("PRAGMA table_info(users)").fetchall()}
    if "phone_verified" not in have:
        c.execute("ALTER TABLE users ADD COLUMN phone_verified INTEGER NOT NULL DEFAULT 0")


def _grant(c) -> None:
    from psycopg import sql
    pw = os.getenv("APP_DB_PASSWORD")
    if not pw:
        raise RuntimeError("APP_DB_PASSWORD is required to create the restricted app_user role")
    exists = c.execute("SELECT 1 FROM pg_roles WHERE rolname='app_user'").fetchone()
    stmt = "ALTER ROLE app_user WITH LOGIN PASSWORD {}" if exists else "CREATE ROLE app_user LOGIN PASSWORD {}"
    c.execute(sql.SQL(stmt).format(sql.Literal(pw)))
    dbname = c.execute("SELECT current_database() AS d").fetchone()["d"]
    c.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO app_user").format(sql.Identifier(dbname)))
    for s in ("GRANT USAGE ON SCHEMA public TO app_user",
              "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM app_user",
              "GRANT SELECT, INSERT, UPDATE ON users, declarations, assessments, loan_requests, otp_codes TO app_user",
              "GRANT SELECT, INSERT, DELETE ON rl_events TO app_user",
              "GRANT SELECT, INSERT ON audit TO app_user",          # no UPDATE / DELETE: audit rows are append-only
              "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO app_user"):
        c.execute(s)


def init() -> None:
    pk = "BIGSERIAL PRIMARY KEY" if is_pg() else "INTEGER PRIMARY KEY AUTOINCREMENT"
    with tx(admin=True) as c:
        legacy = _legacy_sqlite(c)
        if legacy:
            _rename_legacy(c)
        for stmt in _TABLES.format(pk=pk).split(";"):
            if stmt.strip():
                c.execute(stmt)
        _ensure_columns(c)
        if legacy:
            _copy_legacy(c)
        if is_pg():
            _grant(c)


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["init"]:
        init()
        print("database initialised")
    else:
        print("usage: python -m app.db init")
