"""What the app holds before anyone has used it.

Two things are put in place at startup, and neither ever overwrites a record that exists:

- The canonical synthetic fixture (contract section 5), in sample mode only. It is read
  from A's `static/fixtures/sample.json` without modifying it.
- The bundled demo in `app/demo/`, in every mode: a guide made from a drawing, a kitchen
  photo with the things found in it, and the lessons made from that photo, with their
  pictures and audio. It is what a visitor sees on a freshly deployed service.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from app.config import get_settings
from app.shared import store
from app.shared.models import Character, Lesson, Scan

DEMO_DIR = Path(__file__).resolve().parent.parent / "demo"
# One record that says "the demo is in place". Raise the number after changing app/demo/
# so that services which already hold the old demo receive what is new.
DEMO_MARKER = "demo-seed-v1"

log = logging.getLogger("homesteps.seed")

_FIXTURE = (("scan", "scans", Scan), ("lesson", "lessons", Lesson), ("character", "characters", Character))


def seed_fixture(path: Path | None = None) -> list[str]:
    """Returns the IDs that were newly created. A no-op outside DEMO_MODE=1."""
    settings = get_settings()
    if not settings.demo_mode:
        return []
    path = path or settings.fixture_path
    if not path.is_file():
        log.warning("Sample fixture not found at %s; skipping seed.", path)
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    records = [(kind, model.model_validate(data[key]).model_dump()) for key, kind, model in _FIXTURE if key in data]

    def create(item: tuple[str, dict]) -> str | None:
        kind, record = item
        try:
            store.put_record(kind, record["id"], record)
            return record["id"]
        except store.Conflict:
            return None  # already seeded, or since edited: leave it alone

    # Side by side, so a cold start in sample mode waits for one round trip, not three.
    return [record_id for record_id in store.parallel(create, records) if record_id]


def seed_demo(folder: Path | None = None) -> list[str]:
    """Copy the bundled demo into storage, once. Returns the record ids newly created.

    A service that already has the marker pays one read and nothing else. Media goes
    first and the marker last, so a start that is cut short is simply repeated by the
    next one. Records that exist are left alone: an adult may have changed them."""
    folder = folder or DEMO_DIR
    if not (folder / "records").is_dir():
        return []
    try:
        store.get_record("admin", DEMO_MARKER)
        return []
    except store.NotFound:
        pass

    media = [path for path in sorted((folder / "media").glob("*/*/*")) if path.is_file()]

    def upload(path: Path) -> None:
        kind, record_id, filename = path.parts[-3:]
        if not store.media_exists(store.media_url(kind, record_id, filename)):
            store.save_media(kind, record_id, filename, path.read_bytes())

    store.parallel(upload, media)

    def create(path: Path) -> str | None:
        record = json.loads(path.read_text(encoding="utf-8"))
        try:
            store.put_record(path.parent.name, record["id"], record)
            return record["id"]
        except store.Conflict:
            return None

    records = [path for path in sorted((folder / "records").glob("*/*.json")) if path.parent.name != "admin"]
    created = [record_id for record_id in store.parallel(create, records) if record_id]
    try:
        store.put_record("admin", DEMO_MARKER, {"id": DEMO_MARKER, "records": len(records), "media": len(media)})
    except store.Conflict:
        pass  # another instance finished at the same moment
    return created
