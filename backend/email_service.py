"""
Transactional email for LinkSim — verify-email and password-reset links.

Sends through a plain SMTP server configured with environment variables (no
third-party dependency; stdlib smtplib only):

    SMTP_HOST          mail server hostname
    SMTP_PORT          port (default 587)
    SMTP_USER          login username (optional; omit for an open relay)
    SMTP_PASSWORD      login password (optional)
    SMTP_FROM          the From address (default: SMTP_USER, else no-reply@linksim)
    SMTP_STARTTLS      "1"/"true" to upgrade with STARTTLS (default on)
    LINKSIM_PUBLIC_URL base URL the links point at, e.g. https://app.example.com
                       (default http://localhost:5173 for development)

If SMTP_HOST is not set, nothing is sent: the link is logged at WARNING so the
flow still works in development, and the API surfaces a 503 so a misconfigured
production deployment is obvious rather than silently dropping mail.

Tokens: generate_token() returns (raw, hash). The raw token goes only into the
emailed URL; only its SHA-256 hash is stored (see User.verification_token_hash),
so a database leak can't be replayed as a live link.
"""
import hashlib
import logging
import os
import secrets
import smtplib
from email.message import EmailMessage
from urllib.parse import quote

logger = logging.getLogger("linksim.email")


class EmailNotConfigured(RuntimeError):
    """Raised when a send is requested but no SMTP server is configured."""


def generate_token() -> tuple[str, str]:
    """Return (raw_token, sha256_hash). Store the hash, email the raw token."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _public_url() -> str:
    return (os.getenv("LINKSIM_PUBLIC_URL") or "http://localhost:5173").rstrip("/")


def verification_link(raw_token: str) -> str:
    return f"{_public_url()}/verify-email?token={quote(raw_token, safe='')}"


def reset_link(raw_token: str) -> str:
    return f"{_public_url()}/reset-password?token={quote(raw_token, safe='')}"


def _smtp_configured() -> bool:
    return bool((os.getenv("SMTP_HOST") or "").strip())


def _send(to: str, subject: str, body: str) -> None:
    """Deliver one plain-text message, or log it if SMTP isn't configured."""
    host = (os.getenv("SMTP_HOST") or "").strip()
    if not host:
        logger.warning(
            "SMTP not configured (SMTP_HOST unset) — not sending %r to %s. "
            "Message body:\n%s", subject, to, body,
        )
        raise EmailNotConfigured("Email delivery is not configured on this server.")

    port = int((os.getenv("SMTP_PORT") or "587").strip())
    user = (os.getenv("SMTP_USER") or "").strip() or None
    password = os.getenv("SMTP_PASSWORD") or None
    sender = (os.getenv("SMTP_FROM") or "").strip() or user or "no-reply@linksim.local"
    starttls = (os.getenv("SMTP_STARTTLS") or "1").strip().lower() in ("1", "true", "yes", "on")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to
    msg.set_content(body)

    with smtplib.SMTP(host, port, timeout=30) as server:
        if starttls:
            server.starttls()
        if user and password:
            server.login(user, password)
        server.send_message(msg)
    logger.info("Sent %r to %s", subject, to)


def send_verification_email(to: str, raw_token: str) -> None:
    link = verification_link(raw_token)
    body = (
        "Welcome to LinkSim!\n\n"
        "Please confirm your email address to activate your account:\n\n"
        f"{link}\n\n"
        "This link expires in 24 hours. If you didn't create a LinkSim account, "
        "you can ignore this email.\n"
    )
    _send(to, "Verify your LinkSim email", body)


def send_reset_email(to: str, raw_token: str) -> None:
    link = reset_link(raw_token)
    body = (
        "We received a request to reset your LinkSim password.\n\n"
        "Set a new password here:\n\n"
        f"{link}\n\n"
        "This link expires in 1 hour. If you didn't request a password reset, "
        "you can safely ignore this email — your password won't change.\n"
    )
    _send(to, "Reset your LinkSim password", body)
