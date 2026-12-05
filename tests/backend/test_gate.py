import time

from conftest import drawing_bytes, upload_scan

CODE = "judge-code-7421"


def _gated(make_client, **env):
    return make_client(DEMO_ACCESS_CODE=CODE, **env)


def test_landing_and_health_stay_public(make_client):
    client = _gated(make_client)
    assert client.get("/healthz").status_code == 200
    assert client.get("/api/health").status_code == 200
    assert client.get("/").status_code == 200


def test_api_and_media_need_the_cookie(make_client):
    client = _gated(make_client)
    for method, path in (
        ("GET", "/api/lessons"),
        ("GET", "/api/lessons/lesson_demo"),
        ("GET", "/api/characters"),
        ("GET", "/api/sessions"),
        ("POST", "/api/sessions"),
        ("POST", "/api/narration"),
        ("POST", "/api/lessons"),
        ("GET", "/media/scans/scan_x/p1.jpg"),
    ):
        response = client.request(method, path, json={} if method == "POST" else None)
        assert response.status_code == 401, path
        assert isinstance(response.json()["detail"], str)
    assert upload_scan(client).status_code == 401  # uploads are blocked before any processing
    assert client.post("/api/characters", files={"doodle": ("d.png", drawing_bytes(), "image/png")}).status_code == 401


def test_unlock_sets_a_signed_httponly_cookie(make_client):
    client = _gated(make_client)
    wrong = client.post("/api/demo/unlock", json={"code": "nope"})
    assert wrong.status_code == 401 and "set-cookie" not in wrong.headers
    assert client.get("/api/lessons").status_code == 401

    ok = client.post("/api/demo/unlock", json={"code": CODE})
    assert ok.status_code == 200 and ok.json() == {"ok": True}
    cookie = ok.headers["set-cookie"]
    assert "hs_demo=" in cookie and "HttpOnly" in cookie and "samesite=lax" in cookie.lower()
    assert "Max-Age=43200" in cookie  # 12 hours: long enough for a judging session
    assert CODE not in cookie
    assert client.get("/api/lessons").status_code == 200

    scan = upload_scan(client).json()
    assert client.get(scan["photos"][0]["url"]).status_code == 200
    client.cookies.clear()
    assert client.get(scan["photos"][0]["url"]).status_code == 401  # stored media is gated too


def test_cookie_is_secure_behind_https(make_client):
    client = _gated(make_client)
    response = client.post("/api/demo/unlock", json={"code": CODE}, headers={"x-forwarded-proto": "https"})
    assert "Secure" in response.headers["set-cookie"]


def test_forged_expired_or_stale_cookies_are_rejected(make_client, monkeypatch):
    client = _gated(make_client)
    client.post("/api/demo/unlock", json={"code": CODE})
    good = client.cookies.get("hs_demo")
    expires, nonce, signature = good.split(".")

    def attempt(value):
        client.cookies.clear()
        client.cookies.set("hs_demo", value)
        return client.get("/api/lessons").status_code

    assert attempt(good) == 200
    assert attempt(f"{int(expires) + 99999}.{nonce}.{signature}") == 401  # extended expiry breaks the signature
    assert attempt(f"{expires}.{nonce}.{'0' * 64}") == 401
    assert attempt("garbage") == 401
    assert attempt(CODE) == 401  # the raw code is not a session

    real_time = time.time
    monkeypatch.setattr(time, "time", lambda: real_time() + 13 * 3600)
    assert attempt(good) == 401  # expired
    monkeypatch.setattr(time, "time", real_time)

    rotated = make_client(DEMO_ACCESS_CODE="a-new-code")  # rotating the code logs everyone out
    rotated.cookies.set("hs_demo", good)
    assert rotated.get("/api/lessons").status_code == 401


def test_unlock_is_rate_limited(make_client):
    client = _gated(make_client)
    codes = [client.post("/api/demo/unlock", json={"code": f"guess-{i}"}).status_code for i in range(10)]
    assert codes[:8] == [401] * 8 and codes[8:] == [429, 429]
    assert client.post("/api/demo/unlock", json={"code": CODE}).status_code == 429  # even the right code waits


def test_cross_site_writes_are_refused(make_client):
    client = _gated(make_client)
    client.post("/api/demo/unlock", json={"code": CODE})
    body = {"lesson_id": "lesson_demo", "character_id": "char_demo"}
    assert client.post("/api/sessions", json=body, headers={"origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/sessions", json=body, headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert client.post("/api/demo/unlock", json={"code": CODE}, headers={"origin": "https://evil.example"}).status_code == 403
    # Same host is accepted whatever scheme the proxy shows the app (TLS ends at Cloud Run).
    assert client.post("/api/sessions", json=body, headers={"origin": "https://testserver"}).status_code == 201
    assert client.post("/api/sessions", json=body, headers={"origin": "http://testserver"}).status_code == 201
    assert client.post("/api/sessions", json=body, headers={"sec-fetch-site": "same-origin"}).status_code == 201


def test_local_dev_without_a_code_has_no_gate(client):
    assert client.get("/api/lessons").status_code == 200
    assert client.post("/api/demo/unlock", json={"code": "anything"}).json() == {"ok": True}


def test_deployed_without_durable_storage_is_forced_read_only(make_client):
    client = make_client(K_SERVICE="homesteps", DEMO_MODE="1")
    assert client.get("/healthz").status_code == 200
    assert client.get("/api/lessons/lesson_demo").status_code == 200  # the sample fixture can be read
    assert upload_scan(client).status_code == 403
    assert client.post("/api/sessions", json={"lesson_id": "lesson_demo", "character_id": "char_demo"}).status_code == 403
    assert client.post("/api/narration", json={}).status_code == 403
    assert client.get("/media/scans/scan_x/p1.jpg").status_code == 403
    assert client.post("/api/demo/unlock", json={"code": "x"}).status_code == 403

    assert "read-only" in upload_scan(client).json()["detail"]

    live = make_client(K_SERVICE="homesteps", DEMO_MODE="0", GEMINI_API_KEY="k", TEXT_MODEL="m")
    assert live.get("/api/lessons").status_code == 403  # live mode with no gate exposes nothing at all
    assert live.get("/healthz").status_code == 200


def test_oversized_request_is_refused_from_its_headers(client):
    response = client.post(
        "/api/home/scans", content=b"x", headers={"content-length": str(40 * 1024 * 1024), "content-type": "multipart/form-data; boundary=x"}
    )
    assert response.status_code == 413


def test_deployed_with_a_code_but_no_durable_storage_never_writes_to_container_disk(make_client, tmp_path):
    client = make_client(K_SERVICE="homesteps", DEMO_ACCESS_CODE=CODE, STORAGE_BACKEND="local")
    assert client.get("/api/lessons/lesson_demo").status_code == 200  # sample is readable for the smoke test
    assert upload_scan(client).status_code == 403
    assert client.post("/api/demo/unlock", json={"code": CODE}).status_code == 403
    assert not (tmp_path / "data").exists()  # DATA_DIR is ignored; only scratch space holds the sample


def test_deployed_with_gcs_and_no_code_is_open_to_everyone(make_client):
    """The public demo: no access code, so the app and its bundled demo are simply there."""
    client = make_client(K_SERVICE="homesteps", STORAGE_BACKEND="gcs", GCS_BUCKET="b")
    from app.config import get_settings

    assert get_settings().gate_mode == "open"
    assert client.get("/api/health").status_code == 200
    assert client.post("/api/demo/unlock", json={"code": "anything"}).json() == {"ok": True}


def test_an_access_code_is_still_honoured_when_one_is_set_on_purpose(make_client):
    client = make_client(K_SERVICE="homesteps", DEMO_ACCESS_CODE=CODE, STORAGE_BACKEND="gcs", GCS_BUCKET="b")
    assert client.get("/api/lessons").status_code == 401
    assert client.post("/api/demo/unlock", json={"code": CODE}).status_code == 200
