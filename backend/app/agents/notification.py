"""Notification Agent: applies preferences + safety rules, delivers (in-app / email) and logs (PRD §6)."""
from __future__ import annotations

import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Family, HealthNotification, NotificationPreference
from .base import RunTracker
from .preventive import PreventiveCareAgent

CATEGORIES = {
    "appointment": "Doctor appointment and follow-up reminders",
    "visit_brief": "Discussion points for doctor ready before a visit",
    "medication": "Medication reminders (your entered schedule)",
    "food_timing": "Food–medicine timing reminders",
    "nutrition": "Food suggestions",
    "weekly_menu": "Weekly family meal menu",
    "preventive": "General preventive-care information",
    "weather": "Weather-related general precautions",
    "wellness": "Your own wellness reminders",
}


def preferences(db: Session, family_id: int) -> dict[str, NotificationPreference]:
    prefs = {p.category: p for p in db.scalars(select(NotificationPreference).where(NotificationPreference.family_id == family_id))}
    for c in CATEGORIES:
        if c not in prefs:
            p = NotificationPreference(family_id=family_id, category=c, enabled=True, in_app=True, email=False)
            db.add(p)
            prefs[c] = p
    db.flush()
    return prefs


class NotificationAgent:
    name = "notification"

    def __init__(self, db: Session, t: RunTracker):
        self.db, self.t = db, t
        self.safety = PreventiveCareAgent(db, t)

    def notify(self, family: Family, category: str, title: str, body: str, member_id: int | None = None,
               link: str | None = None, dedupe_key: str | None = None, run_id: int | None = None) -> HealthNotification | None:
        s = get_settings()
        if not s.enable_proactive_notifications and category not in ("visit_brief", "weekly_menu"):
            self.t.tool("notify.skip", {"category": category}, "proactive notifications disabled")
            return None
        pref = preferences(self.db, family.id)[category]
        if not pref.enabled:
            self.t.tool("notify.skip", {"category": category}, "category turned off by user")
            return None
        if dedupe_key and self.db.scalar(select(HealthNotification.id).where(
                HealthNotification.family_id == family.id, HealthNotification.dedupe_key == dedupe_key)):
            self.t.tool("notify.skip", {"dedupe_key": dedupe_key}, "already sent")
            return None
        check = self.safety.validate([title, body], f"notification:{category}")
        n = HealthNotification(family_id=family.id, member_id=member_id, category=category, title=title, body=body,
                               link=link, dedupe_key=dedupe_key, agent_run_id=run_id, channels=[], delivery_log=[])
        self.db.add(n)
        if not check["passed"]:
            n.status = "blocked"
            n.delivery_log = [{"channel": "safety", "result": "blocked", "issues": check["issues"]}]
            self.db.flush()
            self.t.tool("notify.blocked", {"title": title}, check["issues"])
            return n
        log = []
        if pref.in_app:
            n.channels.append("in_app")
            log.append({"channel": "in_app", "result": "delivered"})
        if pref.email and family.notification_email:
            n.channels.append("email")
            log.append({"channel": "email", "result": self._email(family.notification_email, title, body, link)})
        n.delivery_log = log
        n.status = "sent" if any(l["result"] in ("delivered", "sent", "logged") for l in log) else "failed"
        n.sent_at = datetime.now(timezone.utc)
        self.db.flush()
        self.t.tool("notify.deliver", {"category": category, "channels": n.channels}, n.status)
        return n

    def _email(self, to: str, subject: str, body: str, link: str | None) -> str:
        s = get_settings()
        text = body + (f"\n\nOpen: {s.frontend_url}{link}" if link else "")
        if s.notification_provider != "smtp" or not s.smtp_host:
            print(f"[email:console] to={to} subject={subject}\n{text}\n")
            return "logged"
        try:
            msg = EmailMessage()
            msg["From"], msg["To"], msg["Subject"] = s.email_from, to, subject
            msg.set_content(text)
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
                smtp.starttls()
                if s.smtp_user:
                    smtp.login(s.smtp_user, s.smtp_password)
                smtp.send_message(msg)
            return "sent"
        except Exception as e:
            return f"failed: {type(e).__name__}"
