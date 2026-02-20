"""
notifications/notifier.py

Sends notifications via:
  1. SMTP email
  2. MS Teams incoming webhook

Usage:
    from notifications.notifier import notify
    notify("Outline Ready", "The outline for 'My Book' is ready for review.")
"""
from __future__ import annotations

import json
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import requests

from config.settings import (
    NOTIFY_EMAIL,
    SMTP_HOST,
    SMTP_PASSWORD,
    SMTP_PORT,
    SMTP_USER,
    TEAMS_WEBHOOK_URL,
)

logger = logging.getLogger(__name__)


# ─── Public API ──────────────────────────────────────────────────────────────

def notify(subject: str, body: str) -> None:
    """
    Send a notification via email and/or MS Teams.
    Errors in either channel are logged but do not raise exceptions so the
    pipeline keeps running.
    """
    _send_email(subject, body)
    _send_teams(subject, body)


# ─── Email ───────────────────────────────────────────────────────────────────

def _send_email(subject: str, body: str) -> None:
    if not all([SMTP_USER, SMTP_PASSWORD, NOTIFY_EMAIL]):
        logger.debug("Email not configured — skipping notification.")
        return
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"[BookGen] {subject}"
        msg["From"] = SMTP_USER
        msg["To"] = NOTIFY_EMAIL
        msg.attach(MIMEText(body, "plain"))

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
            server.ehlo()
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(SMTP_USER, [NOTIFY_EMAIL], msg.as_string())

        logger.info("Email sent to %s: %s", NOTIFY_EMAIL, subject)
    except Exception as exc:
        logger.error("Failed to send email: %s", exc)


# ─── MS Teams ────────────────────────────────────────────────────────────────

def _send_teams(subject: str, body: str) -> None:
    if not TEAMS_WEBHOOK_URL:
        logger.debug("Teams webhook not configured — skipping notification.")
        return
    try:
        payload = {
            "@type": "MessageCard",
            "@context": "http://schema.org/extensions",
            "themeColor": "0076D7",
            "summary": subject,
            "sections": [
                {
                    "activityTitle": f"📚 BookGen — {subject}",
                    "activityText": body,
                }
            ],
        }
        resp = requests.post(
            TEAMS_WEBHOOK_URL,
            headers={"Content-Type": "application/json"},
            data=json.dumps(payload),
            timeout=15,
        )
        resp.raise_for_status()
        logger.info("Teams notification sent: %s", subject)
    except Exception as exc:
        logger.error("Failed to send Teams notification: %s", exc)
