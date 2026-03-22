"""
Chart summary emails — same style as the main Job Explorer project.

Priority:
  1) SendGrid API — SENDGRID_API_KEY + FROM_EMAIL (matches devops-jobx-notifier)
  2) SMTP — SMTP_HOST, SMTP_USER, SMTP_PASSWORD (+ optional MAIL_FROM, PORT, SMTP_USE_SSL)

If neither is configured, the app uses "demo mode": no send, friendly message (not a hard error).
"""

from __future__ import annotations

import importlib.util
import os
from email.message import EmailMessage
from pathlib import Path
from typing import Any

import requests
import smtplib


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


def _sendgrid_configured() -> bool:
    key = (os.getenv("SENDGRID_API_KEY") or "").strip()
    from_email = (os.getenv("FROM_EMAIL") or "").strip()
    return bool(key and from_email)


def _smtp_configured() -> bool:
    host = (os.getenv("SMTP_HOST") or "").strip()
    user = (os.getenv("SMTP_USER") or "").strip()
    password = (os.getenv("SMTP_PASSWORD") or "").strip()
    return bool(host and user and password)


def email_is_configured() -> bool:
    """True if at least one send path is available."""
    return _sendgrid_configured() or _smtp_configured()


def _send_via_sendgrid(
    *,
    subject: str,
    body_text: str,
    recipients: list[str],
) -> tuple[bool, str]:
    api_key = (os.getenv("SENDGRID_API_KEY") or "").strip()
    from_email = (os.getenv("FROM_EMAIL") or "").strip()
    url = "https://api.sendgrid.com/v3/mail/send"
    payload: dict[str, Any] = {
        "personalizations": [{"to": [{"email": e} for e in recipients]}],
        "from": {"email": from_email},
        "subject": subject,
        "content": [{"type": "text/plain", "value": body_text}],
    }
    try:
        response = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=25,
        )
    except requests.RequestException as exc:
        return False, f"SendGrid request failed: {exc!s}"

    if response.status_code in (200, 201, 202):
        return True, ""
    return False, f"SendGrid HTTP {response.status_code}: {response.text[:200]}"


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


def _send_via_smtp(
    *,
    subject: str,
    body_text: str,
    recipients: list[str],
) -> tuple[bool, str]:
    cfg = _smtp_settings()
    if not cfg["mail_from"]:
        return False, "Set MAIL_FROM or SMTP_USER as the sender address."

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg["mail_from"]
    msg["To"] = ", ".join(recipients)
    msg.set_content(body_text)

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
        "(Sent from the Job Explorer chart page.)",
    ]
    return "\n".join(lines)


def send_chart_summary_email(
    *,
    keyword: str,
    limit: int,
    summary: dict[str, Any],
) -> tuple[str, str]:
    """
    Try to send chart summary email.

    Returns (outcome, message):
      ("sent", "") — success
      ("demo", str) — no provider configured; str is user-facing hint
      ("error", str) — failure (bad config, API error, etc.)
    """
    recipients = load_notification_recipients()
    if not recipients:
        return "error", "No recipient addresses in data/email_addresses.py."

    subject = f"Job chart summary: {keyword} ({summary.get('total_jobs')} listings)"
    body = build_chart_summary_body(keyword=keyword, limit=limit, summary=summary)

    if _sendgrid_configured():
        ok, err = _send_via_sendgrid(
            subject=subject, body_text=body, recipients=recipients
        )
        return ("sent", "") if ok else ("error", err)

    if _smtp_configured():
        ok, err = _send_via_smtp(
            subject=subject, body_text=body, recipients=recipients
        )
        return ("sent", "") if ok else ("error", err)

    return (
        "demo",
        "Demo mode: email not sent. Add SENDGRID_API_KEY and FROM_EMAIL to your .env "
        "(same as the main Job Explorer project), or set SMTP_HOST, SMTP_USER, and SMTP_PASSWORD.",
    )
