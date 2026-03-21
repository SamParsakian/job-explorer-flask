"""
Optional SMTP email — used by the chart “email summary” action.

Set in .env (or the environment):
  SMTP_HOST       — e.g. smtp.gmail.com
  SMTP_PORT       — e.g. 587 (STARTTLS) or 465 (SSL)
  SMTP_USER       — login username
  SMTP_PASSWORD   — app password or SMTP password
  MAIL_FROM       — optional From address (defaults to SMTP_USER)

For SSL on port 465, set SMTP_USE_SSL=1

If any required value is missing, the UI stays available but sending is disabled.
"""

from __future__ import annotations

import importlib.util
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path
from typing import Any


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_notification_recipients() -> list[str]:
    """Load NOTIFICATION_RECIPIENTS from data/email_addresses.py."""
    path = _project_root() / "data" / "email_addresses.py"
    if not path.is_file():
        return []
    spec = importlib.util.spec_from_file_location("email_addresses", path)
    if spec is None or spec.loader is None:
        return []
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    raw = getattr(module, "NOTIFICATION_RECIPIENTS", [])
    if not isinstance(raw, (list, tuple)):
        return []
    out: list[str] = []
    for item in raw:
        addr = str(item).strip()
        if addr and "@" in addr:
            out.append(addr)
    return out


def email_is_configured() -> bool:
    host = (os.getenv("SMTP_HOST") or "").strip()
    user = (os.getenv("SMTP_USER") or "").strip()
    password = (os.getenv("SMTP_PASSWORD") or "").strip()
    return bool(host and user and password)


def _smtp_settings() -> dict[str, Any]:
    use_ssl = (os.getenv("SMTP_USE_SSL") or "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )
    port_raw = (os.getenv("SMTP_PORT") or ("465" if use_ssl else "587")).strip()
    try:
        port = int(port_raw)
    except ValueError:
        port = 465 if use_ssl else 587
    mail_from = (os.getenv("MAIL_FROM") or os.getenv("SMTP_USER") or "").strip()
    return {
        "host": (os.getenv("SMTP_HOST") or "").strip(),
        "port": port,
        "user": (os.getenv("SMTP_USER") or "").strip(),
        "password": (os.getenv("SMTP_PASSWORD") or "").strip(),
        "mail_from": mail_from,
        "use_ssl": use_ssl,
    }


def send_plain_email(
    *,
    subject: str,
    body: str,
    recipients: list[str],
) -> tuple[bool, str]:
    """Send a plain-text email. Returns (ok, error_message)."""
    if not recipients:
        return False, "No recipient addresses configured in data/email_addresses.py."

    cfg = _smtp_settings()
    if not cfg["host"] or not cfg["user"] or not cfg["password"]:
        return (
            False,
            "SMTP is not configured (set SMTP_HOST, SMTP_USER, SMTP_PASSWORD).",
        )
    if not cfg["mail_from"]:
        return False, "MAIL_FROM or SMTP_USER must be set as the sender address."

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg["mail_from"]
    msg["To"] = ", ".join(recipients)
    msg.set_content(body)

    try:
        if cfg["use_ssl"]:
            with smtplib.SMTP_SSL(
                cfg["host"], cfg["port"], timeout=20
            ) as server:
                server.login(cfg["user"], cfg["password"])
                server.send_message(msg)
        else:
            with smtplib.SMTP(cfg["host"], cfg["port"], timeout=20) as server:
                server.starttls()
                server.login(cfg["user"], cfg["password"])
                server.send_message(msg)
    except smtplib.SMTPException as exc:
        return False, f"SMTP error: {exc!s}"
    except OSError as exc:
        return False, f"Network error: {exc!s}"

    return True, ""


def build_chart_summary_body(
    *,
    keyword: str,
    limit: int,
    summary: dict[str, Any],
) -> str:
    """Short plain-text body for the chart notification."""
    lines = [
        "Job Explorer — chart summary",
        "",
        f"Keyword: {keyword}",
        f"Limit: {limit}",
        f"Total listings returned: {summary.get('total_jobs')}",
        f"Top city: {summary.get('top_city')}",
        f"Listings in top city: {summary.get('top_city_count')}",
        "",
        "(Sent automatically from the Job Explorer chart page.)",
    ]
    return "\n".join(lines)


def send_chart_summary_email(
    *,
    keyword: str,
    limit: int,
    summary: dict[str, Any],
) -> tuple[bool, str]:
    recipients = load_notification_recipients()
    subject = f"Job chart summary: {keyword} ({summary.get('total_jobs')} listings)"
    body = build_chart_summary_body(keyword=keyword, limit=limit, summary=summary)
    return send_plain_email(subject=subject, body=body, recipients=recipients)
