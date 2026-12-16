"""Authentication: FIN + password, scrypt hashes, signed session cookie (httpOnly, SameSite=Strict).
A FIN is NOT a secret (it is printed on the ID card), so it is only the user name - never the credential.
FIN, phone and name are stored encrypted; the FIN/phone are looked up through HMAC hashes (see crypto.py)."""
import hashlib
import hmac
import os
import re
import secrets
import time

import jwt
from fastapi import Depends, HTTPException, Request, Response

from . import crypto, db

COOKIE = "chb_session"
TTL = 8 * 3600
MAX_FAILS = 5
LOCK_SECONDS = 15 * 60
PROD = os.getenv("APP_ENV") == "production"
_SECRET = os.getenv("SECRET_KEY")
if not _SECRET:
    if PROD:
        raise RuntimeError("SECRET_KEY must be set when APP_ENV=production")
    _SECRET = secrets.token_urlsafe(32)  # dev only: sessions reset on every restart
FIN_RE = re.compile(r"^[A-Z0-9]{7}$")
PHONE_RE = re.compile(r"^\+994(10|50|51|55|60|70|77|99)\d{7}$")
NAME_RE = re.compile(r"^[^\W\d_]{2,}(?:[ '\-][^\W\d_]{2,})+$", re.UNICODE)


def norm_fin(fin: str) -> str:
    fin = fin.strip().upper()
    if not FIN_RE.match(fin):
        raise ValueError("FIN must be 7 letters/digits")
    return fin


def norm_phone(p: str) -> str:
    d = re.sub(r"[^\d]", "", p)
    if d.startswith("994"):
        pass
    elif d.startswith("0"):
        d = "994" + d[1:]
    else:
        d = "994" + d
    phone = "+" + d
    if not PHONE_RE.match(phone):
        raise ValueError("Enter a valid Azerbaijani mobile number, e.g. +994 50 123 45 67")
    return phone


def check_password_policy(pw: str) -> None:
    if len(pw) < 10 or len(pw) > 128:
        raise HTTPException(422, "Password must be 10-128 characters")


def hash_pw(pw: str) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${h.hex()}"


def verify_pw(pw: str, stored: str) -> bool:
    try:
        _, s, h = stored.split("$")
        calc = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(s), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(calc.hex(), h)
    except Exception:
        return False


_DUMMY = hash_pw("timing-equalizer-password")


def find_by_fin(fin: str):
    return db.q("SELECT * FROM users WHERE fin_hash=?", (crypto.lookup("fin", fin),), one=True)


def find_by_id(uid: int):
    return db.q("SELECT * FROM users WHERE id=?", (uid,), one=True)


def public(u) -> dict:
    return {"id": u["id"], "fin": crypto.decrypt(u["fin_enc"]), "full_name": crypto.decrypt(u["name_enc"]), "role": u["role"],
            "identity_status": u["identity_status"], "data_status": u["data_status"],
            "phone_verified": bool(u["phone_verified"])}


def mask_phone(u) -> str | None:
    if not u["phone_enc"]:
        return None
    p = crypto.decrypt(u["phone_enc"])
    return p[:4] + "•" * (len(p) - 6) + p[-2:]


def create_user(fin: str, full_name: str, role: str, password: str, phone: str | None = None) -> int:
    try:
        fin = norm_fin(fin)
        ph = norm_phone(phone) if phone else None
    except ValueError as e:
        raise HTTPException(422, str(e))
    check_password_policy(password)
    name = " ".join(full_name.split())
    if role == "customer" and not NAME_RE.match(name):
        raise HTTPException(422, "Enter your first name and surname")
    taken = HTTPException(409, "This FIN or phone number is already registered. If it is yours, contact the bank.")
    if find_by_fin(fin) or (ph and db.q("SELECT 1 FROM users WHERE phone_hash=?", (crypto.lookup("phone", ph),), one=True)):
        raise taken
    try:
        return db.insert(
            "INSERT INTO users(fin_hash, fin_enc, name_enc, phone_hash, phone_enc, role, pw_hash, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (crypto.lookup("fin", fin), crypto.encrypt(fin), crypto.encrypt(name),
             crypto.lookup("phone", ph) if ph else None, crypto.encrypt(ph) if ph else None, role, hash_pw(password), db.now()))
    except Exception as e:  # two simultaneous registrations: the UNIQUE constraint decides
        if "unique" in str(e).lower():
            raise taken from e
        raise


def authenticate(fin_raw: str, password: str) -> dict:
    try:
        fin = norm_fin(fin_raw)
    except ValueError:
        fin = None
    u = find_by_fin(fin) if fin else None
    now = int(time.time())
    if u and u["locked_until"] > now:
        raise HTTPException(429, "Too many failed attempts. Try again in 15 minutes.")
    ok = verify_pw(password, u["pw_hash"] if u else _DUMMY)
    if not u or not ok or not u["active"]:
        if u:
            n = u["failed_attempts"] + 1
            lock = n >= MAX_FAILS
            db.x("UPDATE users SET failed_attempts=?, locked_until=? WHERE id=?",
                 (0 if lock else n, now + LOCK_SECONDS if lock else 0, u["id"]))
            db.audit(u["id"], "login_failed")
        raise HTTPException(401, "Invalid FIN or password")
    db.x("UPDATE users SET failed_attempts=0, locked_until=0 WHERE id=?", (u["id"],))
    return public(u)


def set_session(response: Response, user: dict) -> None:
    token = jwt.encode({"sub": str(user["id"]), "exp": int(time.time()) + TTL}, _SECRET, algorithm="HS256")
    response.set_cookie(COOKIE, token, max_age=TTL, httponly=True, samesite="strict", secure=PROD, path="/")


def current_user(request: Request) -> dict:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Not authenticated")
    try:
        uid = int(jwt.decode(token, _SECRET, algorithms=["HS256"])["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(401, "Session expired")
    u = find_by_id(uid)
    if not u or not u["active"]:  # role / status are re-read from the database on every request
        raise HTTPException(401, "Not authenticated")
    return public(u)


def staff_only(user: dict = Depends(current_user)) -> dict:
    if user["role"] not in ("admin", "officer"):
        raise HTTPException(403, "Bank staff access required")
    return user


def admin_only(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "Administrator access required")
    return user


def customer_only(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "customer":
        raise HTTPException(403, "This endpoint is for customer accounts")
    return user


def limit(key: str, n: int, window: int) -> None:
    """Rate limit stored in the database (shared by all workers, survives restarts)."""
    if not db.rl_hit(key, n, window):
        raise HTTPException(429, "Rate limit reached. Please try again later.")


def bootstrap_admin() -> None:
    """Creates the first admin from ADMIN_FIN / ADMIN_PASSWORD, only while the users table is empty."""
    if db.q("SELECT 1 FROM users LIMIT 1", one=True):
        return
    fin, pw = os.getenv("ADMIN_FIN", ""), os.getenv("ADMIN_PASSWORD", "")
    if not fin or not pw:
        print("WARNING: no users exist. Set ADMIN_FIN and ADMIN_PASSWORD to create the first admin.")
        return
    uid = create_user(fin, "Administrator", "admin", pw)
    db.audit(uid, "admin_bootstrapped")
