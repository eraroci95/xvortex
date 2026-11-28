"""Two-factor sign-in rules on top of the TOTP maths: recovery codes, checking a second factor, turning it off."""
import secrets
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.security import hash_token
from app.models import RecoveryCode, User
from app.services import totp

RECOVERY_CODE_COUNT = 8
_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no look-alikes (i, l, o, 0, 1)


def _normalize_recovery(code: str) -> str:
    return "".join(ch for ch in code.lower() if ch.isalnum())


def _new_recovery_code() -> str:
    raw = "".join(secrets.choice(_ALPHABET) for _ in range(10))
    return f"{raw[:5]}-{raw[5:]}"


def issue_recovery_codes(db: Session, user: User) -> list[str]:
    """Replaces any old codes with a fresh set and returns them in plain text, which is the only time they exist."""
    db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))
    codes = [_new_recovery_code() for _ in range(RECOVERY_CODE_COUNT)]
    for code in codes:
        db.add(RecoveryCode(user_id=user.id, code_hash=hash_token(_normalize_recovery(code))))
    return codes


def check_second_factor(db: Session, user: User, code: str, now: datetime) -> bool:
    """True if `code` is a current authenticator code or an unused recovery code, and records its use so it cannot be
    replayed. The caller commits."""
    if user.totp_secret is None:
        return False
    if totp.looks_like_code(code):
        step = totp.verify(user.totp_secret, code, now.timestamp(), user.totp_last_step)
        if step is None:
            return False
        user.totp_last_step = step
        return True
    digest = hash_token(_normalize_recovery(code))
    row = db.scalar(select(RecoveryCode).where(
        RecoveryCode.user_id == user.id, RecoveryCode.code_hash == digest, RecoveryCode.used_at.is_(None)))
    if row is None:
        return False
    row.used_at = now
    return True


def remaining_recovery_codes(db: Session, user: User) -> int:
    return len(db.scalars(select(RecoveryCode.id).where(RecoveryCode.user_id == user.id, RecoveryCode.used_at.is_(None))).all())


def turn_off(db: Session, user: User) -> None:
    user.totp_enabled = False
    user.totp_secret = None
    user.totp_last_step = None
    db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))
