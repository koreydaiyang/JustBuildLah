"""Offline test harness: isolated temp storage, no .env, no network, no paid calls."""

from __future__ import annotations

import io
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from google.api_core import exceptions as gexc
from PIL import Image, ImageDraw

os.environ["HOMESTEPS_SKIP_DOTENV"] = "1"

from app import config  # noqa: E402
from app.shared import ai, store  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "sample.json"

BASE_ENV = {
    "HOMESTEPS_SKIP_DOTENV": "1",
    "DEMO_MODE": "1",
    "STORAGE_BACKEND": "local",
    "GEMINI_API_KEY": "",
    "TEXT_MODEL": "",
    "IMAGE_MODEL": "",
    "TTS_MODEL": "",
    "VIDEO_MODEL": "",
    "TTS_VOICE": "Kore",
    "GCS_BUCKET": "",
    "GCS_PREFIX": "homesteps-demo",
    "DEMO_ACCESS_CODE": "",
    "SEED_DEMO": "0",
    "DEMO_SIGNING_SECRET": "",
    "DEMO_SESSION_HOURS": "12",
    "K_SERVICE": "",
    "HOMESTEPS_WARMUP": "0",
    "MEDIA_CACHE_MB": "48",
    "TEXT_THINKING_BUDGET": "",
    "TEXT_THINKING_LEVEL": "",
    "MAX_PAID_CALLS": "300",
    "AI_TIMEOUT_SECONDS": "5",
}


class NoNetworkClient:
    """Stands in for the Google client so a test that forgets to fake a call fails loudly."""

    class _Models:
        def generate_content(self, **_kwargs):
            raise AssertionError("A test tried to make a real Google AI call.")

    models = _Models()


def _reset() -> None:
    from app.admin import service as admin

    admin.reset_attempts()
    config.reset_settings()
    store.reset_backend()
    ai.reset_client()


@pytest.fixture
def make_client(tmp_path, monkeypatch):
    opened: list[TestClient] = []

    def factory(**env: str) -> TestClient:
        values = dict(BASE_ENV, DATA_DIR=str(tmp_path / "data"), FIXTURE_PATH=str(FIXTURE), STATIC_DIR=str(tmp_path / "static"),
                      HOMESTEPS_SCRATCH_DIR=str(tmp_path / "scratch"))
        values.update(env)
        for key, value in values.items():
            monkeypatch.setenv(key, value)
        _reset()
        if values["DEMO_MODE"] == "0":
            ai.reset_client(NoNetworkClient())
        from app.main import create_app

        client = TestClient(create_app())
        client.__enter__()
        opened.append(client)
        return client

    yield factory
    for client in opened:
        client.__exit__(None, None, None)
    _reset()


@pytest.fixture
def client(make_client) -> TestClient:
    """Sample mode (DEMO_MODE=1), gate off, fixture seeded."""
    return make_client()


class FakeAI:
    """Replaces the three adapter functions. Queue results (or exceptions) per schema."""

    def __init__(self) -> None:
        self.json: dict[str, list] = {}
        self.image: list = []
        self.speech: list = []
        self.calls: list[tuple] = []
        self.image_fn = None  # optional: parts -> bytes, for tests where the prompt decides the picture

    @staticmethod
    def _next(queue: list, what: str):
        if not queue:
            raise ai.AIUnavailable(f"no fake {what} queued")
        result = queue.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    def generate_json(self, parts, schema, system_instruction):
        self.calls.append(("json", schema.__name__, list(parts), system_instruction))
        return schema.model_validate(self._next(self.json.setdefault(schema.__name__, []), schema.__name__))

    def generate_image(self, parts):
        self.calls.append(("image", list(parts)))
        if self.image_fn is not None:
            return self.image_fn(list(parts))
        return self._next(self.image, "image")

    def generate_speech(self, text, voice_name):
        self.calls.append(("speech", text, voice_name))
        return self._next(self.speech, "speech")

    def count(self, kind: str) -> int:
        return sum(1 for call in self.calls if call[0] == kind)


@pytest.fixture
def live(make_client, monkeypatch):
    """Live mode (DEMO_MODE=0) with a fake Google AI adapter. Returns (client, fake)."""
    client = make_client(
        DEMO_MODE="0", GEMINI_API_KEY="test-key", TEXT_MODEL="fake-text", IMAGE_MODEL="fake-image", TTS_MODEL="fake-tts"
    )
    fake = FakeAI()
    monkeypatch.setattr(ai, "generate_json", fake.generate_json)
    monkeypatch.setattr(ai, "generate_image", fake.generate_image)
    monkeypatch.setattr(ai, "generate_speech", fake.generate_speech)
    return client, fake


# ---- in-memory fake of the Cloud Storage SDK surface the app uses --------------------
# Every method that would be a network round trip is recorded in bucket.trips.


class FakeBlob:
    def __init__(self, bucket, name):
        self.bucket, self.name = bucket, name
        self._generation = bucket.objects[name][1] if name in bucket.objects else None

    @property
    def generation(self):
        # Like the real library: known from a listing, a download or an upload, never
        # fetched implicitly.
        return self._generation

    def exists(self):
        self.bucket.trips.append(("exists", self.name))
        return self.name in self.bucket.objects

    def download_as_bytes(self, if_generation_match=None):
        self.bucket.trips.append(("download", self.name))
        if self.name not in self.bucket.objects:
            raise gexc.NotFound("no such object")
        data, generation, _ = self.bucket.objects[self.name]
        if if_generation_match is not None and if_generation_match != generation:
            raise gexc.PreconditionFailed("generation mismatch")
        self._generation = generation
        return data

    def upload_from_string(self, data, content_type=None, if_generation_match=None):
        self.bucket.trips.append(("upload", self.name))
        current = self.bucket.objects.get(self.name)
        current_generation = current[1] if current else 0
        if if_generation_match is not None and if_generation_match != current_generation:
            raise gexc.PreconditionFailed("generation mismatch")
        self.bucket.counter += 1
        payload = data if isinstance(data, bytes) else data.encode()
        self.bucket.objects[self.name] = (payload, self.bucket.counter, content_type)
        self._generation = self.bucket.counter


class FakeBucket:
    def __init__(self):
        self.objects, self.counter, self.trips = {}, 0, []

    def blob(self, name):
        blob = FakeBlob(self, name)
        blob._generation = None  # a bare handle knows nothing until it talks to the server
        return blob

    def get_blob(self, name):
        self.trips.append(("metadata", name))
        return FakeBlob(self, name) if name in self.objects else None

    def list_blobs(self, prefix="", max_results=None):
        self.trips.append(("list", prefix))
        return [FakeBlob(self, name) for name in sorted(self.objects) if name.startswith(prefix)][:max_results]


class FakeClient:
    def __init__(self):
        self.buckets = {}

    def bucket(self, name):
        return self.buckets.setdefault(name, FakeBucket())


# ---- image helpers -----------------------------------------------------------------


def image_bytes(fmt: str = "PNG", size: tuple[int, int] = (320, 240), exif: bool = False) -> bytes:
    image = Image.new("RGB", size, (236, 232, 220))
    draw = ImageDraw.Draw(image)
    draw.rectangle([20, 40, 120, 200], fill=(40, 90, 200))
    draw.rectangle([160, 80, 220, 160], fill=(240, 200, 40))
    out = io.BytesIO()
    kwargs = {}
    if exif:
        data = Image.Exif()
        data[0x010F] = "SecretCameraMaker"
        data[0x0132] = "2026:12:05 10:00:00"
        kwargs["exif"] = data
    image.save(out, format=fmt, **kwargs)
    return out.getvalue()


def drawing_bytes() -> bytes:
    image = Image.new("RGBA", (300, 300), (0, 0, 0, 0))  # transparent, like canvas.toBlob
    draw = ImageDraw.Draw(image)
    draw.ellipse([60, 60, 240, 240], fill=(60, 160, 90, 255))
    draw.ellipse([120, 110, 150, 140], fill=(20, 20, 20, 255))
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def blank_bytes() -> bytes:
    out = io.BytesIO()
    Image.new("RGBA", (300, 300), (0, 0, 0, 0)).save(out, format="PNG")
    return out.getvalue()


# ---- flow helpers ------------------------------------------------------------------

ADMIN_PASSCODE = "000000"  # the documented default; not a secret


def unlock_admin(client: TestClient, passcode: str = ADMIN_PASSCODE) -> None:
    response = client.post("/api/admin/unlock", json={"passcode": passcode})
    assert response.status_code == 200, response.text


def approve_guide(client: TestClient, character_id: str, motion: str | None = None) -> dict:
    """What an adult does in the admin area before a child can use a new guide."""
    unlock_admin(client)
    response = client.post(f"/api/admin/characters/{character_id}/approve", json={"motion": motion} if motion else {})
    assert response.status_code == 200, response.text
    return response.json()


BAG_OBJECTS = [
    {"id": "", "label": "blue school bag", "photo_id": "p1", "bbox": [0.1, 0.1, 0.3, 0.6], "confirmed": True},
    {"id": "", "label": "yellow notebook", "photo_id": "p1", "bbox": None, "confirmed": True},
    {"id": "", "label": "green water bottle", "photo_id": "p1", "bbox": [0.7, 0.2, 0.1, 0.5], "confirmed": True},
]


def upload_scan(client: TestClient, photos: int = 1, zone: str = "School bag area"):
    files = [("photos", (f"photo{i}.png", image_bytes(), "image/png")) for i in range(photos)]
    return client.post("/api/home/scans", data={"zone": zone}, files=files)


def confirmed_scan(client: TestClient, objects: list[dict] | None = None, photos: int = 1) -> dict:
    scan = upload_scan(client, photos=photos).json()
    response = client.patch(
        f"/api/home/scans/{scan['id']}", json={"objects": objects or BAG_OBJECTS, "status": "confirmed"}
    )
    assert response.status_code == 200, response.text
    return response.json()


def draft_lesson(client: TestClient, scan: dict | None = None, **settings) -> dict:
    scan = scan or confirmed_scan(client)
    body = {"scan_id": scan["id"], "goal": "Pack my school bag"}
    if settings:
        body["settings"] = settings
    response = client.post("/api/lessons", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def published_lesson(client: TestClient, **step_overrides) -> dict:
    lesson = draft_lesson(client)
    if step_overrides:
        lesson["steps"][0].update(step_overrides)
        edited = client.patch(f"/api/lessons/{lesson['id']}", json=lesson)
        assert edited.status_code == 200, edited.text
    response = client.post(f"/api/lessons/{lesson['id']}/publish", json={"adult_confirmed": True})
    assert response.status_code == 200, response.text
    return response.json()
