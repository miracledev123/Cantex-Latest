"""Email alert helpers for the CANTEX-SWAP bot worker.

Sends alerts via Gmail SMTP using an App Password stored in GMAIL_APP_PASSWORD.
All sends are best-effort and will never raise — the caller always continues.
"""

from __future__ import annotations

import os
import smtplib
import ssl
import time
from email.mime.text import MIMEText

GMAIL_USER = "olowookerejohnmbg@gmail.com"
ALERT_TO   = "olowookerejohnmbg@gmail.com"

# Minimum seconds between repeat alerts of the same type so we don't spam.
_ALERT_COOLDOWN_SEC = 600  # 10 minutes
_last_sent: dict[str, float] = {}


def _can_send(key: str) -> bool:
    now = time.monotonic()
    if now - _last_sent.get(key, 0) < _ALERT_COOLDOWN_SEC:
        return False
    _last_sent[key] = now
    return True


def _send(subject: str, body: str, key: str) -> None:
    """Send a plain-text email. Silently swallows all errors."""
    if not _can_send(key):
        return
    password = os.environ.get("GMAIL_APP_PASSWORD", "").strip().replace(" ", "")
    if not password:
        print("[alerts] GMAIL_APP_PASSWORD not set — skipping alert", flush=True)
        return
    msg = MIMEText(body, "plain")
    msg["Subject"] = subject
    msg["From"]    = GMAIL_USER
    msg["To"]      = ALERT_TO
    try:
        ctx = ssl.create_default_context()
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ctx) as smtp:
            smtp.login(GMAIL_USER, password)
            smtp.sendmail(GMAIL_USER, [ALERT_TO], msg.as_string())
        print(f"[alerts] sent: {subject}", flush=True)
    except Exception as exc:
        print(f"[alerts] failed to send alert: {exc}", flush=True)


def send_worker_crashed(exc: BaseException) -> None:
    _send(
        subject="[CANTEX-SWAP] Bot worker crashed",
        body=(
            "The CANTEX-SWAP bot worker has crashed and stopped.\n\n"
            f"Error: {exc.__class__.__name__}: {exc}\n\n"
            "The bot is NOT executing swaps. Please check the Replit dashboard "
            "and restart the Bot Worker workflow.\n\n"
            "-- CANTEX-SWAP"
        ),
        key="worker_crashed",
    )


def send_worker_offline(stale_sec: float) -> None:
    minutes = int(stale_sec // 60)
    _send(
        subject="[CANTEX-SWAP] Bot worker appears offline",
        body=(
            f"The CANTEX-SWAP bot worker heartbeat has not been updated for "
            f"{minutes} minute(s).\n\n"
            "The bot may have frozen or crashed. Please check the Replit dashboard "
            "and restart the Bot Worker workflow if needed.\n\n"
            "-- CANTEX-SWAP"
        ),
        key="worker_offline",
    )


def send_worker_recovered() -> None:
    _send(
        subject="[CANTEX-SWAP] Bot worker is back online",
        body=(
            "The CANTEX-SWAP bot worker heartbeat has resumed — the bot is back online "
            "and monitoring gas fees.\n\n"
            "-- CANTEX-SWAP"
        ),
        key="worker_recovered",
    )
