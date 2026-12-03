from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from typing import Any

import httpx


def send_smtp_email(
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_pass: str,
    smtp_from: str,
    notify_email: str,
    subject: str,
    body: str,
) -> dict[str, Any]:
    """Send an email via SMTP.

    Adapted from job-automation's notify.mjs SMTP integration.
    """
    message = EmailMessage()
    message["From"] = smtp_from
    message["To"] = notify_email
    message["Subject"] = subject
    message.set_content(body)

    try:
        smtp_context = ssl.create_default_context()
        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.starttls(context=smtp_context)
            server.login(smtp_user, smtp_pass)
            server.send_message(message)
        return {"status": "sent", "details": "SMTP delivery successful"}
    except Exception as e:
        return {"status": "error", "details": str(e)}


def send_telegram_message(
    bot_token: str,
    chat_id: str,
    text: str,
) -> dict[str, Any]:
    """Send a message via Telegram Bot API.

    Adapted from job-automation's Telegram notification support.
    """
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "Markdown"}

    try:
        resp = httpx.post(url, json=payload, timeout=10.0)
        resp.raise_for_status()
        return {"status": "sent", "details": "Telegram delivery successful"}
    except Exception as e:
        return {"status": "error", "details": str(e)}


def notify_job_update(
    smtp_config: dict[str, str],
    telegram_config: dict[str, str],
    circular_title: str,
    circular_id: str,
    action: str = "updated",
) -> dict[str, Any]:
    """Send notifications about a circular update.

    Combines SMTP and Telegram notifications, adapted from
    job-automation's notifyJob pattern.
    """
    results: dict[str, Any] = {}

    # SMTP notification
    if smtp_config.get("enabled", False):
        subject = f"Niyom Circular {action}: {circular_title[:60]}"
        body = f"""

{circular_title}

Circular ID: {circular_id}
Status: {action}

View in dashboard: (link would be here)

--
This is an automated message from Niyom.
For more information visit: https://github.com/nurunnobejisan/niyom
"""
        result = send_smtp_email(
            smtp_host=smtp_config.get("host", "smtp.example.com"),
            smtp_port=int(smtp_config.get("port", "587")),
            smtp_user=smtp_config.get("user", ""),
            smtp_pass=smtp_config.get("pass", ""),
            smtp_from=smtp_config.get("from", "Niyom Updates <noreply@example.com>"),
            notify_email=smtp_config.get("to", ""),
            subject=subject,
            body=body,
        )
        results["smtp"] = result

    # Telegram notification
    if telegram_config.get("enabled", False):
        text = f"*Niyom Circular {action}*\\n\\n"
        text += f"{circular_title}\\n"
        text += f"ID: {circular_id}\\n"
        text += f"Status: {action}\\n"
        results["telegram"] = send_telegram_message(
            bot_token=telegram_config.get("bot_token", ""),
            chat_id=telegram_config.get("chat_id", ""),
            text=text,
        )

    return results
