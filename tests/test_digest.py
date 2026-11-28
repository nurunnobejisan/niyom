"""Tests for effective-date extraction and digest."""

from __future__ import annotations

from contextlib import contextmanager

from niyom import digest
from niyom.digest import build_digest_text, filter_by_topic
from niyom.metadata.dates import extract_effective_date
from niyom.models import Circular


def test_extract_effective_date_english():
    text = "This circular is effective from 15 June 2025. Banks shall comply."
    assert extract_effective_date(text) == "2025-06-15"


def test_extract_effective_date_bangla():
    text = "এই সার্কুলার কার্যকর তারিখ ১৫ জুন ২০২৫ হতে প্রযোজ্য।"
    assert extract_effective_date(text) == "2025-06-15"


def test_extract_effective_date_none():
    assert extract_effective_date("no date here") == ""


def test_filter_by_topic():
    c1 = Circular(id="a", title="t", topics=["loan"])
    c2 = Circular(id="b", title="t", topics=["fx"])
    assert [c.id for c in filter_by_topic([c1, c2], ["loan"])] == ["a"]
    assert [c.id for c in filter_by_topic([c1, c2], None)] == ["a", "b"]


def test_build_digest_text():
    c = Circular(id="a", title="Loan rule", date="2025-06-15", department="BRPD",
                 pdf_url="http://x.pdf", topics=["loan"])
    text = build_digest_text([c])
    assert "Loan rule" in text
    assert "http://x.pdf" in text


def test_build_digest_text_without_circulars():
    assert "No new circulars." in build_digest_text([])
    assert "not legal/compliance advice" in build_digest_text(
        [Circular(id="x", title="No url")]
    )


class _Response:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


@contextmanager
def _env(monkeypatch, **values):
    for key in (
        "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "SMTP_HOST", "SMTP_PORT",
        "SMTP_USER", "SMTP_PASS", "MAIL_FROM", "MAIL_TO", "RESEND_API_KEY",
    ):
        monkeypatch.delenv(key, raising=False)
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    yield


def test_send_telegram_requires_credentials(monkeypatch):
    with _env(monkeypatch):
        assert digest.send_telegram("hello") is False


def test_send_telegram_dry_run_uses_env_only(monkeypatch, capsys):
    with _env(monkeypatch, TELEGRAM_BOT_TOKEN="token", TELEGRAM_CHAT_ID="chat"):
        assert digest.send_telegram("hello", dry_run=True) is True
    assert "[dry-run] Telegram" in capsys.readouterr().out


def test_send_telegram_real_call_is_labeled(monkeypatch):
    seen = {}
    with _env(monkeypatch, TELEGRAM_BOT_TOKEN="token", TELEGRAM_CHAT_ID="chat"):
        def fake_urlopen(req, timeout):
            seen["url"] = req.full_url
            seen["timeout"] = timeout
            return _Response()

        monkeypatch.setattr(digest.urllib.request, "urlopen", fake_urlopen)
        assert digest.send_telegram("hello") is True
    assert "api.telegram.org" in seen["url"]
    assert seen["timeout"] == 30


def test_send_email_requires_configuration(monkeypatch):
    with _env(monkeypatch):
        assert digest.send_email("hello") is False


def test_send_email_resend_dry_run(monkeypatch, capsys):
    with _env(monkeypatch, RESEND_API_KEY="key", MAIL_TO="a@example.com,b@example.com"):
        assert digest.send_email("hello", dry_run=True) is True
    assert "[dry-run] Resend" in capsys.readouterr().out


def test_send_email_resend_real_call_sends_env_recipients(monkeypatch):
    seen = {}
    with _env(monkeypatch, RESEND_API_KEY="key", MAIL_TO="a@example.com"):
        def fake_urlopen(req, timeout):
            seen["url"] = req.full_url
            seen["auth"] = req.get_header("Authorization")
            return _Response()

        monkeypatch.setattr(digest.urllib.request, "urlopen", fake_urlopen)
        assert digest.send_email("hello") is True
    assert seen["url"] == "https://api.resend.com/emails"
    assert seen["auth"] == "Bearer key"


def test_send_email_smtp_dry_run_without_login(monkeypatch, capsys):
    with _env(monkeypatch, SMTP_HOST="smtp.example.com", MAIL_TO="a@example.com"):
        assert digest.send_email("hello", dry_run=True) is True
    assert "[dry-run] Email" in capsys.readouterr().out


def test_send_email_smtp_real_call_with_login(monkeypatch):
    calls = []

    class _SMTP:
        def __init__(self, host, port, timeout):
            calls.append(("init", host, port, timeout))

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def starttls(self):
            calls.append(("tls",))

        def login(self, user, password):
            calls.append(("login", user, password))

        def send_message(self, message):
            calls.append(("send", message["To"]))

    with _env(
        monkeypatch, SMTP_HOST="smtp.example.com", SMTP_PORT="2525",
        SMTP_USER="user", SMTP_PASS="pass", MAIL_TO="a@example.com",
    ):
        monkeypatch.setattr(digest.smtplib, "SMTP", _SMTP)
        assert digest.send_email("hello", subject="Digest") is True
    assert ("init", "smtp.example.com", 2525, 30) in calls
    assert ("login", "user", "pass") in calls
    assert ("send", "a@example.com") in calls


def test_run_digest_defaults_to_print_without_sending(monkeypatch, capsys):
    circular = Circular(id="a", title="Loan rule", date="2025-06-15", topics=["loan"])
    with _env(monkeypatch):
        result = digest.run_digest([circular], ["loan"])
    assert result == {"count": 1, "delivered": {"telegram": False, "email": False}, "dry_run": True}
    assert "Loan rule" in capsys.readouterr().out


def test_run_digest_send_uses_configured_channels(monkeypatch):
    circular = Circular(id="a", title="Loan rule", topics=["loan"])
    monkeypatch.setattr(digest, "send_telegram", lambda _text, **_kw: True)
    monkeypatch.setattr(digest, "send_email", lambda _text, **_kw: False)
    result = digest.run_digest([circular], dry_run=True, send=True)
    assert result["delivered"] == {"telegram": True, "email": False}
    assert result["dry_run"] is True
