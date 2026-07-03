"""SMTPDispatcher -- OPTIONAL single test-send to your own address.

Sends one draft to config.SELF_EMAIL using SMTP credentials from the environment.
It exists to prove the send path works end-to-end for a single self-addressed
email -- it is NOT a cold-email sender and has no rate limiting, warmup, or
rotation.

# PRODUCTION: swap in a warmed-inbox sender (Smartlead / HeyReach) with inbox
# rotation, per-seat rate limits and deliverability monitoring. Never send cold
# email at scale from a bare SMTP account.
"""

from __future__ import annotations

import smtplib
from email.mime.text import MIMEText

import config
from dispatch.base import Dispatcher
from models import Draft, GateResult


class SMTPDispatcher(Dispatcher):
    def __init__(self) -> None:
        missing = [
            name
            for name, val in (
                ("SELF_EMAIL", config.SELF_EMAIL),
                ("SMTP_USER", config.SMTP_USER),
                ("SMTP_PASSWORD", config.SMTP_PASSWORD),
            )
            if not val
        ]
        if missing:
            raise RuntimeError(f"SMTPDispatcher requires env vars: {missing}")

    def dispatch(self, draft: Draft, gate_result: GateResult, ts: str) -> str:
        body = f"{draft.opener}\n\n{draft.landscape_report}\n"
        msg = MIMEText(body)
        msg["Subject"] = f"[hunting-loop test] {draft.account_id}"
        msg["From"] = config.SMTP_USER
        msg["To"] = config.SELF_EMAIL

        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT) as server:
            server.starttls()
            server.login(config.SMTP_USER, config.SMTP_PASSWORD)
            server.sendmail(config.SMTP_USER, [config.SELF_EMAIL], msg.as_string())
        return "sent"
