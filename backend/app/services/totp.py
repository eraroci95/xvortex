"""Time-based one-time passwords (RFC 6238, SHA-1, 6 digits, 30 seconds), as authenticator apps expect. No dependencies."""
import base64
import hashlib
import hmac
import secrets
import struct
from urllib.parse import quote

STEP_SECONDS = 30
DIGITS = 6
ISSUER = "XVORTEX"


def new_secret() -> str:
    """20 random bytes (160 bits) as base32 text without padding, the format authenticator apps take."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _key(secret: str) -> bytes:
    return base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))


def current_step(now: float) -> int:
    return int(now // STEP_SECONDS)


def code_for(secret: str, step: int, digits: int = DIGITS) -> str:
    mac = hmac.new(_key(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    number = (struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(number).zfill(digits)


def normalize_code(code: str) -> str:
    return "".join(code.split())


def looks_like_code(code: str) -> bool:
    c = normalize_code(code)
    return len(c) == DIGITS and c.isdigit() and c.isascii()


def verify(secret: str, code: str, now: float, last_step: int | None = None) -> int | None:
    """The accepted step if the code is right for now (one step either side, for clock drift) and that step is newer
    than the last one used, else None. Returning the step lets the caller store it, so a code works only once."""
    if not looks_like_code(code):
        return None
    wanted = normalize_code(code)
    here = current_step(now)
    for step in (here - 1, here, here + 1):
        if hmac.compare_digest(code_for(secret, step), wanted) and (last_step is None or step > last_step):
            return step
    return None


def provisioning_uri(email: str, secret: str) -> str:
    """The otpauth:// address that authenticator apps read from a QR code (or accept when pasted)."""
    label = quote(f"{ISSUER}:{email}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(ISSUER)}&algorithm=SHA1&digits={DIGITS}&period={STEP_SECONDS}"
