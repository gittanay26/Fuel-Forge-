import hashlib
import hmac
import secrets
import re
from datetime import datetime, timedelta, timezone

from database.db import get_connection

ITERATIONS = 600_000
TOKEN_LIFETIME_MINUTES = {
    "verify_email": 10,
    "password_reset": 30,
}
MAX_TOKEN_ATTEMPTS = 5
RATE_LIMIT_SECONDS = 60


def validate_username(username):
    return bool(re.fullmatch(r"[A-Za-z0-9_]{4,20}", username.strip()))


def validate_email(email):
    # Keep the existing Gmail-only rule from the user's current auth.py.
    return bool(re.fullmatch(r"[^@\s]+@gmail\.com", email.strip(), re.IGNORECASE))


def validate_password(password):
    return isinstance(password, str) and len(password) >= 12


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, ITERATIONS
    ).hex()


def _hash_token(token, salt):
    return hashlib.sha256((salt + token).encode("utf-8")).hexdigest()


def _utc_now():
    return datetime.now(timezone.utc)


def _issue_token(user_id, purpose, token_value=None):
    lifetime = TOKEN_LIFETIME_MINUTES[purpose]
    token_value = token_value or secrets.token_urlsafe(32)
    salt = secrets.token_hex(16)
    token_hash = _hash_token(token_value, salt)
    expires_at = (_utc_now() + timedelta(minutes=lifetime)).isoformat()

    with get_connection() as connection:
        # Invalidate any previous unused token of the same purpose.
        connection.execute(
            """
            UPDATE account_tokens SET used_at = ?
            WHERE user_id = ? AND purpose = ? AND used_at IS NULL
            """,
            (_utc_now().isoformat(), user_id, purpose),
        )
        connection.execute(
            """
            INSERT INTO account_tokens
                (user_id, purpose, token_hash, token_salt, expires_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, purpose, token_hash, salt, expires_at),
        )
    return token_value


def _rate_limited(user_id, purpose):
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT COUNT(*) AS count
            FROM account_tokens
            WHERE user_id = ? AND purpose = ?
              AND created_at >= datetime('now', ?)
            """,
            (user_id, purpose, f"-{RATE_LIMIT_SECONDS} seconds"),
        ).fetchone()
    return bool(row and row["count"] >= 1)


def create_account(username, email, password):
    username = username.strip()
    email = email.strip().lower()

    if not validate_username(username):
        return False, "Username must be 4–20 characters."
    if not validate_email(email):
        return False, "Please enter a valid Gmail address."
    if not validate_password(password):
        return False, "Password must contain at least 12 characters."

    salt = secrets.token_bytes(32)
    password_hash = hash_password(password, salt)

    try:
        with get_connection() as connection:
            connection.execute(
                """
                INSERT INTO users
                    (username, email, password_hash, password_salt, email_verified)
                VALUES (?, ?, ?, ?, 0)
                """,
                (username, email, password_hash, salt.hex()),
            )
            user = connection.execute(
                "SELECT user_id FROM users WHERE email = ? COLLATE NOCASE",
                (email,),
            ).fetchone()
        sent, message = send_verification_code(email)
        if sent:
            return True, "Account created. Check your email for the 6-digit verification code."
        return True, "Account created, but the verification email could not be sent. Use Resend verification after checking email settings."
    except Exception as error:
        if "UNIQUE constraint failed" in str(error):
            return False, "Username or email is already registered."
        return False, "Account could not be created."


def send_verification_code(email):
    email = email.strip().lower()
    with get_connection() as connection:
        user = connection.execute(
            "SELECT user_id, email_verified FROM users WHERE email = ? COLLATE NOCASE",
            (email,),
        ).fetchone()
    if not user:
        return False, "If the account exists, a verification email can be sent."
    if user["email_verified"]:
        return True, "This email is already verified."
    if _rate_limited(user["user_id"], "verify_email"):
        return False, "Please wait at least one minute before requesting another code."

    code = f"{secrets.randbelow(1_000_000):06d}"
    _issue_token(user["user_id"], "verify_email", code)

    from modules.email_service import send_verification_email
    return send_verification_email(email, code)


def verify_email(email, code):
    email = email.strip().lower()
    code = str(code).strip()
    if not re.fullmatch(r"\d{6}", code):
        return False, "Enter the 6-digit code."

    with get_connection() as connection:
        user = connection.execute(
            "SELECT user_id, email_verified FROM users WHERE email = ? COLLATE NOCASE",
            (email,),
        ).fetchone()
        if not user:
            return False, "The code is invalid or expired."
        if user["email_verified"]:
            return True, "Email already verified."

        token = connection.execute(
            """
            SELECT * FROM account_tokens
            WHERE user_id = ? AND purpose = 'verify_email' AND used_at IS NULL
            ORDER BY token_id DESC LIMIT 1
            """,
            (user["user_id"],),
        ).fetchone()
        if not token:
            return False, "The code is invalid or expired."
        if datetime.fromisoformat(token["expires_at"]) <= _utc_now():
            return False, "The code has expired. Request a new one."
        if token["attempts"] >= MAX_TOKEN_ATTEMPTS:
            return False, "Too many attempts. Request a new code."

        attempted_hash = _hash_token(code, token["token_salt"])
        if not hmac.compare_digest(attempted_hash, token["token_hash"]):
            connection.execute(
                "UPDATE account_tokens SET attempts = attempts + 1 WHERE token_id = ?",
                (token["token_id"],),
            )
            return False, "Incorrect verification code."

        now = _utc_now().isoformat()
        connection.execute(
            "UPDATE users SET email_verified = 1 WHERE user_id = ?",
            (user["user_id"],),
        )
        connection.execute(
            "UPDATE account_tokens SET used_at = ? WHERE token_id = ?",
            (now, token["token_id"]),
        )
    return True, "Email verified successfully. You can now log in."


def authenticate_user(username, password):
    with get_connection() as connection:
        user = connection.execute(
            "SELECT * FROM users WHERE username = ? COLLATE NOCASE",
            (username.strip(),),
        ).fetchone()
    if user is None:
        return None

    salt = bytes.fromhex(user["password_salt"])
    attempted_hash = hash_password(password, salt)
    if not hmac.compare_digest(attempted_hash, user["password_hash"]):
        return None

    return {
        "user_id": user["user_id"],
        "username": user["username"],
        "email": user["email"],
        "email_verified": bool(user["email_verified"]),
    }


def request_password_reset(email, reset_base_url):
    email = email.strip().lower()
    with get_connection() as connection:
        user = connection.execute(
            "SELECT user_id, email, email_verified FROM users WHERE email = ? COLLATE NOCASE",
            (email,),
        ).fetchone()

    # Same outward response whether or not an account exists.
    generic = "If an eligible account exists, a password-reset email will be sent."
    if not user or not user["email_verified"]:
        return True, generic
    if _rate_limited(user["user_id"], "password_reset"):
        return True, generic

    token = _issue_token(user["user_id"], "password_reset")
    reset_url = f"{reset_base_url.rstrip('/')}?reset_token={token}"

    from modules.email_service import send_password_reset_email
    sent, _ = send_password_reset_email(email, reset_url)
    return True, generic


def reset_password(token, new_password):
    if not validate_password(new_password):
        return False, "Password must contain at least 12 characters."
    if not token or len(token) > 200:
        return False, "This reset link is invalid or expired."

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT * FROM account_tokens
            WHERE purpose = 'password_reset' AND used_at IS NULL
            ORDER BY token_id DESC
            """
        ).fetchall()

        matched = None
        for row in rows:
            candidate = _hash_token(token, row["token_salt"])
            if hmac.compare_digest(candidate, row["token_hash"]):
                matched = row
                break

        if not matched:
            return False, "This reset link is invalid or has already been used."
        if datetime.fromisoformat(matched["expires_at"]) <= _utc_now():
            return False, "This reset link has expired. Request another one."

        salt = secrets.token_bytes(32)
        new_hash = hash_password(new_password, salt)
        connection.execute(
            """
            UPDATE users SET password_hash = ?, password_salt = ?
            WHERE user_id = ?
            """,
            (new_hash, salt.hex(), matched["user_id"]),
        )
        connection.execute(
            """
            UPDATE account_tokens SET used_at = ?
            WHERE token_id = ?
            """,
            (_utc_now().isoformat(), matched["token_id"]),
        )
        # Invalidate all other outstanding reset links for this user.
        connection.execute(
            """
            UPDATE account_tokens SET used_at = ?
            WHERE user_id = ? AND purpose = 'password_reset' AND used_at IS NULL
            """,
            (_utc_now().isoformat(), matched["user_id"]),
        )
    return True, "Password updated. You can now log in."


def send_username_recovery(email):
    email = email.strip().lower()
    with get_connection() as connection:
        user = connection.execute(
            "SELECT username, email_verified FROM users WHERE email = ? COLLATE NOCASE",
            (email,),
        ).fetchone()

    generic = "If a verified account exists for that email, username recovery instructions will be sent."
    if not user or not user["email_verified"]:
        return True, generic

    from modules.email_service import send_username_recovery_email
    sent, detail = send_username_recovery_email(email, user["username"])

    if sent:
        print("USERNAME RECOVERY: Brevo accepted the email request.")
    else:
        # Keep the same generic message in the UI to avoid revealing
        # whether an email address is registered, but log the delivery error
        # in the server terminal for debugging.
        print("USERNAME RECOVERY EMAIL FAILED:", detail)

    return True, generic
