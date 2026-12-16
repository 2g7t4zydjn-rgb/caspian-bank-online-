"""Field-level protection of personal data.
- AES-256-GCM encrypts FIN, phone and name before they are written to the database.
- HMAC-SHA256 "lookup hashes" let us find/deduplicate a FIN or phone without storing it in clear text.
- A separate HMAC key chains the audit log so any edit to it can be detected.
All keys derive from DATA_KEY (required in production). Losing DATA_KEY makes encrypted fields unreadable: back it up."""
import base64
import hashlib
import hmac
import os
import secrets
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

PROD = os.getenv("APP_ENV") == "production"


def _master() -> bytes:
    raw = os.getenv("DATA_KEY")
    if raw:
        key = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
        if len(key) < 32:
            raise RuntimeError("DATA_KEY must decode to at least 32 bytes (use: openssl rand -base64 32)")
        return key
    if PROD:
        raise RuntimeError("DATA_KEY must be set when APP_ENV=production")
    p = Path(os.getenv("DEV_KEY_FILE") or Path(__file__).resolve().parents[1] / "data" / "dev.key")
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():  # development only: a persistent random key so local data stays readable between restarts
        p.write_bytes(secrets.token_bytes(32))
        p.chmod(0o600)
    return p.read_bytes()


_M = _master()


def _sub(label: bytes) -> bytes:
    return hmac.new(_M, label, hashlib.sha256).digest()


_ENC, _MAC, _AUD = _sub(b"enc"), _sub(b"mac"), _sub(b"audit")
_AAD = b"chb-v1"


def encrypt(text: str) -> str:
    nonce = os.urandom(12)
    return "v1:" + base64.urlsafe_b64encode(nonce + AESGCM(_ENC).encrypt(nonce, text.encode(), _AAD)).decode()


def decrypt(token: str) -> str:
    raw = base64.urlsafe_b64decode(token[3:])
    return AESGCM(_ENC).decrypt(raw[:12], raw[12:], _AAD).decode()


def lookup(kind: str, value: str) -> str:
    return hmac.new(_MAC, f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()


def audit_mac(data: str) -> str:
    return hmac.new(_AUD, data.encode(), hashlib.sha256).hexdigest()
