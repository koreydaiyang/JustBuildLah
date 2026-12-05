"""Things a child said to their guide that a grown-up should hear about.

When the child's words suggest they may be hurt or in danger, the guide answers with one
fixed, calm sentence and a note is left here. Only an adult who has entered the passcode
can read it. This is the one place where something a child said is stored, and the words
are erased as soon as an adult marks the note as read.

It is a prompt for a grown-up to talk with their child. It is not an assessment of the
child, and the app has no way to reach anyone outside itself: there is no message to a
phone and no emergency service behind it."""

from __future__ import annotations

import logging

from app.admin import service
from app.shared import store
from app.shared.models import Alert, now_iso

log = logging.getLogger("homesteps.alerts")

MAX_UNREAD = 30  # beyond this a new note is not stored; the adult is already being told to look
MAX_WORDS = 200


def _bump(by: int) -> None:
    service.settings_record()
    store.mutate_record(
        "admin",
        "settings",
        lambda record: {**record, "alerts_unread": max(0, int(record.get("alerts_unread", 0)) + by)},
    )


def unread() -> int:
    return max(0, int(service.settings_record().get("alerts_unread", 0)))


def raise_alert(concern: str, words: str, guide_name: str, lesson_title: str | None) -> None:
    """Leave a note for the adults. Never raises: the child still gets their answer."""
    try:
        if unread() >= MAX_UNREAD:
            log.warning("Alert not stored: %d are already waiting to be read", MAX_UNREAD)
            return
        alert = Alert(
            id=store.new_id("alert"),
            created_at=now_iso(),
            concern=concern,
            words=" ".join(words.split())[:MAX_WORDS],
            guide_name=guide_name,
            lesson_title=lesson_title,
        )
        store.put_record("alerts", alert.id, alert.model_dump())
        _bump(+1)
        log.warning("A child said something a grown-up should hear about (%s)", concern)  # never the words
    except Exception:
        log.exception("Could not store an alert for the adults")


def list_alerts() -> list[Alert]:
    alerts = [Alert.model_validate(record) for record in store.list_records("alerts")]
    # Unread first, and the newest first within each group.
    return sorted(alerts, key=lambda alert: (not alert.seen, alert.created_at), reverse=True)


def mark_seen(alert_id: str) -> Alert:
    """Read once: the note stays as a dated line, the child's words are erased."""
    was_unread = False

    def transform(current: dict) -> dict:
        nonlocal was_unread
        was_unread = not current.get("seen", False)
        return {**current, "seen": True, "words": ""}

    record = store.mutate_record("alerts", alert_id, transform)
    if was_unread:
        _bump(-1)
    return Alert.model_validate(record)
