"""A child can send in a photo and ask what is in it.

The photo goes through the same pipeline as an adult's scan (Google AI lists and locates
what is visible), but the child gets nothing back from it yet. An adult sees the photo
with its highlights, confirms the objects, reviews the introduction that is drafted from
them and publishes it. Only then does it reach the child, as one of their lessons."""

from __future__ import annotations

import logging

from fastapi import HTTPException

from app.parent import service as parent
from app.shared import safety, store
from app.shared.models import AdminRequest, ChildRequest, Lesson, Scan, now_iso

log = logging.getLogger("homesteps.requests")

ZONE = "My photo"
MAX_OPEN = 12  # waiting photos; keeps a tapping child from queueing paid calls without end


def _note(text: str | None) -> str:
    note = " ".join(str(text or "").split())[:120]
    # A note is shown to the adult only; one that touches an excluded topic is dropped
    # rather than stored, since it may later seed a lesson goal.
    return "" if safety.unsafe_reason(note) else note


def _lessons_by_scan() -> dict[str, list[Lesson]]:
    grouped: dict[str, list[Lesson]] = {}
    for lesson in parent.list_lessons(None):
        grouped.setdefault(lesson.scan_id, []).append(lesson)
    return grouped


def _view(record: dict, scan: Scan | None, lessons: list[Lesson], *, admin: bool) -> ChildRequest | AdminRequest:
    live = [lesson for lesson in lessons if lesson.status == "published"]
    # The introduction is what the child asked for; any other lesson made from the same photo comes second.
    published = next((lesson for lesson in live if lesson.kind == "tour"), live[0] if live else None)
    draft = next((lesson for lesson in lessons if lesson.status == "draft"), None)
    status = "approved" if published else record.get("status", "pending")
    base = dict(
        id=record["id"],
        photo_url=record["photo_url"],
        note=record.get("note", ""),
        status=status,
        lesson_id=published.id if published else None,
        lesson_title=published.title if published else None,
        created_at=record["created_at"],
    )
    if not admin:
        return ChildRequest(**base)
    return AdminRequest(
        **base,
        scan_id=record["scan_id"],
        objects_found=len(scan.objects) if scan else 0,
        scan_status=scan.status if scan else "draft",
        draft_lesson_id=draft.id if draft else None,
    )


def create(photo: bytes, note: str | None) -> ChildRequest:
    waiting = [r for r in store.list_records("requests") if r.get("status") == "pending"]
    by_scan = _lessons_by_scan()
    if sum(1 for r in waiting if not any(l.status == "published" for l in by_scan.get(r["scan_id"], []))) >= MAX_OPEN:
        raise HTTPException(status_code=409, detail="A grown-up still has photos to look at. Try again after they have.")
    scan, _source = parent.create_scan(ZONE, [photo])
    record = {
        "id": store.new_id("req"),
        "scan_id": scan.id,
        "photo_url": scan.photos[0].url,
        "note": _note(note),
        "status": "pending",
        "created_at": now_iso(),
    }
    store.put_record("requests", record["id"], record)
    return _view(record, scan, [], admin=False)


def _all(*, admin: bool) -> list:
    by_scan = _lessons_by_scan()
    records = sorted(store.list_records("requests"), key=lambda r: (r["created_at"], r["id"]), reverse=True)
    out = []
    for record in records:
        scan = None
        if admin:
            try:
                scan = parent.load_scan(record["scan_id"])
            except store.NotFound:
                continue
        out.append(_view(record, scan, by_scan.get(record["scan_id"], []), admin=admin))
    return out


def list_for_child() -> list[ChildRequest]:
    return [request for request in _all(admin=False) if request.status != "declined"]


def list_for_admin() -> list[AdminRequest]:
    return _all(admin=True)


def decline(request_id: str) -> AdminRequest:
    record = store.mutate_record("requests", request_id, lambda current: {**current, "status": "declined"})
    scan = parent.load_scan(record["scan_id"])
    return _view(record, scan, _lessons_by_scan().get(record["scan_id"], []), admin=True)
