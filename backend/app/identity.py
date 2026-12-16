"""Identity / data-verification providers.

SİMA (AzInTelecom) and myGov are NOT connected: no public developer documentation was found, and access needs an
official partner agreement with the operators. This module is the single place to plug them in once the real
documentation and credentials exist. Until then identity is confirmed by bank staff (admin panel).

SIMA_MODE: off (default) | mock (local demo simulation, disabled in production) | live (not implemented -> HTTP 501)"""
import os
from dataclasses import dataclass

from fastapi import HTTPException

from . import crypto, db

PROD = os.getenv("APP_ENV") == "production"
MODE = os.getenv("SIMA_MODE", "off").lower()


def sima_status() -> dict:
    if MODE == "mock" and not PROD:
        return {"mode": "mock", "connected": False, "note": "Demo simulation of SİMA KYC. Not a real verification."}
    if MODE == "live":
        return {"mode": "live", "connected": False,
                "note": "Live SİMA integration is not implemented: it needs the AzInTelecom partner documentation and credentials."}
    return {"mode": "off", "connected": False, "note": "Not connected. Your identity is confirmed by bank staff."}


def mygov_status() -> dict:
    return {"connected": False, "note": "Not connected. Credit data is self-declared from your Credit Bureau extract and may be checked by staff."}


def mock_allowed() -> bool:
    return MODE == "mock" and not PROD


@dataclass
class IdentityResult:
    """What ANY identity provider (SİMA KYC, SİMA İmza login, myGov) must hand back after a successful check."""
    provider: str     # e.g. "sima_kyc", "mock"
    reference: str    # the provider's verification/session id, kept in the audit log
    fin: str          # the FIN the PROVIDER verified (never the one the user typed)
    full_name: str    # the official name according to the provider


def apply_result(user_id: int, res: IdentityResult) -> None:
    """Marks the account as identity-verified ONLY if the verified FIN is the account's FIN.
    The official name from the provider replaces the name the user typed. Real integrations call this and nothing else."""
    u = db.q("SELECT fin_enc FROM users WHERE id=?", (user_id,), one=True)
    if res.fin.strip().upper() != crypto.decrypt(u["fin_enc"]):
        db.audit(user_id, "identity_mismatch", res.provider)
        raise HTTPException(409, "The verified identity does not match the FIN of this account.")
    name = " ".join(res.full_name.split())
    if name:
        db.x("UPDATE users SET identity_status='sima_verified', name_enc=? WHERE id=?", (crypto.encrypt(name), user_id))
    else:
        db.x("UPDATE users SET identity_status='sima_verified' WHERE id=?", (user_id,))
    db.audit(user_id, "identity_verified", f"{res.provider}:{res.reference}")
