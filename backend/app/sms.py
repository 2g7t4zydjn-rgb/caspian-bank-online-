"""Phone-ownership verification with one-time SMS codes.

SMS_PROVIDER:
  off      (default) phone verification is not offered and not required
  console  development only: the code is printed in the server terminal, nothing is sent (refused in production)
  http     POST JSON to a provider's REST API (the field names are configurable, see below)

http provider settings (match them to YOUR provider's documentation):
  SMS_API_URL, SMS_API_KEY, SMS_SENDER (alphanumeric sender id), SMS_FIELD_TO=to, SMS_FIELD_TEXT=message,
  SMS_FIELD_SENDER=sender_id, SMS_AUTH_HEADER=Authorization, SMS_AUTH_PREFIX='Bearer '
The defaults follow the documented request of a common international gateway (POST JSON with "to", "message",
"sender_id", Bearer token). A provider with a different format needs only a small change in `_send_http`.

Codes: 6 digits, valid 5 minutes, stored only as an HMAC hash, 5 wrong attempts burn the code, 60 s between sends."""
import hmac
import os
import secrets
import time

import httpx
from fastapi import HTTPException

from . import auth, crypto, db

PROD = os.getenv("APP_ENV") == "production"
PROVIDER = os.getenv("SMS_PROVIDER", "off").lower()
CODE_TTL = 300
COOLDOWN = 60
MAX_ATTEMPTS = 5


def enabled() -> bool:
    return PROVIDER in ("console", "http")


def _mask(phone: str) -> str:
    return phone[:4] + "•" * (len(phone) - 6) + phone[-2:]


def _send_http(phone: str, text: str) -> None:
    url, key = os.getenv("SMS_API_URL"), os.getenv("SMS_API_KEY")
    if not url or not key:
        raise RuntimeError("SMS_API_URL and SMS_API_KEY must be set for SMS_PROVIDER=http")
    body = {os.getenv("SMS_FIELD_TO", "to"): phone, os.getenv("SMS_FIELD_TEXT", "message"): text}
    if os.getenv("SMS_SENDER"):
        body[os.getenv("SMS_FIELD_SENDER", "sender_id")] = os.getenv("SMS_SENDER")
    headers = {os.getenv("SMS_AUTH_HEADER", "Authorization"): os.getenv("SMS_AUTH_PREFIX", "Bearer ") + key}
    httpx.post(url, json=body, headers=headers, timeout=10).raise_for_status()


def send(phone: str, text: str) -> None:
    if PROVIDER == "console":
        if PROD:
            raise RuntimeError("SMS_PROVIDER=console is not allowed in production")
        print(f"[SMS console provider - NOT sent] to {_mask(phone)}: {text}", flush=True)
    elif PROVIDER == "http":
        _send_http(phone, text)
    else:
        raise RuntimeError("SMS is not enabled")


def start(user: dict) -> dict:
    if not enabled():
        raise HTTPException(409, "SMS verification is not enabled on this server.")
    u = auth.find_by_id(user["id"])
    if not u["phone_enc"]:
        raise HTTPException(409, "No phone number on this account.")
    if u["phone_verified"]:
        raise HTTPException(409, "Your phone number is already verified.")
    now = int(time.time())
    last = db.q("SELECT created_at FROM otp_codes WHERE user_id=? ORDER BY id DESC LIMIT 1", (user["id"],), one=True)
    if last and now - last["created_at"] < COOLDOWN:
        raise HTTPException(429, f"Please wait {COOLDOWN - (now - last['created_at'])} seconds before requesting a new code.")
    auth.limit(f"otp-user:{user['id']}", 5, 3600)
    auth.limit(f"otp-phone:{u['phone_hash']}", 10, 86400)            # SMS-bombing / cost protection
    code = f"{secrets.randbelow(10**6):06d}"
    db.x("UPDATE otp_codes SET used=1 WHERE user_id=? AND used=0", (user["id"],))
    db.insert("INSERT INTO otp_codes(user_id, code_hash, created_at, expires_at) VALUES (?,?,?,?)",
              (user["id"], crypto.lookup("otp", f"{user['id']}:{code}"), now, now + CODE_TTL))
    text = f"Caspian Horizon Bank: tesdiq kodu {code}. 5 deqiqe etibarlidir. Hec kimle paylasmayin."   # ASCII only = 1 SMS segment
    try:
        send(crypto.decrypt(u["phone_enc"]), text)
    except Exception as e:
        db.x("UPDATE otp_codes SET used=1 WHERE user_id=? AND used=0", (user["id"],))
        db.audit(user["id"], "phone_code_failed", type(e).__name__)
        raise HTTPException(502, "The SMS could not be sent. Please try again later.") from e
    db.audit(user["id"], "phone_code_sent")
    return {"sent": True, "expires_in": CODE_TTL, "phone": auth.mask_phone(u)}


def check(user: dict, code: str) -> dict:
    row = db.q("SELECT * FROM otp_codes WHERE user_id=? AND used=0 ORDER BY id DESC LIMIT 1", (user["id"],), one=True)
    now = int(time.time())
    if not row or row["expires_at"] < now:
        raise HTTPException(400, "No active code. Request a new one.")
    if row["attempts"] >= MAX_ATTEMPTS:
        db.x("UPDATE otp_codes SET used=1 WHERE id=?", (row["id"],))
        raise HTTPException(429, "Too many wrong attempts. Request a new code.")
    if not hmac.compare_digest(row["code_hash"], crypto.lookup("otp", f"{user['id']}:{code.strip()}")):
        db.x("UPDATE otp_codes SET attempts=attempts+1 WHERE id=?", (row["id"],))
        left = MAX_ATTEMPTS - row["attempts"] - 1
        db.audit(user["id"], "phone_code_wrong")
        raise HTTPException(400, f"Wrong code. {left} attempt(s) left." if left > 0 else "Wrong code. Request a new one.")
    db.x("UPDATE otp_codes SET used=1 WHERE id=?", (row["id"],))
    db.x("UPDATE users SET phone_verified=1 WHERE id=?", (user["id"],))
    db.audit(user["id"], "phone_verified")
    return {"phone_verified": True}
