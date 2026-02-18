import pyotp

from backend.app.security.totp import generate_totp_secret, get_totp_uri, verify_totp


def test_generate_totp_secret():
    secret = generate_totp_secret()
    assert len(secret) == 32  # Base32 encoded


def test_get_totp_uri():
    secret = generate_totp_secret()
    uri = get_totp_uri(secret, "user@example.com")
    assert "otpauth://totp/" in uri
    assert "user%40example.com" in uri or "user@example.com" in uri
    assert "CloudWise" in uri or "cloudwise" in uri.lower()


def test_verify_totp_valid():
    secret = generate_totp_secret()
    totp = pyotp.TOTP(secret)
    code = totp.now()
    assert verify_totp(secret, code) is True


def test_verify_totp_invalid():
    secret = generate_totp_secret()
    assert verify_totp(secret, "000000") is False
