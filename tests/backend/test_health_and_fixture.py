import json

from conftest import FIXTURE

from app.shared import store

SAMPLE = json.loads(FIXTURE.read_text())


def test_healthz_needs_no_credentials(make_client):
    client = make_client(DEMO_MODE="0", GEMINI_API_KEY="", STORAGE_BACKEND="gcs", GCS_BUCKET="")
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_api_health_reports_mode_and_nothing_secret(make_client):
    assert make_client().get("/api/health").json() == {"ok": True, "demo_mode": True}
    live = make_client(DEMO_MODE="0", GEMINI_API_KEY="super-secret-key")
    body = live.get("/api/health")
    assert body.json() == {"ok": True, "demo_mode": False}
    assert "super-secret-key" not in body.text


def test_root_without_frontend_is_a_plain_notice(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "frontend" in response.text.lower()
    assert "<html" not in response.text.lower()  # the backend never ships its own UI


def test_root_and_static_serve_the_frontend_when_present(make_client, tmp_path):
    static = tmp_path / "static"
    (static / "fixtures").mkdir(parents=True)
    (static / "index.html").write_text("<!doctype html><title>HomeSteps</title>")
    (static / "fixtures" / "desk.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
    client = make_client()
    assert "HomeSteps" in client.get("/").text
    assert client.get("/static/fixtures/desk.svg").status_code == 200
    assert client.get("/static/../app/config.py").status_code == 404


def test_fixture_records_match_the_contract_exactly(client):
    assert client.get("/api/home/scans/scan_demo").json() == SAMPLE["scan"]
    assert client.get("/api/lessons/lesson_demo").json() == {**SAMPLE["lesson"], "kind": "skill"}
    # The fields added to contract v2.0, with the values that mean "nothing extra": no puppet, no
    # gesture pictures, moves as one piece. The bundled sample guide needs no adult review.
    extra = {"rig": None, "poses": None, "motion": "still", "review": "approved"}
    assert client.get("/api/characters/char_demo").json() == {**SAMPLE["character"], **extra}
    assert [lesson["id"] for lesson in client.get("/api/lessons?status=published").json()] == ["lesson_demo"]
    assert client.get("/api/lessons?status=draft").json() == []


def test_seed_is_idempotent_and_never_overwrites(make_client):
    make_client()
    store.mutate_record("characters", "char_demo", lambda record: {**record, "name": "Renamed"})
    again = make_client()  # same data dir, fresh app start
    assert again.get("/api/characters/char_demo").json()["name"] == "Renamed"
    assert len(again.get("/api/characters").json()) == 1


def test_live_mode_does_not_seed(make_client):
    client = make_client(DEMO_MODE="0")
    assert client.get("/api/lessons").json() == []
    assert client.get("/api/lessons/lesson_demo").status_code == 404


def test_unknown_ids_and_routes_return_detail_strings(client):
    for path in ("/api/lessons/nope", "/api/home/scans/nope", "/api/characters/nope", "/api/sessions/nope", "/api/nope"):
        response = client.get(path)
        assert response.status_code == 404, path
        assert isinstance(response.json()["detail"], str)


def test_validation_errors_are_normalised_to_one_string(client):
    response = client.post("/api/sessions", json={"lesson_id": "lesson_demo"})
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)
    assert "character_id" in response.json()["detail"]
    assert client.get("/api/lessons?status=archived").status_code == 422
