"""The adults' side of the house: a 6-digit passcode, the choices only an adult makes,
and the reviews a child's guide or photo must pass before the child gets anything back.

The passcode is a child lock, not account security: it keeps a child from wandering into
the admin area on a shared tablet. It starts as 000000 and the admin area asks the adult
to change it. It is stored salted and hashed, never in the clear."""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import threading
import time
from collections import deque

from fastapi import HTTPException, Request

from app.shared import store
from app.shared.models import AppSettings, ChildAppSettings, now_iso

log = logging.getLogger("homesteps.admin")

COOKIE = "hs_admin"
DEFAULT_PASSCODE = "000000"
SESSION_SECONDS = 2 * 3600
ROUNDS = 120_000
WRONG_WINDOW_SECONDS = 60
WRONG_MAX = 6

_PASSCODE = re.compile(r"^\d{6}$")
_wrong: deque[float] = deque()
_wrong_lock = threading.Lock()


def _hash(passcode: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", passcode.encode(), bytes.fromhex(salt), ROUNDS).hex()


def _fresh(passcode: str = DEFAULT_PASSCODE) -> dict:
    salt = secrets.token_hex(16)
    return {
        "id": "settings",
        "salt": salt,
        "hash": _hash(passcode, salt),
        "secret": secrets.token_hex(32),  # signs admin cookies; never leaves the server
        "talk_enabled": True,
        "updated_at": now_iso(),
    }


def _record() -> dict:
    """The one admin record, created with the default passcode the first time."""
    try:
        return store.get_record("admin", "settings")
    except store.NotFound:
        record = _fresh()
        try:
            store.put_record("admin", "settings", record)
        except store.Conflict:  # another request created it a moment ago
            return store.get_record("admin", "settings")
        return record


def _matches(record: dict, passcode: str) -> bool:
    return hmac.compare_digest(_hash(passcode, record["salt"]), record["hash"])


def _is_default(record: dict) -> bool:
    return _matches(record, DEFAULT_PASSCODE)


def _too_many_wrong() -> bool:
    now = time.monotonic()
    with _wrong_lock:
        while _wrong and now - _wrong[0] > WRONG_WINDOW_SECONDS:
            _wrong.popleft()
        return len(_wrong) >= WRONG_MAX


def reset_attempts() -> None:
    with _wrong_lock:
        _wrong.clear()


def check_passcode(passcode: str) -> dict:
    """The admin record if the passcode is right; otherwise 401, or 429 after too many
    wrong tries in a minute (a million combinations is not many for a patient guesser)."""
    if _too_many_wrong():
        raise HTTPException(status_code=429, detail="Too many wrong tries. Wait a minute and try again.")
    record = _record()
    if not _PASSCODE.fullmatch(passcode or "") or not _matches(record, passcode):
        with _wrong_lock:
            _wrong.append(time.monotonic())
        raise HTTPException(status_code=401, detail="That passcode is not right.")
    return record


def issue_token(record: dict) -> str:
    payload = f"{int(time.time()) + SESSION_SECONDS}.{secrets.token_urlsafe(9)}"
    signature = hmac.new(bytes.fromhex(record["secret"]), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def is_unlocked(request: Request) -> bool:
    token = request.cookies.get(COOKIE)
    if not token or token.count(".") != 2:
        return False
    payload, _, signature = token.rpartition(".")
    expected = hmac.new(bytes.fromhex(_record()["secret"]), payload.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return False
    try:
        return int(payload.split(".", 1)[0]) > time.time()
    except ValueError:
        return False


def require_admin(request: Request) -> None:
    if not is_unlocked(request):
        raise HTTPException(status_code=403, detail="Enter the grown-up passcode first.")


def uses_default_passcode() -> bool:
    return _is_default(_record())


def change_passcode(current: str, new: str) -> None:
    check_passcode(current)
    if not _PASSCODE.fullmatch(new or ""):
        raise HTTPException(status_code=422, detail="The passcode must be exactly 6 digits.")

    def transform(record: dict) -> dict:
        salt = secrets.token_hex(16)
        # The cookie secret stays: the adult who just changed the passcode remains inside.
        return {**record, "salt": salt, "hash": _hash(new, salt), "updated_at": now_iso()}

    store.mutate_record("admin", "settings", transform)


def settings_record() -> dict:
    return _record()


def app_settings() -> AppSettings:
    return AppSettings(talk_enabled=bool(_record().get("talk_enabled", True)))


def child_settings() -> ChildAppSettings:
    """One read: whether talking is on, and whether anything is waiting for a grown-up."""
    record = _record()
    return ChildAppSettings(
        talk_enabled=bool(record.get("talk_enabled", True)), attention=int(record.get("alerts_unread", 0)) > 0
    )


def update_settings(settings: AppSettings) -> AppSettings:
    _record()
    store.mutate_record(
        "admin", "settings", lambda record: {**record, "talk_enabled": settings.talk_enabled, "updated_at": now_iso()}
    )
    return settings
