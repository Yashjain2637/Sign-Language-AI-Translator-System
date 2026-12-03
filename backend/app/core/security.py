import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings


_password_hasher = PasswordHasher()


def normalize_email(email: str) -> str:
    return email.strip().casefold()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    try:
        return _password_hasher.check_needs_rehash(password_hash)
    except Exception:
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    key = get_settings().secret_key.encode("utf-8")
    return hmac.new(key, token.encode("utf-8"), hashlib.sha256).hexdigest()


def constant_time_equal(a: str, b: str) -> bool:
    return hmac.compare_digest(a, b)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def expiry(hours: int) -> datetime:
    return utcnow() + timedelta(hours=hours)


def cookie_params() -> dict:
    settings = get_settings()
    return {
        "secure": settings.cookie_secure,
        "httponly": True,
        "samesite": settings.cookie_samesite,
        "domain": settings.cookie_domain,
        "path": "/",
    }


def set_auth_cookies(response, session_token: str, csrf_token: str) -> None:
    params = cookie_params()
    response.set_cookie(
        "signai_session",
        session_token,
        max_age=get_settings().session_ttl_hours * 3600,
        **params,
    )
    response.set_cookie(
        "signai_csrf",
        csrf_token,
        max_age=get_settings().csrf_ttl_hours * 3600,
        httponly=False,
        **{key: value for key, value in params.items() if key != "httponly"},
    )


def clear_auth_cookies(response) -> None:
    params = cookie_params()
    attributes = {
        "path": params["path"],
        "domain": params["domain"],
        "secure": params["secure"],
        "samesite": params["samesite"],
    }
    response.delete_cookie(
        "signai_session",
        httponly=True,
        **attributes,
    )
    response.delete_cookie(
        "signai_csrf",
        httponly=False,
        **attributes,
    )
