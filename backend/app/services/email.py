"""Backend email delivery behind one interface.

Providers: brevo (HTTP API), resend (HTTP API), smtp (any SMTP server, e.g. Gmail with an App
Password), console (development: prints the email, sends nothing), none.

Status meanings (never inflated):
- provider_accepted: the provider took the message. Delivery is NOT confirmed.
- failed: the provider rejected it or could not be reached.
- not_sent: nothing was sent (no provider / console mode)."""

import logging
import smtplib
import socket
import uuid
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import make_msgid

import httpx

from app.core.config import get_settings

log = logging.getLogger("emora.email")


@dataclass
class SendResult:
    status: str  # provider_accepted | failed | not_sent
    provider: str
    message_id: str | None = None
    error: str | None = None
    transient: bool = False


class EmailProvider:
    name = "base"

    @property
    def configured(self) -> bool:
        return False

    def send(self, to: str, subject: str, text: str, reply_to: str | None = None) -> SendResult:  # pragma: no cover
        raise NotImplementedError


class NoProvider(EmailProvider):
    name = "none"

    def send(self, to, subject, text, reply_to=None):
        return SendResult("not_sent", self.name, error="No email provider is configured on the server.")


class ConsoleProvider(EmailProvider):
    """Development only. Prints the email to the server log; nothing is delivered."""

    name = "console"

    def send(self, to, subject, text, reply_to=None):
        if not get_settings().is_production:
            log.warning("[console email - NOT SENT] to=%s subject=%s\n%s", to, subject, text)
        return SendResult("not_sent", self.name, error="Console mode: the email was printed in the server log, not sent.")


class ResendProvider(EmailProvider):
    name = "resend"
    URL = "https://api.resend.com/emails"

    def __init__(self, api_key: str, sender: str, timeout: float):
        self._key, self._from, self._timeout = api_key, sender, timeout

    @property
    def configured(self) -> bool:
        return bool(self._key and self._from)

    def send(self, to, subject, text, reply_to=None):
        payload: dict = {"from": self._from, "to": [to], "subject": subject, "text": text}
        if reply_to:
            payload["reply_to"] = reply_to
        try:
            r = httpx.post(self.URL, json=payload, timeout=self._timeout,
                           headers={"Authorization": f"Bearer {self._key}",
                                    "Idempotency-Key": str(uuid.uuid4())})
        except httpx.TimeoutException:
            return SendResult("failed", self.name, error="Email provider timed out.", transient=True)
        except httpx.HTTPError as exc:
            return SendResult("failed", self.name, error=f"Could not reach email provider ({type(exc).__name__}).",
                              transient=True)
        if r.status_code in (200, 201, 202):
            mid = None
            try:
                mid = r.json().get("id")
            except ValueError:
                pass
            return SendResult("provider_accepted", self.name, message_id=mid)
        transient = r.status_code == 429 or r.status_code >= 500
        detail = ""
        try:
            detail = str(r.json().get("message", ""))[:200]
        except ValueError:
            pass
        return SendResult("failed", self.name, error=f"Provider rejected the email (HTTP {r.status_code}) {detail}".strip(),
                          transient=transient)


def _split_sender(sender: str) -> dict:
    """'EMORA <a@b.com>' -> {'name': 'EMORA', 'email': 'a@b.com'}"""
    from email.utils import parseaddr

    name, addr = parseaddr(sender)
    out = {"email": addr or sender.strip()}
    if name:
        out["name"] = name
    return out


class BrevoProvider(EmailProvider):
    """Brevo transactional email over HTTPS (works where SMTP ports are blocked, e.g. Render's free plan).
    The sender address must be verified in Brevo (Senders & IPs); no own domain is required."""

    name = "brevo"
    URL = "https://api.brevo.com/v3/smtp/email"

    def __init__(self, api_key: str, sender: str, timeout: float):
        self._key, self._from, self._timeout = api_key, sender, timeout

    @property
    def configured(self) -> bool:
        return bool(self._key and self._from)

    def send(self, to, subject, text, reply_to=None):
        payload: dict = {"sender": _split_sender(self._from), "to": [{"email": to}], "subject": subject,
                         "textContent": text}
        if reply_to:
            payload["replyTo"] = {"email": reply_to}
        try:
            r = httpx.post(self.URL, json=payload, timeout=self._timeout,
                           headers={"api-key": self._key, "accept": "application/json"})
        except httpx.TimeoutException:
            return SendResult("failed", self.name, error="Email provider timed out.", transient=True)
        except httpx.HTTPError as exc:
            return SendResult("failed", self.name, error=f"Could not reach email provider ({type(exc).__name__}).",
                              transient=True)
        if r.status_code in (200, 201, 202):
            mid = None
            try:
                mid = r.json().get("messageId")
            except ValueError:
                pass
            return SendResult("provider_accepted", self.name, message_id=mid)
        detail = ""
        try:
            detail = str(r.json().get("message", ""))[:200]
        except ValueError:
            pass
        transient = r.status_code == 429 or r.status_code >= 500
        return SendResult("failed", self.name, error=f"Provider rejected the email (HTTP {r.status_code}) {detail}".strip(),
                          transient=transient)


class SmtpProvider(EmailProvider):
    name = "smtp"

    def __init__(self, host: str, port: int, username: str | None, password: str | None, sender: str,
                 use_tls: bool, timeout: float):
        self._host, self._port, self._user, self._pw = host, port, username, password
        self._from, self._tls, self._timeout = sender, use_tls, timeout

    @property
    def configured(self) -> bool:
        return bool(self._host and self._from)

    def send(self, to, subject, text, reply_to=None):
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self._from, to, subject
        if reply_to:
            msg["Reply-To"] = reply_to
        mid = make_msgid(domain="emora.app")
        msg["Message-ID"] = mid
        msg.set_content(text)
        try:
            if self._port == 465:
                server: smtplib.SMTP = smtplib.SMTP_SSL(self._host, self._port, timeout=self._timeout)
            else:
                server = smtplib.SMTP(self._host, self._port, timeout=self._timeout)
            with server:
                if self._tls and self._port != 465:
                    server.starttls()
                if self._user:
                    server.login(self._user, self._pw or "")
                refused = server.send_message(msg)
            if refused:
                return SendResult("failed", self.name, error="Recipient refused by SMTP server.")
            return SendResult("provider_accepted", self.name, message_id=mid)
        except smtplib.SMTPAuthenticationError:
            return SendResult("failed", self.name, error="SMTP login failed. Check SMTP_USERNAME / SMTP_PASSWORD.")
        except smtplib.SMTPRecipientsRefused:
            return SendResult("failed", self.name, error="Recipient address refused.")
        except (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError, socket.timeout, TimeoutError, OSError) as exc:
            return SendResult("failed", self.name, error=f"SMTP connection problem ({type(exc).__name__}).",
                              transient=True)
        except smtplib.SMTPException as exc:
            return SendResult("failed", self.name, error=f"SMTP error ({type(exc).__name__}).")


def build_provider() -> EmailProvider:
    s = get_settings()
    kind = (s.email_provider or "none").lower()
    if kind == "brevo" and s.brevo_api_key and s.email_from:
        return BrevoProvider(s.brevo_api_key, s.email_from, s.email_timeout_seconds)
    if kind == "resend" and s.resend_api_key and s.email_from:
        return ResendProvider(s.resend_api_key, s.email_from, s.email_timeout_seconds)
    if kind == "smtp" and s.smtp_host and s.email_from:
        return SmtpProvider(s.smtp_host, s.smtp_port, s.smtp_username, s.smtp_password, s.email_from,
                            s.smtp_use_tls, s.email_timeout_seconds)
    if kind == "console":
        return ConsoleProvider()
    if kind not in ("none", ""):
        log.error("EMAIL_PROVIDER=%s is missing required settings; email disabled", kind)
    return NoProvider()


_provider: EmailProvider | None = None


def get_email_provider() -> EmailProvider:
    global _provider
    if _provider is None:
        _provider = build_provider()
    return _provider


def set_email_provider(p: EmailProvider | None) -> None:
    global _provider
    _provider = p
