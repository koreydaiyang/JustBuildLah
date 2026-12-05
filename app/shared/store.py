"""Durable records and media behind one interface.

Local development writes under DATA_DIR. Cloud Run uses a private Cloud Storage bucket
through the runtime service identity (ADC). Feature code must go through the functions
at the bottom of this file and never touch the filesystem or the bucket directly.

Layout (identical in both backends, under DATA_DIR or gs://BUCKET/PREFIX):
    records/<kind>/<id>.json
    media/<kind>/<id>/<filename>     served as /media/<kind>/<id>/<filename>

Round trips to Cloud Storage dominate request time, so this module avoids them where
that is provably safe:
  * media files are write-once (unique id or content hash in the name), so their bytes
    and their existence are cached in memory;
  * records that can never change again (a published lesson, a guide) are cached briefly;
  * listings reuse any record whose object generation is unchanged and download the
    rest in parallel;
  * an update is one conditional read plus one conditional write.
None of this weakens durability: every write still goes to storage before returning.
"""

from __future__ import annotations

import copy
import json
import os
import re
import tempfile
import threading
import time
import uuid
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Iterable, Iterator, TypeVar

from app.config import get_settings

RECORD_KINDS = ("scans", "lessons", "characters", "sessions", "jobs", "requests", "admin", "alerts")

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
T = TypeVar("T")
R = TypeVar("R")

FINAL_TTL_SECONDS = 300
FINAL_MAX_ENTRIES = 512
MEDIA_ITEM_MAX_BYTES = 6 * 1024 * 1024

# Shared pool for independent blocking I/O (storage transfers, model calls).
# Rule: a task running in this pool must never submit to it, or it could wait on itself.
_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="hs-io")


def parallel(fn: Callable[[T], R], items: Iterable[T]) -> list[R]:
    """Run `fn` over `items` concurrently, keeping order. The first failure is raised."""
    items = list(items)
    if len(items) <= 1:
        return [fn(item) for item in items]
    return list(_pool.map(fn, items))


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
        # object name -> (generation, record). Only ever used together with a fresh
        # listing, which proves the generation is still current.
        self._listed: dict[str, tuple[int, dict]] = {}
        self._listed_lock = threading.Lock()

    def _remember(self, name: str, blob: object, record: dict) -> None:
        generation = getattr(blob, "generation", None)
        with self._listed_lock:
            if generation is None:
                self._listed.pop(name, None)
            else:
                self._listed[name] = (int(generation), copy.deepcopy(record))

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

    def warm_up(self) -> None:
        """Load the SDK, fetch credentials and open the connection with one tiny listing."""
        with _gcs_errors():
            list(self._bkt().list_blobs(prefix=self._name("records", "lessons") + "/", max_results=1))

    def get_record(self, kind: str, record_id: str) -> dict:
        try:
            with _gcs_errors():
                data = self._bkt().blob(self._name("records", kind, f"{record_id}.json")).download_as_bytes()
        except NotFound:
            raise NotFound(f"{kind[:-1].capitalize()} not found.") from None
        return json.loads(data)

    def list_records(self, kind: str) -> list[dict]:
        """One listing call, then downloads only for objects whose generation changed
        since they were last seen, run in parallel."""
        prefix = self._name("records", kind) + "/"
        with _gcs_errors():
            blobs = [blob for blob in self._bkt().list_blobs(prefix=prefix) if blob.name.endswith(".json")]
        with self._listed_lock:
            known = {blob.name: self._listed.get(blob.name) for blob in blobs}

        def load(blob) -> dict | None:
            hit = known[blob.name]
            if hit is not None and blob.generation is not None and hit[0] == int(blob.generation):
                return copy.deepcopy(hit[1])
            try:
                with _gcs_errors():
                    record = json.loads(blob.download_as_bytes())
            except NotFound:
                return None  # deleted between the listing and the read
            self._remember(blob.name, blob, record)  # generation now comes from the download itself
            return record

        records = parallel(load, blobs)
        names = {blob.name for blob in blobs}
        with self._listed_lock:
            for name in [n for n in self._listed if n.startswith(prefix) and n not in names]:
                del self._listed[name]
        return [record for record in records if record is not None]

    def put_record(self, kind: str, record_id: str, record: dict, overwrite: bool) -> None:
        name = self._name("records", kind, f"{record_id}.json")
        blob = self._bkt().blob(name)
        try:
            with _gcs_errors():
                blob.upload_from_string(
                    _dumps(record),
                    content_type="application/json",
                    if_generation_match=None if overwrite else 0,
                )
        except Conflict:
            raise Conflict("A record with this ID already exists.") from None
        self._remember(name, blob, record)

    def mutate_record(self, kind: str, record_id: str, transform: Transform) -> dict:
        """Two round trips: a read that also reports the object's generation, then a
        write that only succeeds if that generation is still current."""
        name = self._name("records", kind, f"{record_id}.json")
        missing = NotFound(f"{kind[:-1].capitalize()} not found.")
        blob = self._bkt().blob(name)
        try:
            with _gcs_errors():
                data = blob.download_as_bytes()
        except NotFound:
            raise missing from None
        generation = blob.generation  # taken from the download's own response headers
        if generation is None:
            # The library did not report it: read the metadata first, then the exact generation.
            with _gcs_errors():
                blob = self._bkt().get_blob(name)
            if blob is None:
                raise missing
            generation = blob.generation
            with _gcs_errors():
                data = blob.download_as_bytes(if_generation_match=generation)
        updated = transform(json.loads(data))
        target = self._bkt().blob(name)
        with _gcs_errors():
            target.upload_from_string(_dumps(updated), content_type="application/json", if_generation_match=generation)
        self._remember(name, target, updated)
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


class _Caches:
    """In-memory caches for things that cannot change once written. Cleared whenever
    the backend is replaced. A new revision or instance simply starts empty."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.final: OrderedDict[tuple[str, str], tuple[float, dict]] = OrderedDict()
        self.media: OrderedDict[str, bytes] = OrderedDict()
        self.media_bytes = 0
        self.known_media: set[str] = set()

    def get_final(self, key: tuple[str, str]) -> dict | None:
        with self.lock:
            hit = self.final.get(key)
            if hit is None:
                return None
            if hit[0] < time.monotonic():
                del self.final[key]
                return None
            self.final.move_to_end(key)
            return copy.deepcopy(hit[1])

    def put_final(self, key: tuple[str, str], record: dict) -> None:
        with self.lock:
            self.final[key] = (time.monotonic() + FINAL_TTL_SECONDS, copy.deepcopy(record))
            self.final.move_to_end(key)
            while len(self.final) > FINAL_MAX_ENTRIES:
                self.final.popitem(last=False)

    def drop_final(self, key: tuple[str, str]) -> None:
        with self.lock:
            self.final.pop(key, None)

    def get_media(self, url: str) -> bytes | None:
        with self.lock:
            data = self.media.get(url)
            if data is not None:
                self.media.move_to_end(url)
            return data

    def put_media(self, url: str, data: bytes) -> None:
        budget = get_settings().media_cache_bytes
        with self.lock:
            self.known_media.add(url)
            if len(self.known_media) > 20_000:
                self.known_media = {url}
            if budget <= 0 or len(data) > min(budget, MEDIA_ITEM_MAX_BYTES):
                return
            old = self.media.pop(url, None)
            if old is not None:
                self.media_bytes -= len(old)
            self.media[url] = data
            self.media_bytes += len(data)
            while self.media_bytes > budget:
                _, evicted = self.media.popitem(last=False)
                self.media_bytes -= len(evicted)

    def forget_media(self, url: str) -> None:
        with self.lock:
            self.known_media.discard(url)
            old = self.media.pop(url, None)
            if old is not None:
                self.media_bytes -= len(old)


_caches = _Caches()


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


def warm_up() -> None:
    backend = get_backend()
    if isinstance(backend, GCSBackend):
        backend.warm_up()


def reset_backend(backend: LocalBackend | GCSBackend | None = None) -> None:
    global _backend, _caches
    with _backend_lock:
        _backend = backend
        _caches = _Caches()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def get_record(kind: str, record_id: str) -> dict:
    return get_backend().get_record(_check_kind(kind), _check_id(record_id))


def get_final_record(kind: str, record_id: str, is_final: Callable[[dict], bool]) -> dict:
    """Like get_record, but a record for which `is_final` is true is kept in memory for
    a few minutes. Use only for states the application never changes again (a published
    lesson, a guide). Anything else is read from storage every time."""
    key = (_check_kind(kind), _check_id(record_id))
    cached = _caches.get_final(key)
    if cached is not None:
        return cached
    record = get_backend().get_record(*key)
    if is_final(record):
        _caches.put_final(key, record)
    return record


def remember_final_record(kind: str, record_id: str, record: dict) -> None:
    """Call right after writing a record in its final state, so its first reader does
    not have to fetch what this instance has just stored."""
    _caches.put_final((_check_kind(kind), _check_id(record_id)), record)


def list_records(kind: str) -> list[dict]:
    return get_backend().list_records(_check_kind(kind))


def put_record(kind: str, record_id: str, record: dict, *, overwrite: bool = False) -> dict:
    """Create a record. Refuses to replace an existing ID unless overwrite=True."""
    key = (_check_kind(kind), _check_id(record_id))
    get_backend().put_record(*key, record, overwrite)
    _caches.drop_final(key)
    return record


def mutate_record(kind: str, record_id: str, transform: Transform) -> dict:
    """Read, transform and write one record as a guarded update.

    `transform` gets the current record and returns its replacement; raise from it to
    abort. Local: one process-wide lock plus temp-file replace. GCS: generation
    precondition, so a concurrent writer causes Conflict (409). Never call a paid model
    from inside `transform`."""
    key = (_check_kind(kind), _check_id(record_id))
    try:
        return get_backend().mutate_record(*key, transform)
    finally:
        _caches.drop_final(key)


def media_url(kind: str, record_id: str, filename: str) -> str:
    return f"/media/{_check_kind(kind)}/{_check_id(record_id)}/{_check_filename(filename)}"


def save_media(kind: str, record_id: str, filename: str, data: bytes) -> str:
    """Media is write-once: the name contains a unique id or a content hash."""
    url = media_url(kind, record_id, filename)
    get_backend().save_media(kind, record_id, filename, data)
    _caches.put_media(url, data)
    return url


def parse_media_url(relative_url: str) -> tuple[str, str, str]:
    parts = relative_url.split("/") if isinstance(relative_url, str) else []
    if len(parts) != 5 or parts[0] != "" or parts[1] != "media":
        raise InvalidPath("Unknown media file.")
    return _check_kind(parts[2]), _check_id(parts[3]), _check_filename(parts[4])


def read_media(relative_url: str) -> tuple[bytes, str]:
    kind, record_id, filename = parse_media_url(relative_url)
    content_type = CONTENT_TYPES[filename.rsplit(".", 1)[1]]
    data = _caches.get_media(relative_url)
    if data is None:
        try:
            data = get_backend().read_media(kind, record_id, filename)
        except NotFound:
            _caches.forget_media(relative_url)  # e.g. the bucket was reset underneath us
            raise
        _caches.put_media(relative_url, data)
    return data, content_type


def media_known(relative_url: str) -> bool:
    """True if this instance already knows the file exists. Never touches storage, so a
    False here means "unknown", not "absent"."""
    with _caches.lock:
        return relative_url in _caches.known_media


def media_exists(relative_url: str) -> bool:
    try:
        kind, record_id, filename = parse_media_url(relative_url)
    except InvalidPath:
        return False
    if media_known(relative_url):
        return True
    exists = get_backend().media_exists(kind, record_id, filename)
    if exists:
        with _caches.lock:
            _caches.known_media.add(relative_url)
    return exists
