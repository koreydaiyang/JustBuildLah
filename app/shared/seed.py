"""Seed the canonical synthetic fixture (contract section 5) in sample mode only.

Reads A's `static/fixtures/sample.json` without modifying it, validates it against the
canonical models, and creates each record only if it is absent. It never overwrites a
record that already exists.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from app.config import get_settings
from app.shared import store
from app.shared.models import Character, Lesson, Scan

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
