"""Performance budgets and the correctness of everything that makes the app fast.

Round trips to Cloud Storage are counted on an in-memory fake, so these are exact and
do not depend on timing. If one fails after a change, the change added a network call
to a hot path (or made a cache unsafe)."""

import io
import json
import threading
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from conftest import FakeAI, FakeClient, approve_guide, drawing_bytes, image_bytes, published_lesson
from google import genai
from google.genai import types
from PIL import Image

from app import config
from app.shared import ai, images, store
from app.shared.store import GCSBackend


@pytest.fixture
def cloud(make_client, monkeypatch):
    """Live mode on the fake bucket with a fake model. Returns (client, bucket, fake_ai)."""
    client = make_client(
        DEMO_MODE="0", GEMINI_API_KEY="k", TEXT_MODEL="t", IMAGE_MODEL="i", TTS_MODEL="s",
        STORAGE_BACKEND="gcs", GCS_BUCKET="bucket",
    )
    bucket = FakeClient().bucket("bucket")

    class _Client:
        def bucket(self, _name):
            return bucket

    store.reset_backend(GCSBackend("bucket", "homesteps-demo", client=_Client()))
    fake = FakeAI()
    monkeypatch.setattr(ai, "generate_json", fake.generate_json)
    monkeypatch.setattr(ai, "generate_image", fake.generate_image)
    monkeypatch.setattr(ai, "generate_speech", fake.generate_speech)
    return client, bucket, fake


STEP = {
    "title": "Open the bag", "instruction": "Open your blue bag.", "narration": "Open your blue school bag.",
    "hint": "Look at the blue bag.", "completion_criteria": "The bag is open.",
    "object_ids": ["o1"], "photo_id": "p1", "adult_required": False,
}
OBJECTS = [{"id": "", "label": "blue school bag", "photo_id": "p1", "bbox": None, "confirmed": True}]


def _setup(client, fake, photos=1):
    """A published lesson and a guide, created through the API."""
    fake.json["DetectionResult"] = [{"objects": []}]
    files = [("photos", (f"{i}.png", image_bytes(), "image/png")) for i in range(photos)]
    scan = client.post("/api/home/scans", data={"zone": "Desk"}, files=files).json()
    client.patch(f"/api/home/scans/{scan['id']}", json={"objects": OBJECTS, "status": "confirmed"})
    fake.json["DraftLesson"] = [{"grounded": True, "problem": "", "title": "Pack", "steps": [STEP, STEP, STEP]}]
    lesson = client.post("/api/lessons", json={"scan_id": scan["id"], "goal": "Pack my school bag"}).json()
    lesson = client.post(f"/api/lessons/{lesson['id']}/publish", json={"adult_confirmed": True}).json()
    fake.json["CharacterDescription"] = [
        {"name": "Rex", "species": "dino", "visual_description": "green", "personality": "calm", "catchphrase": "Hi."}
    ]
    out = io.BytesIO()
    Image.new("RGB", (64, 64), (60, 160, 90)).save(out, format="PNG")
    fake.image = [out.getvalue()]
    character = client.post("/api/characters", files={"doodle": ("d.png", drawing_bytes(), "image/png")}).json()
    return scan, lesson, approve_guide(client, character["id"])


def _trips(bucket, action) -> list[str]:
    bucket.trips.clear()
    result = action()
    assert getattr(result, "status_code", 200) < 300, getattr(result, "text", "")
    return [kind for kind, _name in bucket.trips]


# ---- round-trip budgets ------------------------------------------------------------


def test_a_practice_tap_costs_one_read_and_one_write(cloud):
    client, bucket, fake = cloud
    _scan, lesson, character = _setup(client, fake)
    session = client.post("/api/sessions", json={"lesson_id": lesson["id"], "character_id": character["id"]}).json()
    act = lambda body: client.post(f"/api/sessions/{session['id']}/action", json=body)  # noqa: E731
    for body in (
        {"step_id": "s1", "action": "hint"},
        {"step_id": None, "action": "pause"},
        {"step_id": None, "action": "resume"},
        {"step_id": "s1", "action": "complete"},
    ):
        assert _trips(bucket, lambda: act(body)) == ["download", "upload"], body


def test_starting_practice_and_opening_the_player_reuse_immutable_records(cloud):
    client, bucket, fake = cloud
    scan, lesson, character = _setup(client, fake)
    start = lambda: client.post("/api/sessions", json={"lesson_id": lesson["id"], "character_id": character["id"]})  # noqa: E731
    start()
    assert _trips(bucket, start) == ["upload"]  # lesson and guide come from memory

    def mount():
        for path in (f"/api/lessons/{lesson['id']}", f"/api/home/scans/{scan['id']}", f"/api/characters/{character['id']}"):
            assert client.get(path).status_code == 200
    mount()
    assert _trips(bucket, mount) == ["download"]  # only the scan, which is still editable in principle


def test_repeat_narration_and_media_never_touch_storage(cloud):
    client, bucket, fake = cloud
    _scan, lesson, character = _setup(client, fake)
    body = {"lesson_id": lesson["id"], "step_id": "s1", "character_id": character["id"], "kind": "instruction"}
    fake.speech = [ai.pcm_to_wav(b"\x01\x00" * 2400)]
    bucket.trips.clear()
    first = client.post("/api/narration", json=body).json()
    assert first["source"] == "gemini_tts"
    assert [kind for kind, _ in bucket.trips] == ["exists", "upload"]  # first play: one check, one save
    assert _trips(bucket, lambda: client.post("/api/narration", json=body)) == []
    assert _trips(bucket, lambda: client.get(first["audio_url"])) == []
    assert _trips(bucket, lambda: client.get(lesson["steps"][0]["photo_url"])) == []
    assert _trips(bucket, lambda: client.get(character["avatar_url"])) == []
    assert fake.count("speech") == 1

    store.reset_backend(store.get_backend())  # what a restarted instance knows: nothing in memory
    restarted = _trips(bucket, lambda: client.post("/api/narration", json=body))
    assert restarted.count("exists") == 1 and "upload" not in restarted
    assert fake.count("speech") == 1  # the stored audio is reused; nothing is paid for twice


def test_listing_downloads_only_what_changed(cloud):
    client, bucket, fake = cloud
    _scan, lesson, character = _setup(client, fake)
    sessions = [
        client.post("/api/sessions", json={"lesson_id": lesson["id"], "character_id": character["id"]}).json()
        for _ in range(12)
    ]
    history = lambda: client.get(f"/api/sessions?lesson_id={lesson['id']}")  # noqa: E731
    assert _trips(bucket, history) == ["list"]  # every record was already seen at its current generation
    assert len(history().json()) == 12

    client.post(f"/api/sessions/{sessions[3]['id']}/action", json={"step_id": "s1", "action": "hint"})
    assert _trips(bucket, history) == ["list"]  # our own write refreshed the entry
    assert next(s for s in history().json() if s["id"] == sessions[3]["id"])["current_hints_used"] == 1


def test_listing_sees_writes_made_by_another_instance(cloud):
    client, bucket, fake = cloud
    _scan, lesson, character = _setup(client, fake)
    session = client.post("/api/sessions", json={"lesson_id": lesson["id"], "character_id": character["id"]}).json()
    history = lambda: client.get(f"/api/sessions?lesson_id={lesson['id']}")  # noqa: E731
    history()
    name = f"homesteps-demo/records/sessions/{session['id']}.json"
    changed = dict(json.loads(bucket.objects[name][0]), current_hints_used=7)
    bucket.counter += 1  # a different writer: new content, new generation, our caches untouched
    bucket.objects[name] = (json.dumps(changed).encode(), bucket.counter, "application/json")
    assert _trips(bucket, history) == ["list", "download"]
    assert history().json()[0]["current_hints_used"] == 7

    del bucket.objects[name]  # and a deletion
    assert history().json() == []


def test_a_fresh_instance_lists_in_parallel(cloud):
    client, bucket, fake = cloud
    _scan, lesson, character = _setup(client, fake)
    for _ in range(6):
        client.post("/api/sessions", json={"lesson_id": lesson["id"], "character_id": character["id"]})
    store.get_backend()._listed.clear()  # what a newly started instance knows: nothing
    in_flight, peak, lock = 0, 0, threading.Lock()
    original = type(bucket.blob("x")).download_as_bytes

    def tracked(self, *args, **kwargs):
        nonlocal in_flight, peak
        with lock:
            in_flight += 1
            peak = max(peak, in_flight)
        try:
            threading.Event().wait(0.02)
            return original(self, *args, **kwargs)
        finally:
            with lock:
                in_flight -= 1

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(type(bucket.blob("x")), "download_as_bytes", tracked)
        assert len(client.get("/api/sessions").json()) == 6
    assert peak > 1


def test_five_photos_are_stored_side_by_side(cloud):
    client, bucket, fake = cloud
    fake.json["DetectionResult"] = [{"objects": []}]
    files = [("photos", (f"{i}.png", image_bytes(), "image/png")) for i in range(5)]
    assert _trips(bucket, lambda: client.post("/api/home/scans", data={"zone": "Desk"}, files=files)) == ["upload"] * 6
    assert sorted(n.rsplit("/", 1)[1] for n in bucket.objects if "/media/" in n) == [f"p{i}.jpg" for i in range(1, 6)]


def test_nothing_is_stored_when_one_photo_is_bad(cloud):
    client, bucket, _fake = cloud
    files = [("photos", ("a.png", image_bytes(), "image/png")), ("photos", ("b.png", b"not an image", "image/png"))]
    response = client.post("/api/home/scans", data={"zone": "Desk"}, files=files)
    assert response.status_code == 422 and response.json()["detail"].startswith("Photo 2:")
    assert bucket.objects == {} and bucket.trips == []


# ---- the caches must never serve something stale ------------------------------------


def test_drafts_are_never_served_from_memory(client):
    from conftest import draft_lesson

    lesson = draft_lesson(client)
    client.get(f"/api/lessons/{lesson['id']}")
    edited = client.patch(f"/api/lessons/{lesson['id']}", json=dict(lesson, title="Second title")).json()
    assert client.get(f"/api/lessons/{lesson['id']}").json() == edited
    store.mutate_record("lessons", lesson["id"], lambda record: {**record, "title": "Edited elsewhere"})
    assert client.get(f"/api/lessons/{lesson['id']}").json()["title"] == "Edited elsewhere"


def test_publishing_replaces_whatever_was_cached(client):
    lesson = published_lesson(client)
    assert client.get(f"/api/lessons/{lesson['id']}").json()["status"] == "published"
    session = client.post("/api/sessions", json={"lesson_id": lesson["id"], "character_id": "char_demo"})
    assert session.status_code == 201


def test_final_record_cache_expires_and_is_bounded(client, monkeypatch):
    assert client.get("/api/characters/char_demo").json()["name"] == "Pip"
    store.get_backend().put_record("characters", "char_demo", {**store.get_record("characters", "char_demo"), "name": "Changed underneath"}, True)
    assert client.get("/api/characters/char_demo").json()["name"] == "Pip"  # still within its few minutes
    clock = store.time.monotonic()
    monkeypatch.setattr(store.time, "monotonic", lambda: clock + store.FINAL_TTL_SECONDS + 1)
    assert client.get("/api/characters/char_demo").json()["name"] == "Changed underneath"
    monkeypatch.setattr(store, "FINAL_MAX_ENTRIES", 3)
    for index in range(10):
        store._caches.put_final(("jobs", f"job_{index}"), {"id": index})
    assert len(store._caches.final) == 3


def test_media_cache_is_bounded_and_recovers_from_deleted_files(make_client, tmp_path):
    client = make_client(MEDIA_CACHE_MB="1")
    urls = [store.save_media("scans", "scan_1", f"p{i}.jpg", bytes([i]) * 400_000) for i in range(1, 6)]
    assert store._caches.media_bytes <= 1024 * 1024 and len(store._caches.media) == 2  # oldest evicted
    assert client.get(urls[0]).content == bytes([1]) * 400_000  # evicted, so re-read from storage
    assert store.media_exists(urls[4])

    (tmp_path / "data" / "media" / "scans" / "scan_1" / "p1.jpg").unlink()
    store._caches.forget_media(urls[0])
    store._caches.known_media.add(urls[0])  # the instance still believes the file exists
    assert client.get(urls[0]).status_code == 404
    assert store.media_exists(urls[0]) is False  # and stops believing it after one miss

    off = make_client(MEDIA_CACHE_MB="0")
    url = store.save_media("scans", "scan_2", "p1.jpg", b"x" * 1000)
    assert store._caches.media == {} and off.get(url).content == b"x" * 1000


def test_two_taps_on_play_pay_for_one_speech_call(live):
    client, fake = live
    from test_child import _live_lesson_and_character

    lesson, character = _live_lesson_and_character(client, fake)
    started, release = threading.Event(), threading.Event()

    def slow_speech(text, voice):
        fake.calls.append(("speech", text, voice))
        started.set()
        release.wait(5)
        return ai.pcm_to_wav(b"\x01\x00" * 2400)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ai, "generate_speech", slow_speech)
        body = {"lesson_id": lesson["id"], "step_id": "s1", "character_id": character["id"], "kind": "instruction"}
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(client.post, "/api/narration", json=body) for _ in range(3)]
            assert started.wait(5)
            threading.Event().wait(0.1)  # let the other two reach the lock
            release.set()
            replies = [future.result().json() for future in futures]
    assert fake.count("speech") == 1
    assert {reply["source"] for reply in replies} == {"gemini_tts"} and len({reply["audio_url"] for reply in replies}) == 1


# ---- media delivery ----------------------------------------------------------------


def test_media_supports_byte_ranges_and_long_private_caching(client):
    payload = bytes(range(256)) * 4
    url = store.save_media("characters", "char_1", "tts_abc.wav", payload)
    full = client.get(url)
    assert full.status_code == 200 and full.content == payload
    assert full.headers["accept-ranges"] == "bytes"
    assert full.headers["cache-control"] == "private, max-age=86400, immutable"
    assert "content-encoding" not in full.headers

    for header, start, end in (("bytes=0-1", 0, 1), ("bytes=100-199", 100, 199), ("bytes=1000-", 1000, 1023), ("bytes=-24", 1000, 1023), ("bytes=1000-99999", 1000, 1023)):
        part = client.get(url, headers={"range": header})
        assert part.status_code == 206, header
        assert part.content == payload[start : end + 1]
        assert part.headers["content-range"] == f"bytes {start}-{end}/1024"
        assert part.headers["content-length"] == str(end - start + 1)

    for header in ("bytes=2000-", "bytes=5-2", "bytes=-0"):
        bad = client.get(url, headers={"range": header})
        assert bad.status_code == 416 and bad.headers["content-range"] == "bytes */1024", header
    for header in ("bytes=0-1,5-6", "items=0-1", "bytes=-"):  # unsupported forms fall back to the whole file
        assert client.get(url, headers={"range": header}).status_code == 200, header


def test_static_files_are_compressed_but_api_and_media_are_not(make_client, tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    (static / "app.js").write_text("export const value = 'homesteps';\n" * 400)
    (static / "tiny.css").write_text("body{margin:0}")
    client = make_client()
    big = client.get("/static/app.js", headers={"accept-encoding": "gzip"})
    assert big.headers["content-encoding"] == "gzip" and big.text.count("homesteps") == 400
    assert int(big.headers["content-length"]) < 2000  # 13 kB of script
    assert "content-encoding" not in client.get("/static/tiny.css", headers={"accept-encoding": "gzip"}).headers
    assert "content-encoding" not in client.get("/static/app.js", headers={"accept-encoding": "identity"}).headers
    assert "content-encoding" not in client.get("/api/lessons", headers={"accept-encoding": "gzip"}).headers


# ---- images ------------------------------------------------------------------------


def test_large_jpeg_takes_the_reduced_decode_path_and_keeps_orientation():
    source = Image.new("RGB", (4000, 3000), (200, 180, 160))
    for x in range(0, 4000, 400):
        source.paste((30, 90, 200), (x, 0, x + 200, 3000))
    exif = Image.Exif()
    exif[0x0112] = 6  # stored sideways, as phones do
    raw = io.BytesIO()
    source.save(raw, format="JPEG", quality=90, exif=exif)

    opened = images._open(raw.getvalue(), 1280)
    assert opened.size == (2000, 1500)  # decoded at half scale: a quarter of the pixels, still above the target

    clean, ext, mime = images.sanitize_photo(raw.getvalue())
    result = Image.open(io.BytesIO(clean))
    assert (ext, mime) == ("jpg", "image/jpeg")
    assert result.size == (960, 1280)  # rotated upright and bounded
    assert not result.getexif()


def test_damaged_uploads_are_still_rejected():
    for fmt in ("PNG", "JPEG", "WEBP"):
        whole = image_bytes(fmt, size=(640, 480))
        with pytest.raises(images.ImageError):
            images.sanitize_photo(whole[: len(whole) // 2])  # truncated
    png = image_bytes("PNG", size=(640, 480))
    with pytest.raises(images.ImageError):
        images.sanitize_photo(png[:100] + b"\x00" * 200 + png[300:])  # PNG checksum no longer matches


# ---- Google AI adapter -------------------------------------------------------------


@pytest.fixture
def sdk(monkeypatch):
    def configure(**env):
        values = {
            "HOMESTEPS_SKIP_DOTENV": "1", "DEMO_MODE": "0", "GEMINI_API_KEY": "k", "TEXT_MODEL": "text-model",
            "TEXT_THINKING_BUDGET": "", "TEXT_THINKING_LEVEL": "", **env,
        }
        for key, value in values.items():
            monkeypatch.setenv(key, value)
        config.reset_settings()
        bodies = []

        def handler(request: httpx.Request) -> httpx.Response:
            bodies.append(json.loads(request.content))
            return httpx.Response(200, json={"candidates": [{"content": {"role": "model", "parts": [{"text": '{"objects":[]}'}]}}]})

        transport = httpx.Client(transport=httpx.MockTransport(handler))
        ai.reset_client(genai.Client(api_key="k", http_options=types.HttpOptions(httpx_client=transport)))
        return bodies

    yield configure
    ai.reset_client()
    config.reset_settings()


def test_thinking_controls_are_sent_only_when_configured(sdk):
    from app.shared.models import DetectionResult

    bodies = sdk()
    ai.generate_json(["x"], DetectionResult, "s")
    assert "thinking" not in json.dumps(bodies[0]).lower()  # default: leave the model alone

    bodies = sdk(TEXT_THINKING_BUDGET="0")
    ai.generate_json(["x"], DetectionResult, "s")
    assert bodies[0]["generationConfig"]["thinkingConfig"] == {"thinking_budget": 0}

    bodies = sdk(TEXT_THINKING_LEVEL="low", TEXT_THINKING_BUDGET="512")
    ai.generate_json(["x"], DetectionResult, "s")
    assert bodies[0]["generationConfig"]["thinkingConfig"] == {"thinking_level": "LOW"}  # the level wins


def test_retry_pauses_briefly_after_a_server_error_but_not_after_bad_output(sdk, monkeypatch):
    from app.shared.models import DetectionResult

    pauses = []
    monkeypatch.setattr(ai.time, "sleep", pauses.append)
    sdk()
    busy = lambda: httpx.Response(503, json={"error": {"code": 503, "message": "busy", "status": "UNAVAILABLE"}})  # noqa: E731
    text = lambda t: httpx.Response(200, json={"candidates": [{"content": {"role": "model", "parts": [{"text": t}]}}]})  # noqa: E731

    def run(replies):
        transport = httpx.Client(transport=httpx.MockTransport(lambda _request: replies.pop(0)))
        ai.reset_client(genai.Client(api_key="k", http_options=types.HttpOptions(httpx_client=transport)))
        return ai.generate_json(["x"], DetectionResult, "s")

    assert run([busy(), text('{"objects":[]}')]).objects == []
    assert pauses == [ai.RETRY_PAUSE_SECONDS]  # a struggling backend gets a moment before the single retry
    assert run([text("not json"), text('{"objects":[]}')]).objects == []
    assert pauses == [ai.RETRY_PAUSE_SECONDS]  # a malformed answer is retried at once


# ---- cold start --------------------------------------------------------------------


def test_warm_up_opens_storage_and_builds_the_ai_client_without_spending(cloud):
    import app.main as main

    client, bucket, fake = cloud
    ai.reset_client()
    bucket.trips.clear()
    main.warm_up()
    assert [kind for kind, _ in bucket.trips] == ["list"]  # one tiny listing, nothing written
    assert ai._client is not None and ai.calls_made() == 0 and fake.calls == []
    assert client.get("/healthz").status_code == 200


def test_warm_up_failure_is_harmless_and_it_only_runs_on_cloud_run(make_client, monkeypatch):
    import app.main as main

    client = make_client(STORAGE_BACKEND="gcs", GCS_BUCKET="")  # misconfigured on purpose
    assert config.get_settings().warm_up is False  # not on Cloud Run
    main.warm_up()  # must not raise
    assert client.get("/healthz").status_code == 200

    started = []
    monkeypatch.setattr(main, "warm_up", lambda: started.append(True))
    make_client(K_SERVICE="svc", HOMESTEPS_WARMUP="1")
    deadline = threading.Event()
    for _ in range(50):
        if started:
            break
        deadline.wait(0.02)
    assert started == [True]
    make_client(K_SERVICE="svc", HOMESTEPS_WARMUP="0")
    deadline.wait(0.1)
    assert started == [True]  # switched off: no second run


def test_static_requests_are_404_not_500_before_the_frontend_is_in_the_build(make_client, tmp_path):
    client = make_client(STATIC_DIR=str(tmp_path / "not-there-yet"))
    assert client.get("/static/index.html").status_code == 404
    assert client.get("/static/fixtures/desk.svg").status_code == 404
    assert client.get("/").status_code == 200  # the plain notice, not an error


def test_static_files_are_revalidated_so_a_redeploy_is_seen_at_once(client, tmp_path):
    folder = tmp_path / "static"
    folder.mkdir(exist_ok=True)
    (folder / "app.js").write_text("console.log('v1');\n" * 200)

    first = client.get("/static/app.js")
    assert first.status_code == 200 and first.headers["cache-control"] == "no-cache"
    again = client.get("/static/app.js", headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304 and again.content == b""

    (folder / "app.js").write_text("console.log('v2');\n" * 300)
    changed = client.get("/static/app.js", headers={"If-None-Match": first.headers["etag"]})
    assert changed.status_code == 200 and "v2" in changed.text
