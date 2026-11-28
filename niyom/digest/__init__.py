"""Digest generation and delivery (Telegram / email), topic-filtered."""

from __future__ import annotations

import json
import os
import smtplib
import urllib.parse
import urllib.request
from collections.abc import Iterable
from email.message import EmailMessage

from niyom.models import Circular


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def filter_by_topic(circulars: Iterable[Circular], topics: list[str] | None) -> list[Circular]:
    if not topics:
        return list(circulars)
    wanted = {t.strip().lower() for t in topics if t.strip()}
    out = []
    for c in circulars:
        if wanted & {t.lower() for t in (c.topics or [])}:
            out.append(c)
    return out


def build_digest_text(circulars: list[Circular], title: str = "Niyom digest") -> str:
    lines = [title, ""]
    if not circulars:
        lines.append("No new circulars.")
        return "\n".join(lines)
    for c in circulars:
        lines.append(f"- [{c.department or '?'}] {c.title} ({c.date})")
        if c.pdf_url:
            lines.append(f"  {c.pdf_url}")
    lines.append("")
    lines.append("Niyom is not legal/compliance advice. Verify against the original.")
    return "\n".join(lines)


def send_telegram(text: str, *, dry_run: bool = False) -> bool:
    token = _env("TELEGRAM_BOT_TOKEN")
    chat = _env("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return False
    if dry_run:
        print("[dry-run] Telegram ->", chat, "\n", text)
        return True
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.status == 200


def send_email(text: str, subject: str = "Niyom digest", *, dry_run: bool = False) -> bool:
    host = _env("SMTP_HOST")
    if not host:
        # Try Resend
        key = _env("RESEND_API_KEY")
        if key:
            return _send_resend(text, subject, key, dry_run=dry_run)
        return False
    port = int(_env("SMTP_PORT") or "587")
    user = _env("SMTP_USER")
    passwd = _env("SMTP_PASS")
    mail_from = _env("MAIL_FROM") or user
    mail_to = [x.strip() for x in _env("MAIL_TO").split(",") if x.strip()]
    if not mail_to:
        return False
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = mail_from
    msg["To"] = ", ".join(mail_to)
    msg.set_content(text)
    if dry_run:
        print("[dry-run] Email ->", mail_to, "\n", text)
        return True
    with smtplib.SMTP(host, port, timeout=30) as s:
        s.starttls()
        if user:
            s.login(user, passwd)
        s.send_message(msg)
    return True


def _send_resend(text: str, subject: str, key: str, *, dry_run: bool = False) -> bool:
    mail_to = [x.strip() for x in _env("MAIL_TO").split(",") if x.strip()]
    mail_from = _env("MAIL_FROM") or "onboarding@resend.dev"
    if not mail_to:
        return False
    if dry_run:
        print("[dry-run] Resend ->", mail_to, "\n", text)
        return True
    import urllib.request as _u

    payload = json.dumps({"from": mail_from, "to": mail_to, "subject": subject, "text": text}).encode()
    req = _u.Request("https://api.resend.com/emails", data=payload, method="POST")
    req.add_header("Authorization", f"Bearer {key}")
    req.add_header("Content-Type", "application/json")
    with _u.urlopen(req, timeout=30) as resp:
        return resp.status in (200, 201)


def run_digest(
    circulars: list[Circular],
    topics: list[str] | None = None,
    *,
    dry_run: bool = False,
    send: bool = False,
) -> dict:
    filtered = filter_by_topic(circulars, topics)
    text = build_digest_text(filtered)
    delivered = {"telegram": False, "email": False}
    if send:
        delivered["telegram"] = send_telegram(text, dry_run=dry_run)
        delivered["email"] = send_email(text, dry_run=dry_run)
    else:
        # default: dry-run print
        print(text)
    return {"count": len(filtered), "delivered": delivered, "dry_run": dry_run or not send}
