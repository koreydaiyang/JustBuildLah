import pytest
from google.api_core import exceptions as gexc

from app.shared import store
from app.shared.store import GCSBackend

# ---- path safety (both backends share these checks) --------------------------------


@pytest.mark.parametrize("bad_id", ["../lessons/x", "..", "a/b", "a\\b", "", ".hidden", "x" * 65, "a b", "a%2Fb", "é"])
def test_ids_that_could_escape_are_rejected(client, bad_id):
    with pytest.raises(store.InvalidPath):
        store.get_record("lessons", bad_id)
    with pytest.raises(store.InvalidPath):
        store.put_record("lessons", bad_id, {"id": bad_id})
    with pytest.raises(store.InvalidPath):
        store.save_media("scans", bad_id, "p1.jpg", b"x")


def test_kinds_and_filenames_are_allowlisted(client):
    with pytest.raises(store.InvalidPath):
        store.get_record("secrets", "x")
    for filename in ("../p1.jpg", "p1.exe", "p1", ".env", "p1.jpg/..", "a.svg", "a.html", "p 1.jpg"):
        with pytest.raises(store.InvalidPath):
            store.save_media("scans", "scan_1", filename, b"x")
    for url in (
        "/media/scans/scan_1/../../records/lessons/lesson_demo.json",
        "/media/records/lessons/lesson_demo.json",
        "/media/scans/scan_1/p1.jpg/extra",
        "media/scans/scan_1/p1.jpg",
        "/static/fixtures/desk.svg",
        "/etc/passwd",
    ):
        with pytest.raises(store.InvalidPath):
            store.read_media(url)
        assert store.media_exists(url) is False


@pytest.mark.parametrize(
    "path",
    [
        "/media/scans/..%2F..%2Frecords/lessons/lesson_demo.json",
        "/media/records/lessons/lesson_demo.json",
        "/media/lessons/lesson_demo/lesson_demo.json",
        "/media/scans/scan_demo/..%2F..%2F..%2F.env",
        "/media/%2e%2e/%2e%2e/etc/passwd",
    ],
)
def test_media_route_never_serves_records_or_arbitrary_paths(client, path):
    assert client.get(path).status_code == 404


def test_records_are_not_reachable_as_media_or_static(client):
    url = store.save_media("scans", "scan_1", "p1.jpg", b"jpeg-bytes")
    assert client.get(url).content == b"jpeg-bytes"
    assert client.get("/data/records/lessons/lesson_demo.json").status_code == 404
    assert client.get("/static/../data/records/lessons/lesson_demo.json").status_code == 404


# ---- local backend -----------------------------------------------------------------


def test_local_create_is_guarded_and_updates_are_atomic(client, tmp_path):
    store.put_record("jobs", "job_1", {"id": "job_1", "n": 1})
    with pytest.raises(store.Conflict):
        store.put_record("jobs", "job_1", {"id": "job_1", "n": 99})
    assert store.get_record("jobs", "job_1")["n"] == 1
    store.put_record("jobs", "job_1", {"id": "job_1", "n": 2}, overwrite=True)

    assert store.mutate_record("jobs", "job_1", lambda r: {**r, "n": r["n"] + 1})["n"] == 3

    def boom(_record):
        raise RuntimeError("abort")

    with pytest.raises(RuntimeError):
        store.mutate_record("jobs", "job_1", boom)
    assert store.get_record("jobs", "job_1")["n"] == 3  # a failed transform writes nothing
    with pytest.raises(store.NotFound):
        store.mutate_record("jobs", "missing", lambda r: r)
    assert [r["id"] for r in store.list_records("jobs")] == ["job_1"]
    assert not list((tmp_path / "data").rglob(".tmp-*"))  # no temp files left behind
    assert (tmp_path / "data" / "records" / "jobs" / "job_1.json").is_file()


# ---- GCS backend against an in-memory fake of the SDK surface we use ----------------


class FakeBlob:
    def __init__(self, bucket, name):
        self.bucket, self.name = bucket, name

    @property
    def generation(self):
        return self.bucket.objects[self.name][1]

    def exists(self):
        return self.name in self.bucket.objects

    def download_as_bytes(self, if_generation_match=None):
        if self.name not in self.bucket.objects:
            raise gexc.NotFound("no such object")
        data, generation, _ = self.bucket.objects[self.name]
        if if_generation_match is not None and if_generation_match != generation:
            raise gexc.PreconditionFailed("generation mismatch")
        return data

    def upload_from_string(self, data, content_type=None, if_generation_match=None):
        current = self.bucket.objects.get(self.name)
        current_generation = current[1] if current else 0
        if if_generation_match is not None and if_generation_match != current_generation:
            raise gexc.PreconditionFailed("generation mismatch")
        self.bucket.counter += 1
        self.bucket.objects[self.name] = (data if isinstance(data, bytes) else data.encode(), self.bucket.counter, content_type)


class FakeBucket:
    def __init__(self):
        self.objects, self.counter = {}, 0

    def blob(self, name):
        return FakeBlob(self, name)

    def get_blob(self, name):
        return FakeBlob(self, name) if name in self.objects else None

    def list_blobs(self, prefix=""):
        return [FakeBlob(self, name) for name in sorted(self.objects) if name.startswith(prefix)]


class FakeClient:
    def __init__(self):
        self.buckets = {}

    def bucket(self, name):
        return self.buckets.setdefault(name, FakeBucket())


@pytest.fixture
def gcs(client):
    fake = FakeClient()
    store.reset_backend(GCSBackend("my-private-bucket", "homesteps-demo", client=fake))
    yield fake.bucket("my-private-bucket")
    store.reset_backend()


def test_gcs_layout_matches_the_contract(gcs):
    store.put_record("sessions", "sess_1", {"id": "sess_1", "n": 1})
    url = store.save_media("characters", "char_1", "avatar.png", b"png-bytes")
    assert url == "/media/characters/char_1/avatar.png"
    assert set(gcs.objects) == {
        "homesteps-demo/records/sessions/sess_1.json",
        "homesteps-demo/media/characters/char_1/avatar.png",
    }
    assert gcs.objects["homesteps-demo/media/characters/char_1/avatar.png"][2] == "image/png"
    assert store.read_media(url) == (b"png-bytes", "image/png")
    assert store.media_exists(url) and not store.media_exists("/media/characters/char_1/other.png")
    assert store.get_record("sessions", "sess_1") == {"id": "sess_1", "n": 1}
    assert store.list_records("sessions") == [{"id": "sess_1", "n": 1}]
    assert store.list_records("lessons") == []
    with pytest.raises(store.NotFound):
        store.get_record("sessions", "missing")
    with pytest.raises(store.NotFound):
        store.read_media("/media/characters/char_1/missing.png")


def test_gcs_create_if_absent_and_conditional_update(gcs):
    store.put_record("sessions", "sess_1", {"id": "sess_1", "n": 1})
    with pytest.raises(store.Conflict):
        store.put_record("sessions", "sess_1", {"id": "sess_1", "n": 99})  # if_generation_match=0
    assert store.mutate_record("sessions", "sess_1", lambda r: {**r, "n": r["n"] + 1})["n"] == 2

    def racing_transform(record):
        # another instance writes between our read and our write
        gcs.blob("homesteps-demo/records/sessions/sess_1.json").upload_from_string(b'{"id":"sess_1","n":50}')
        return {**record, "n": record["n"] + 1}

    with pytest.raises(store.Conflict):
        store.mutate_record("sessions", "sess_1", racing_transform)
    assert store.get_record("sessions", "sess_1")["n"] == 50  # the lost update was refused, not applied
    with pytest.raises(store.NotFound):
        store.mutate_record("sessions", "missing", lambda r: r)


def test_whole_api_flow_runs_on_the_gcs_backend(gcs, client):
    from conftest import published_lesson

    lesson = published_lesson(client)
    assert client.get(lesson["steps"][0]["photo_url"]).status_code == 200
    session = client.post("/api/sessions", json={"lesson_id": lesson["id"], "character_id": "char_demo"})
    assert session.status_code == 404  # this bucket was never seeded: nothing leaks in from local disk
    assert any(name.startswith("homesteps-demo/media/scans/") for name in gcs.objects)
    assert any(name.startswith("homesteps-demo/records/lessons/") for name in gcs.objects)


def test_gcs_failures_are_visible_and_never_fall_back_to_local_disk(make_client, tmp_path):
    class BrokenClient:
        def bucket(self, _name):
            raise gexc.Forbidden("runtime service account lacks storage.objects.get")

    client = make_client(STORAGE_BACKEND="gcs", GCS_BUCKET="my-private-bucket")
    assert client.get("/healthz").status_code == 200  # health never touches storage
    store.reset_backend(GCSBackend("my-private-bucket", "homesteps-demo", client=BrokenClient()))
    response = client.get("/api/lessons")
    assert response.status_code == 503 and "Storage is unavailable" in response.json()["detail"]
    assert "service account" not in response.text  # no internals leaked
    assert not (tmp_path / "data").exists()


def test_gcs_without_a_bucket_is_a_clear_error(make_client):
    client = make_client(STORAGE_BACKEND="gcs", GCS_BUCKET="")
    assert client.get("/healthz").status_code == 200
    assert client.get("/api/lessons").status_code == 503


def test_unknown_storage_backend_is_refused(make_client):
    client = make_client(STORAGE_BACKEND="memory")
    assert client.get("/api/lessons").status_code == 503
