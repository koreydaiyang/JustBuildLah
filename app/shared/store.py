"""Durable records and media behind one interface.

Local development writes under DATA_DIR. Cloud Run uses a private Cloud Storage bucket
through the runtime service identity (ADC). Feature code must go through the functions
at the bottom of this file and never touch the filesystem or the bucket directly.

Layout (identical in both backends, under DATA_DIR or gs://BUCKET/PREFIX):
    records/<kind>/<id>.json
    media/<kind>/<id>/<filename>     served as /media/<kind>/<id>/<filename>
"""

from __future__ import annotations

import copy
import json
import os
import re
import tempfile
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Iterator

from app.config import get_settings

RECORD_KINDS = ("scans", "lessons", "characters", "sessions", "jobs")

CONTENT_TYPES = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
    "wav": "audio/wav",
    "mp4": "video/mp4",
}

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_FILE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}\.([a-z0-9]{2,4})$")

Transform = Callable[[dict], dict]


class StorageError(Exception):
    """Storage is misconfigured or unreachable (HTTP 503)."""


class NotFound(StorageError):
    """No such record or media file (HTTP 404)."""


class Conflict(StorageError):
    """The record already exists or changed underneath us (HTTP 409)."""


class InvalidPath(NotFound):
    """A kind, id or filename that could never name a stored object."""


def _check_kind(kind: str) -> str:
    if kind not in RECORD_KINDS:
        raise InvalidPath("Unknown record kind.")
    return kind


def _check_id(record_id: str) -> str:
    if not isinstance(record_id, str) or not _ID_RE.fullmatch(record_id):
        raise InvalidPath("Unknown ID.")
    return record_id


def _check_filename(filename: str) -> str:
    match = _FILE_RE.fullmatch(filename) if isinstance(filename, str) else None
    if not match or match.group(1) not in CONTENT_TYPES:
        raise InvalidPath("Unknown media file.")
    return filename


def _dumps(record: dict) -> bytes:
    return json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


# ---- local backend -----------------------------------------------------------------


class LocalBackend:
    def __init__(self, data_dir: Path):
        self.root = Path(data_dir).resolve()
        self._lock = threading.RLock()

    def _record(self, kind: str, record_id: str) -> Path:
        return self.root / "records" / kind / f"{record_id}.json"

    def _media(self, kind: str, record_id: str, filename: str) -> Path:
        return self.root / "media" / kind / record_id / filename

    @staticmethod
    def _write_atomic(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def get_record(self, kind: str, record_id: str) -> dict:
        try:
            return json.loads(self._record(kind, record_id).read_bytes())
        except FileNotFoundError:
            raise NotFound(f"{kind[:-1].capitalize()} not found.") from None

    def list_records(self, kind: str) -> list[dict]:
        folder = self.root / "records" / kind
        if not folder.is_dir():
            return []
        records = []
        for path in sorted(folder.glob("*.json")):
            try:
                records.append(json.loads(path.read_bytes()))
            except FileNotFoundError:
                continue
        return records

    def put_record(self, kind: str, record_id: str, record: dict, overwrite: bool) -> None:
        with self._lock:
            path = self._record(kind, record_id)
            if not overwrite and path.exists():
                raise Conflict("A record with this ID already exists.")
            self._write_atomic(path, _dumps(record))

    def mutate_record(self, kind: str, record_id: str, transform: Transform) -> dict:
        with self._lock:
            current = self.get_record(kind, record_id)
            updated = transform(copy.deepcopy(current))
            self._write_atomic(self._record(kind, record_id), _dumps(updated))
            return updated

    def save_media(self, kind: str, record_id: str, filename: str, data: bytes) -> None:
        self._write_atomic(self._media(kind, record_id, filename), data)

    def read_media(self, kind: str, record_id: str, filename: str) -> bytes:
        try:
            return self._media(kind, record_id, filename).read_bytes()
        except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
            raise NotFound("Media not found.") from None

    def media_exists(self, kind: str, record_id: str, filename: str) -> bool:
        return self._media(kind, record_id, filename).is_file()


# ---- Google Cloud Storage backend --------------------------------------------------


@contextmanager
def _gcs_errors() -> Iterator[None]:
    """Turn SDK failures into StorageError so they surface as a clear 503.
    There is deliberately no fallback to local disk."""
    try:
        yield
    except StorageError:
        raise
    except Exception as exc:  # google.api_core / google.auth errors
        name = type(exc).__name__
        if name == "NotFound":
            raise NotFound("Not found.") from None
        if name == "PreconditionFailed":
            raise Conflict("This record was changed by another request. Refresh and try again.") from None
        raise StorageError(f"Cloud storage is unavailable ({name}).") from exc


class GCSBackend:
    def __init__(self, bucket_name: str, prefix: str, client: object | None = None):
        self._bucket_name = bucket_name
        self._prefix = prefix.strip("/")
        self._client = client
        self._bucket = None
        self._lock = threading.Lock()

    def _bkt(self):
        if self._bucket is None:
            with self._lock:
                if self._bucket is None:
                    if not self._bucket_name:
                        raise StorageError("GCS_BUCKET is not configured.")
                    with _gcs_errors():
                        if self._client is None:
                            from google.cloud import storage

                            self._client = storage.Client()
                        self._bucket = self._client.bucket(self._bucket_name)
        return self._bucket

    def _name(self, *parts: str) -> str:
        return "/".join(p for p in (self._prefix, *parts) if p)

    def get_record(self, kind: str, record_id: str) -> dict:
        try:
            with _gcs_errors():
                data = self._bkt().blob(self._name("records", kind, f"{record_id}.json")).download_as_bytes()
        except NotFound:
            raise NotFound(f"{kind[:-1].capitalize()} not found.") from None
        return json.loads(data)

    def list_records(self, kind: str) -> list[dict]:
        records = []
        with _gcs_errors():
            blobs = list(self._bkt().list_blobs(prefix=self._name("records", kind) + "/"))
        for blob in blobs:
            if not blob.name.endswith(".json"):
                continue
            try:
                with _gcs_errors():
                    records.append(json.loads(blob.download_as_bytes()))
            except NotFound:
                continue
        return records

    def put_record(self, kind: str, record_id: str, record: dict, overwrite: bool) -> None:
        blob = self._bkt().blob(self._name("records", kind, f"{record_id}.json"))
        try:
            with _gcs_errors():
                blob.upload_from_string(
                    _dumps(record),
                    content_type="application/json",
                    if_generation_match=None if overwrite else 0,
                )
        except Conflict:
            raise Conflict("A record with this ID already exists.") from None

    def mutate_record(self, kind: str, record_id: str, transform: Transform) -> dict:
        name = self._name("records", kind, f"{record_id}.json")
        with _gcs_errors():
            blob = self._bkt().get_blob(name)
        if blob is None:
            raise NotFound(f"{kind[:-1].capitalize()} not found.")
        generation = blob.generation
        with _gcs_errors():
            current = json.loads(blob.download_as_bytes(if_generation_match=generation))
        updated = transform(current)
        with _gcs_errors():
            self._bkt().blob(name).upload_from_string(
                _dumps(updated), content_type="application/json", if_generation_match=generation
            )
        return updated

    def save_media(self, kind: str, record_id: str, filename: str, data: bytes) -> None:
        content_type = CONTENT_TYPES[filename.rsplit(".", 1)[1]]
        with _gcs_errors():
            self._bkt().blob(self._name("media", kind, record_id, filename)).upload_from_string(
                data, content_type=content_type
            )

    def read_media(self, kind: str, record_id: str, filename: str) -> bytes:
        try:
            with _gcs_errors():
                return self._bkt().blob(self._name("media", kind, record_id, filename)).download_as_bytes()
        except NotFound:
            raise NotFound("Media not found.") from None

    def media_exists(self, kind: str, record_id: str, filename: str) -> bool:
        with _gcs_errors():
            return bool(self._bkt().blob(self._name("media", kind, record_id, filename)).exists())


# ---- facade used by feature code ---------------------------------------------------

_backend: LocalBackend | GCSBackend | None = None
_backend_lock = threading.Lock()


def get_backend() -> LocalBackend | GCSBackend:
    global _backend
    if _backend is None:
        with _backend_lock:
            if _backend is None:
                settings = get_settings()
                if settings.storage_backend == "local":
                    _backend = LocalBackend(settings.data_dir)
                elif settings.storage_backend == "gcs":
                    _backend = GCSBackend(settings.gcs_bucket, settings.gcs_prefix)
                else:
                    raise StorageError("STORAGE_BACKEND must be 'local' or 'gcs'.")
    return _backend


def reset_backend(backend: LocalBackend | GCSBackend | None = None) -> None:
    global _backend
    with _backend_lock:
        _backend = backend


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def get_record(kind: str, record_id: str) -> dict:
    return get_backend().get_record(_check_kind(kind), _check_id(record_id))


def list_records(kind: str) -> list[dict]:
    return get_backend().list_records(_check_kind(kind))


def put_record(kind: str, record_id: str, record: dict, *, overwrite: bool = False) -> dict:
    """Create a record. Refuses to replace an existing ID unless overwrite=True."""
    get_backend().put_record(_check_kind(kind), _check_id(record_id), record, overwrite)
    return record


def mutate_record(kind: str, record_id: str, transform: Transform) -> dict:
    """Read, transform and write one record as a guarded update.

    `transform` gets the current record and returns its replacement; raise from it to
    abort. Local: one process-wide lock plus temp-file replace. GCS: generation
    precondition, so a concurrent writer causes Conflict (409). Never call a paid model
    from inside `transform`."""
    return get_backend().mutate_record(_check_kind(kind), _check_id(record_id), transform)


def media_url(kind: str, record_id: str, filename: str) -> str:
    return f"/media/{_check_kind(kind)}/{_check_id(record_id)}/{_check_filename(filename)}"


def save_media(kind: str, record_id: str, filename: str, data: bytes) -> str:
    url = media_url(kind, record_id, filename)
    get_backend().save_media(kind, record_id, filename, data)
    return url


def parse_media_url(relative_url: str) -> tuple[str, str, str]:
    parts = relative_url.split("/") if isinstance(relative_url, str) else []
    if len(parts) != 5 or parts[0] != "" or parts[1] != "media":
        raise InvalidPath("Unknown media file.")
    return _check_kind(parts[2]), _check_id(parts[3]), _check_filename(parts[4])


def read_media(relative_url: str) -> tuple[bytes, str]:
    kind, record_id, filename = parse_media_url(relative_url)
    data = get_backend().read_media(kind, record_id, filename)
    return data, CONTENT_TYPES[filename.rsplit(".", 1)[1]]


def media_exists(relative_url: str) -> bool:
    try:
        kind, record_id, filename = parse_media_url(relative_url)
    except InvalidPath:
        return False
    return get_backend().media_exists(kind, record_id, filename)
