"""TOTP maths and recovery-code helpers; pure Python, no web stack needed for the first group."""
import base64

import pytest

from app.services import totp

# RFC 6238 appendix B test secret ("12345678901234567890"), SHA-1, 8 digits there; we use the 6 low digits of each.
RFC_SECRET = base64.b32encode(b"12345678901234567890").decode().rstrip("=")


@pytest.mark.parametrize("unix_time,six_digits", [
    (59, "287082"), (1111111109, "081804"), (1111111111, "050471"), (1234567890, "005924"), (2000000000, "279037"),
])
def test_codes_match_the_rfc_6238_test_vectors(unix_time, six_digits):
    assert totp.code_for(RFC_SECRET, totp.current_step(unix_time)) == six_digits


def test_secret_is_random_base32_that_apps_accept():
    a, b = totp.new_secret(), totp.new_secret()
    assert a != b and len(a) == 32 and "=" not in a
    assert set(a) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567")


def test_verify_accepts_current_and_neighbouring_steps_only():
    now = 1_700_000_000
    step = totp.current_step(now)
    for offset in (-1, 0, 1):
        assert totp.verify(RFC_SECRET, totp.code_for(RFC_SECRET, step + offset), now) == step + offset
    assert totp.verify(RFC_SECRET, totp.code_for(RFC_SECRET, step + 2), now) is None
    assert totp.verify(RFC_SECRET, totp.code_for(RFC_SECRET, step - 2), now) is None


def test_a_step_cannot_be_used_twice():
    now = 1_700_000_000
    step = totp.current_step(now)
    code = totp.code_for(RFC_SECRET, step)
    assert totp.verify(RFC_SECRET, code, now, last_step=step - 1) == step
    assert totp.verify(RFC_SECRET, code, now, last_step=step) is None
    assert totp.verify(RFC_SECRET, code, now, last_step=step + 1) is None


def test_malformed_codes_are_rejected():
    now = 1_700_000_000
    good = totp.code_for(RFC_SECRET, totp.current_step(now))
    for bad in ("", "12345", "1234567", "abcdef", "١٢٣٤٥٦", good + "0"):
        assert totp.verify(RFC_SECRET, bad, now) is None
    assert totp.verify(RFC_SECRET, f"{good[:3]} {good[3:]}", now) is not None  # spaces are fine


def test_provisioning_uri_carries_secret_and_issuer():
    uri = totp.provisioning_uri("me@example.com", RFC_SECRET)
    assert uri.startswith("otpauth://totp/XVORTEX%3Ame%40example.com?secret=" + RFC_SECRET)
    assert "issuer=XVORTEX" in uri and "digits=6" in uri and "period=30" in uri


def test_recovery_codes_look_right_and_are_distinct():
    pytest.importorskip("sqlalchemy")
    from app.services.twofactor import _new_recovery_code, _normalize_recovery

    codes = {_new_recovery_code() for _ in range(50)}
    assert len(codes) == 50
    for c in codes:
        assert len(c) == 11 and c[5] == "-"
        assert _normalize_recovery(c) == _normalize_recovery(c.upper().replace("-", " "))
