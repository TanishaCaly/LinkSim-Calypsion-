"""
Per-user auth for LinkSim (demo scope).

Real accounts backed by the User table — signup + login, passwords hashed
with PBKDF2 (stdlib hashlib, no extra dependency needed for a demo). Session
tokens are held in memory only (token -> user_id), same as before: they
vanish on server restart, and the frontend keeps the token in
sessionStorage, so a session naturally ends when the browser tab closes.

Full role-based / admin access is a later phase — for now every user simply
owns their own scenarios and cannot see anyone else's (enforced in the
scenarios routes via require_auth below).
"""
import hashlib
import logging
import os
import secrets
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend import email_service
from backend.storage import get_db
from backend.storage.models import User

logger = logging.getLogger("linksim.auth")

# How long an emailed link stays valid.
_VERIFY_TTL = timedelta(hours=24)
_RESET_TTL = timedelta(hours=1)

# Throttle: don't re-send a verification / reset email more than once per this
# window per account. Prevents using resend-verification / forgot-password to
# spam someone's inbox. Enforced from the token's issue time, which we recover
# from its expiry (issue = expires - TTL), so it needs no extra state and
# survives a restart. The caller's response is identical whether we sent or
# skipped, so this leaks nothing about which accounts exist.
_RESEND_COOLDOWN = timedelta(seconds=60)


def _within_cooldown(expires, ttl: timedelta) -> bool:
    """True if a token with this expiry was issued less than the cooldown ago,
    i.e. we sent an email very recently and should skip re-sending."""
    if expires is None:
        return False
    issued_at = expires - ttl
    return datetime.utcnow() - issued_at < _RESEND_COOLDOWN

# Tester build (desktop_launcher.py sets LINKSIM_DESKTOP=1): no login screen —
# /auto signs in as one local user. Off in development.
_DESKTOP = os.getenv("LINKSIM_DESKTOP", "").strip() == "1"
_DESKTOP_USER = "local"

# token -> user_id. In-memory by design (see module docstring).
_active_sessions: dict[str, int] = {}

router = APIRouter(prefix="/api/auth", tags=["auth"])
_bearer = HTTPBearer(auto_error=False)

_PBKDF2_ITERATIONS = 260_000


def _hash_password(password: str, salt: Optional[bytes] = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return f"{salt.hex()}${digest.hex()}"


def _verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_hex, _ = stored_hash.split("$", 1)
    except ValueError:
        return False
    salt = bytes.fromhex(salt_hex)
    return secrets.compare_digest(_hash_password(password, salt), stored_hash)


class SignupRequest(BaseModel):
    # Username is now an optional display name — email is the primary identity.
    username: Optional[str] = None
    password: str
    email: Optional[str] = None


_MIN_PASSWORD = 8


class LoginRequest(BaseModel):
    # Email is the primary login, but a username still works too. `identifier`
    # is the new field; `username` is accepted for backward compatibility.
    identifier: Optional[str] = None
    username: Optional[str] = None
    password: str

    @property
    def login_id(self) -> str:
        return (self.identifier or self.username or "").strip()


class VerifyEmailRequest(BaseModel):
    token: str


class ResendVerificationRequest(BaseModel):
    # Either a username or an email — whichever the user has to hand.
    identifier: str


class ForgotPasswordRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    token: str
    password: str


class AuthResponse(BaseModel):
    token: str
    username: str
    user_id: int


class MessageResponse(BaseModel):
    status: str
    message: str


def _evict_user_sessions(user_id: int) -> None:
    """Drop every in-memory session token for this user (used after a password
    reset so any still-open session can no longer act)."""
    for tok in [t for t, uid in _active_sessions.items() if uid == user_id]:
        _active_sessions.pop(tok, None)


def _issue(ttl: timedelta):
    """Make a (raw_token, hash, expiry) triple for an emailed link."""
    raw, token_hash = email_service.generate_token()
    return raw, token_hash, datetime.utcnow() + ttl


def _unique_username_from_email(email: str, db: Session) -> str:
    """Derive a unique display username from an email when the user gave none.
    Uses the local part (before @), then appends a number if it's taken."""
    base = "".join(ch for ch in email.split("@", 1)[0] if ch.isalnum() or ch in ("_", "-", ".")) or "user"
    base = base[:90]  # leave room for a numeric suffix within the 100-char column
    candidate = base
    n = 1
    while db.query(User).filter(User.username == candidate).first() is not None:
        n += 1
        candidate = f"{base}{n}"
    return candidate


@router.post("/signup", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, background: BackgroundTasks, db: Session = Depends(get_db)):
    username = (payload.username or "").strip()
    email = (payload.email or "").strip().lower() or None
    if not payload.password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password is required")
    if len(payload.password) < _MIN_PASSWORD:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"Password must be at least {_MIN_PASSWORD} characters")
    # Email is the primary identity — required, verified, and used for reset.
    if email is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email is required")
    if "@" not in email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Enter a valid email address")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists")
    # Username is an optional display name now. If given it must be unique; if
    # omitted, derive a unique one from the email so the (unique, non-null)
    # column and the owner-per-scenario display still work.
    if username:
        if db.query(User).filter(User.username == username).first():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already taken")
    else:
        username = _unique_username_from_email(email, db)

    raw_token, token_hash, expires = _issue(_VERIFY_TTL)
    user = User(
        username=username,
        email=email,
        password_hash=_hash_password(payload.password),
        email_verified=False,
        verification_token_hash=token_hash,
        verification_expires=expires,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Send after the response (and don't fail the signup if mail is down — the
    # account exists and the user can hit "resend verification").
    background.add_task(_safe_send_verification, email, raw_token)
    return MessageResponse(
        status="ok",
        message="Account created. Check your email for a verification link to activate your account.",
    )


def _safe_send_verification(email: str, raw_token: str) -> None:
    try:
        email_service.send_verification_email(email, raw_token)
    except email_service.EmailNotConfigured:
        pass  # already logged with the link; dev flow continues
    except Exception:  # noqa: BLE001 — never let a mail failure crash the task
        logger.exception("Failed to send verification email to %s", email)


def _safe_send_reset(email: str, raw_token: str) -> None:
    try:
        email_service.send_reset_email(email, raw_token)
    except email_service.EmailNotConfigured:
        pass
    except Exception:  # noqa: BLE001
        logger.exception("Failed to send password-reset email to %s", email)


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    ident = payload.login_id
    # Email is the primary login; a username still works. Match either — email
    # case-insensitively (it's stored lower-cased), username exactly.
    user = (db.query(User)
            .filter((User.email == ident.lower()) | (User.username == ident))
            .first())
    if not user or not _verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email/username or password")
    if not user.email_verified:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Email not verified")

    token = secrets.token_urlsafe(32)
    _active_sessions[token] = user.id
    return AuthResponse(token=token, username=user.username, user_id=user.id)


@router.post("/verify-email", response_model=MessageResponse)
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)):
    token_hash = email_service.hash_token(payload.token.strip())
    user = db.query(User).filter(User.verification_token_hash == token_hash).first()
    if user is None or user.verification_expires is None or user.verification_expires < datetime.utcnow():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="This verification link is invalid or has expired.")
    user.email_verified = True
    user.verification_token_hash = None
    user.verification_expires = None
    db.commit()
    return MessageResponse(status="ok", message="Email verified. You can now sign in.")


@router.post("/resend-verification", response_model=MessageResponse)
def resend_verification(payload: ResendVerificationRequest, background: BackgroundTasks,
                        db: Session = Depends(get_db)):
    ident = payload.identifier.strip()
    ident_lower = ident.lower()
    user = (db.query(User)
            .filter((User.username == ident) | (User.email == ident_lower))
            .first())
    # Only act for a real, still-unverified account — but always answer the same
    # so this can't be used to probe which usernames/emails exist. Skip if we
    # emailed this account within the cooldown (anti-spam).
    if (user is not None and user.email and not user.email_verified
            and not _within_cooldown(user.verification_expires, _VERIFY_TTL)):
        raw_token, token_hash, expires = _issue(_VERIFY_TTL)
        user.verification_token_hash = token_hash
        user.verification_expires = expires
        db.commit()
        background.add_task(_safe_send_verification, user.email, raw_token)
    return MessageResponse(
        status="ok",
        message="If that account exists and still needs verifying, we've sent a new link.",
    )


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(payload: ForgotPasswordRequest, background: BackgroundTasks,
                    db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    # Skip if we emailed a reset link to this account within the cooldown.
    if user is not None and not _within_cooldown(user.reset_expires, _RESET_TTL):
        raw_token, token_hash, expires = _issue(_RESET_TTL)
        user.reset_token_hash = token_hash
        user.reset_expires = expires
        db.commit()
        background.add_task(_safe_send_reset, email, raw_token)
    # Same answer whether or not the email matched (no account enumeration).
    return MessageResponse(
        status="ok",
        message="If an account with that email exists, we've sent a password-reset link.",
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    if len(payload.password) < _MIN_PASSWORD:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"Password must be at least {_MIN_PASSWORD} characters")
    token_hash = email_service.hash_token(payload.token.strip())
    user = db.query(User).filter(User.reset_token_hash == token_hash).first()
    if user is None or user.reset_expires is None or user.reset_expires < datetime.utcnow():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="This password-reset link is invalid or has expired.")
    user.password_hash = _hash_password(payload.password)
    user.reset_token_hash = None
    user.reset_expires = None
    # A password reset usually means the account may be compromised — kill any
    # session that's still open under the old password.
    _evict_user_sessions(user.id)
    db.commit()
    return MessageResponse(status="ok", message="Your password has been reset. You can now sign in.")


@router.post("/auto", response_model=AuthResponse)
def auto_login(db: Session = Depends(get_db)):
    """Tester build only: sign in as the local user (created on first use)."""
    if not _DESKTOP:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    user = db.query(User).filter(User.username == _DESKTOP_USER).first()
    if user is None:
        # A random password nobody knows — this user only signs in via /auto.
        # Created already-verified so the email gate never applies on desktop.
        user = User(username=_DESKTOP_USER, password_hash=_hash_password(secrets.token_urlsafe(32)),
                    email_verified=True)
        db.add(user)
        db.commit()
        db.refresh(user)

    token = secrets.token_urlsafe(32)
    _active_sessions[token] = user.id
    return AuthResponse(token=token, username=user.username, user_id=user.id)


@router.post("/logout")
def logout(creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer)):
    if creds is not None:
        _active_sessions.pop(creds.credentials, None)
    return {"status": "ok"}


def session_user_id(request: Request, creds: Optional[HTTPAuthorizationCredentials]) -> Optional[int]:
    """The signed-in user's id, or None. Shared with the license check."""
    token = creds.credentials if creds is not None else None
    # The live-progress stream (browser EventSource) can't send headers, so it
    # passes the token as ?token=… — accepted on that route only.
    if token is None and request.url.path.endswith("/stream"):
        token = request.query_params.get("token")
    return _active_sessions.get(token) if token is not None else None


def require_auth(
    request: Request,
    creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    db: Session = Depends(get_db),
) -> int:
    """FastAPI dependency — raise 401 unless a valid session token is presented,
    or 403 if the token is valid but the account is deactivated. Access itself
    comes from the license (backend/licensing.py). Returns the current user's
    id (not username) so route handlers can filter their queries by owner."""
    user_id = session_user_id(request, creds)
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account deactivated")

    return user_id
