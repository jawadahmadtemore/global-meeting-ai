"""Admin panel security: password hashing, signed sessions, CSRF.

Passwords: PBKDF2-HMAC-SHA256, stored as ``pbkdf2$iterations$salt$hash``
(salt/hash hex). Sessions: HMAC-SHA256 signed cookie payload
(username, role, expiry, CSRF token). No insecure default password or
secret is ever invented: without configured secret material, sessions
cannot be issued and the login page shows setup instructions instead.
"""
import base64
import hashlib
import hmac
import json
import secrets
import time

COOKIE_NAME = "gma_admin"
CSRF_COOKIE_NAME = "gma_admin_csrf"
_PBKDF2_ITERATIONS = 260_000


# --- passwords -----------------------------------------------------------
def hash_password(password: str, iterations: int = _PBKDF2_ITERATIONS) -> str:
    if not password:
        raise ValueError("password must not be empty")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt_hex, hash_hex = (stored or "").split("$", 3)
        if scheme != "pbkdf2":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", (password or "").encode("utf-8"),
            bytes.fromhex(salt_hex), int(iterations))
        return hmac.compare_digest(digest.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


# --- session secret ------------------------------------------------------
def get_session_secret(settings) -> bytes:
    """Derive the HMAC key from configured secret material.

    Preference: SESSION_SECRET, then ADMIN_INITIAL_PASSWORD /
    ADMIN_PASSWORD_HASH, then the Telegram bot token. Returns b"" when
    nothing is configured (caller must refuse to issue sessions).
    """
    for attr in ("session_secret", "admin_initial_password",
                 "admin_password_hash", "telegram_bot_token"):
        material = str(getattr(settings, attr, "") or "").strip()
        if material:
            return hashlib.sha256(f"gma-admin-session:{material}".encode()).digest()
    return b""


def session_configured(settings) -> bool:
    return bool(get_session_secret(settings))


# --- signed session tokens ----------------------------------------------
def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _b64decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def create_session_token(username: str, role: str, secret: bytes,
                         hours: int = 12, now: float = None) -> str:
    if not secret:
        raise ValueError("no session secret configured")
    payload = {
        "u": username,
        "r": role,
        "exp": int((now if now is not None else time.time()) + max(1, hours) * 3600),
        "csrf": secrets.token_urlsafe(32),
    }
    body = _b64encode(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64encode(hmac.new(secret, body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def parse_session_token(token: str, secret: bytes, now: float = None):
    """Return payload dict {u, r, exp, csrf} or None if invalid/expired."""
    if not token or not secret or "." not in token:
        return None
    body, _, sig = token.partition(".")
    expected = _b64encode(hmac.new(secret, body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        payload = json.loads(_b64decode(body))
    except Exception:
        return None
    if not isinstance(payload, dict) or not payload.get("u") or not payload.get("csrf"):
        return None
    if int(payload.get("exp", 0)) <= int(now if now is not None else time.time()):
        return None
    return payload


# --- CSRF ----------------------------------------------------------------
def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def validate_csrf(session_payload, submitted: str) -> bool:
    """Check a submitted form token against the session's CSRF token."""
    expected = ""
    if isinstance(session_payload, dict):
        expected = str(session_payload.get("csrf", ""))
    elif isinstance(session_payload, str):
        expected = session_payload
    return bool(expected and submitted) and hmac.compare_digest(expected, str(submitted))
