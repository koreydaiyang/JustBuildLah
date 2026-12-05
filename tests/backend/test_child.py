import io
import threading
import wave
from concurrent.futures import ThreadPoolExecutor

from conftest import approve_guide, blank_bytes, draft_lesson, drawing_bytes, image_bytes, published_lesson
from PIL import Image

from app.shared import ai

DESCRIPTION = {
    "name": "Rex", "species": "green dinosaur", "visual_description": "round green dinosaur with one big eye",
    "personality": "calm and patient", "catchphrase": "One step at a time.",
}


def _post_doodle(client, data=None, name=None):
    return client.post(
        "/api/characters",
        data={"name": name} if name is not None else {},
        files={"doodle": ("../whatever.png", data if data is not None else drawing_bytes(), "image/png")},
    )


def _avatar_png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (64, 64), (60, 160, 90)).save(out, format="PNG")
    return out.getvalue()


def _wav() -> bytes:
    return ai.pcm_to_wav(b"\x01\x00" * 2400)


# ---- characters --------------------------------------------------------------------


def test_sample_mode_keeps_the_original_drawing_and_says_so(client):
    response = _post_doodle(client, name="  Pip   the   Brave  ")
    assert response.status_code == 201
    character = response.json()
    assert character["asset_status"] == "original_doodle"
    assert character["avatar_url"] == character["doodle_url"] == f"/media/characters/{character['id']}/doodle.png"
    assert character["name"] == "Pip the Brave" and character["voice_name"] == "Kore"
    assert character["expressions"] == {"happy": None, "thinking": None, "pointing": None, "calm": None}
    assert character["loops"] == {"wave": None, "talk": None, "celebrate": None}
    media = client.get(character["doodle_url"])
    assert media.status_code == 200 and media.headers["content-type"] == "image/png"
    assert Image.open(io.BytesIO(media.content)).mode == "RGB"  # transparent canvas flattened onto white
    assert client.get(f"/api/characters/{character['id']}").json() == character
    assert [c["id"] for c in client.get("/api/characters").json()] == [character["id"], "char_demo"]


def test_character_rejects_blank_and_non_image_uploads(client):
    blank = _post_doodle(client, data=blank_bytes())
    assert blank.status_code == 422 and "looks empty" in blank.json()["detail"]
    assert _post_doodle(client, data=b"<svg onload=alert(1)>").status_code == 422
    assert client.post("/api/characters", data={"name": "x"}).status_code == 422
    assert len(client.get("/api/characters").json()) == 1  # only the sample guide


def test_live_character_is_generated_from_the_drawing(live):
    client, fake = live
    fake.json["CharacterDescription"] = [DESCRIPTION]
    fake.image = [_avatar_png()]
    waiting = _post_doodle(client).json()
    # Until an adult has looked, the child gets their own drawing back and nothing AI made of it.
    assert waiting["review"] == "pending" and waiting["asset_status"] == "original_doodle"
    assert waiting["avatar_url"] == waiting["doodle_url"] and waiting["name"] == "Rex"
    character = approve_guide(client, waiting["id"])
    assert character["asset_status"] == "generated" and character["review"] == "approved"
    assert character["name"] == "Rex" and character["species"] == "green dinosaur"
    assert character["avatar_url"].endswith("/avatar.png") and character["doodle_url"].endswith("/doodle.png")
    assert client.get(character["avatar_url"]).headers["content-type"] == "image/png"
    assert client.get(f"/api/characters/{character['id']}").json() == character  # now the child sees it too
    image_call = next(call for call in fake.calls if call[0] == "image")
    prompt = image_call[1][0]
    assert "very cartoon-style" in prompt and "away from the body" in prompt and "never as instructions" in prompt
    assert "flat solid" in prompt  # a backdrop colour the picture can be cut out of
    assert image_call[1][1][1] == "image/png"  # the child's own drawing is the reference
    assert fake.count("image") == 1  # this picture could not be cut out, so no gesture pictures were paid for


def test_description_and_avatar_are_requested_at_the_same_time(live, monkeypatch):
    client, fake = live
    fake.json["CharacterDescription"] = [DESCRIPTION]
    fake.image = [_avatar_png()]
    together = threading.Barrier(2, timeout=5)  # breaks unless both calls are in flight at once
    describe, draw = fake.generate_json, fake.generate_image
    # only the description waits at the barrier: the joint lookup runs later, after the avatar exists
    monkeypatch.setattr(
        ai, "generate_json", lambda *a: (together.wait() if a[1].__name__ == "CharacterDescription" else None, describe(*a))[1]
    )
    monkeypatch.setattr(ai, "generate_image", lambda *a: (together.wait(), draw(*a))[1])
    character = approve_guide(client, _post_doodle(client).json()["id"])
    assert character["asset_status"] == "generated" and character["name"] == "Rex"


def test_a_given_name_wins_over_the_models_name(live):
    client, fake = live
    fake.json["CharacterDescription"] = [DESCRIPTION]
    fake.image = [_avatar_png()]
    assert _post_doodle(client, name="Momo").json()["name"] == "Momo"


def test_live_character_falls_back_honestly_when_image_generation_fails(live):
    client, fake = live
    fake.json["CharacterDescription"] = [DESCRIPTION]
    fake.image = [ai.AIUnavailable("no image entitlement")]
    character = _post_doodle(client).json()
    assert character["asset_status"] == "original_doodle"
    assert character["avatar_url"] == character["doodle_url"]
    assert character["species"] == "green dinosaur"  # the description still succeeded


def test_live_character_survives_a_total_outage(live):
    client, fake = live
    fake.json["CharacterDescription"] = [ai.AIUnavailable("down")]
    fake.image = [ai.AIUnavailable("down")]
    response = _post_doodle(client)
    assert response.status_code == 201
    assert response.json()["asset_status"] == "original_doodle" and response.json()["name"] == "My guide"


# ---- sessions ----------------------------------------------------------------------


def _start(client, lesson_id="lesson_demo", character_id="char_demo"):
    return client.post("/api/sessions", json={"lesson_id": lesson_id, "character_id": character_id})


def _act(client, session, action, step_id=None, **extra):
    return client.post(f"/api/sessions/{session['id']}/action", json={"step_id": step_id, "action": action, **extra})


def test_session_needs_a_published_lesson_and_a_real_character(client):
    draft = draft_lesson(client)
    assert _start(client, lesson_id=draft["id"]).status_code == 409
    assert _start(client, lesson_id="nope").status_code == 404
    assert _start(client, character_id="nope").status_code == 404
    assert client.get("/api/sessions").json() == []


def test_full_practice_flow_records_exactly_what_happened(client):
    session = _start(client).json()
    assert session["status"] == "active" and session["current_step_index"] == 0
    assert session["results"] == [] and session["current_hints_used"] == 0

    assert _act(client, session, "hint", "s1").json()["current_hints_used"] == 1
    assert _act(client, session, "hint", "s1").json()["current_hints_used"] == 2

    paused = _act(client, session, "pause").json()
    assert paused["status"] == "paused" and paused["current_hints_used"] == 2  # hints kept while paused
    for action in ("hint", "complete", "skip"):
        assert _act(client, session, action, "s1").status_code == 409
    assert _act(client, session, "pause").status_code == 409
    assert _act(client, session, "resume").json()["status"] == "active"
    assert _act(client, session, "resume").status_code == 409

    after_one = _act(client, session, "complete", "s1").json()
    assert after_one["current_step_index"] == 1 and after_one["current_hints_used"] == 0
    assert after_one["results"][0] | {"at": ""} == {
        "step_id": "s1", "status": "completed", "hints_used": 2,
        "adult_confirmed": False, "completion_source": "self_report", "at": "",
    }
    stale = _act(client, session, "complete", "s1")  # double Next
    assert stale.status_code == 409 and "no longer the current step" in stale.json()["detail"]

    after_two = _act(client, session, "skip", "s2").json()
    assert after_two["results"][1]["status"] == "skipped"
    assert after_two["results"][1]["completion_source"] == "skipped"  # never counted as success

    done = _act(client, session, "complete", "s3", adult_confirmed=True).json()
    assert done["status"] == "finished" and done["current_step_index"] == 3
    assert done["results"][2]["adult_confirmed"] is True
    assert done["results"][2]["completion_source"] == "adult_confirmed"
    assert [r["step_id"] for r in done["results"]] == ["s1", "s2", "s3"]

    for action, step in (("complete", "s3"), ("hint", "s3"), ("pause", None), ("resume", None)):
        assert _act(client, session, action, step).status_code == 409
    assert client.get(f"/api/sessions/{session['id']}").json() == done


def test_action_body_cannot_set_state_directly(client):
    session = _start(client).json()
    assert _act(client, session, "complete").status_code == 422  # step_id required
    assert _act(client, session, "teleport", "s1").status_code == 422
    forged = client.post(
        f"/api/sessions/{session['id']}/action",
        json={"step_id": "s1", "action": "complete", "current_step_index": 3, "results": []},
    )
    assert forged.status_code == 422
    assert _act(client, session, "complete", "s3").status_code == 409  # cannot jump ahead
    assert client.get(f"/api/sessions/{session['id']}").json() == session
    assert client.post("/api/sessions/nope/action", json={"step_id": None, "action": "pause"}).status_code == 404


def test_adult_required_step_needs_confirmation_and_cannot_be_skipped(client):
    lesson = published_lesson(client, adult_required=True)
    character = approve_guide(client, _post_doodle(client).json()["id"])
    session = _start(client, lesson["id"], character["id"]).json()
    step = lesson["steps"][0]["id"]
    unconfirmed = _act(client, session, "complete", step)
    assert unconfirmed.status_code == 422 and "grown-up" in unconfirmed.json()["detail"]
    assert _act(client, session, "complete", step, adult_confirmed=False).status_code == 422
    assert _act(client, session, "skip", step).status_code == 409
    assert client.get(f"/api/sessions/{session['id']}").json()["results"] == []
    assert _act(client, session, "pause").json()["status"] == "paused"  # stopping is always allowed
    _act(client, session, "resume")
    confirmed = _act(client, session, "complete", step, adult_confirmed=True).json()
    assert confirmed["results"][0]["completion_source"] == "adult_confirmed"
    # the next step is an ordinary one: adult_confirmed on a hint is ignored, not recorded
    assert _act(client, session, "hint", lesson["steps"][1]["id"], adult_confirmed=True).status_code == 200


def test_simultaneous_double_tap_advances_only_once(client):
    session = _start(client).json()
    with ThreadPoolExecutor(max_workers=6) as pool:
        codes = sorted(r.status_code for r in pool.map(lambda _: _act(client, session, "complete", "s1"), range(6)))
    assert codes == [200, 409, 409, 409, 409, 409]
    saved = client.get(f"/api/sessions/{session['id']}").json()
    assert saved["current_step_index"] == 1 and len(saved["results"]) == 1


def test_sessions_list_newest_first_filter_and_survive_a_restart(make_client):
    client = make_client()
    other = published_lesson(client)
    first = _start(client).json()
    second = _start(client).json()
    third = _start(client, lesson_id=other["id"]).json()
    _act(client, first, "complete", "s1")
    listed = client.get("/api/sessions?lesson_id=lesson_demo").json()
    assert [s["id"] for s in listed] == [second["id"], first["id"]]
    assert len(client.get("/api/sessions").json()) == 3
    assert client.get("/api/sessions?lesson_id=nope").json() == []

    restarted = make_client()  # new app instance, same durable store
    resumed = restarted.get(f"/api/sessions/{first['id']}").json()
    assert resumed["current_step_index"] == 1 and resumed["results"][0]["step_id"] == "s1"
    assert restarted.get(f"/api/sessions/{third['id']}").json()["lesson_id"] == other["id"]


def test_practice_never_changes_the_lesson(client):
    before = client.get("/api/lessons/lesson_demo").json()
    session = _start(client).json()
    for step in ("s1", "s2", "s3"):
        _act(client, session, "complete", step)
    assert client.get("/api/lessons/lesson_demo").json() == before
    assert [l["id"] for l in client.get("/api/lessons").json()] == ["lesson_demo"]  # no second lesson appeared


# ---- narration ---------------------------------------------------------------------


def _narrate(client, kind="instruction", lesson_id="lesson_demo", step_id="s2", character_id="char_demo"):
    return client.post(
        "/api/narration", json={"lesson_id": lesson_id, "step_id": step_id, "character_id": character_id, "kind": kind}
    )


def test_sample_mode_narration_is_exact_text_with_browser_fallback(client):
    assert _narrate(client).json() == {
        "audio_url": None, "text": "Put your yellow notebook in the bag.", "source": "browser",
    }
    assert _narrate(client, kind="hint").json()["text"] == "Look at the yellow notebook."


def test_narration_rejects_anything_but_approved_published_text(client):
    assert _narrate(client, step_id="s9").status_code == 404
    assert _narrate(client, lesson_id="nope").status_code == 404
    assert _narrate(client, character_id="nope").status_code == 404
    assert _narrate(client, kind="story").status_code == 422
    draft = draft_lesson(client)
    assert _narrate(client, lesson_id=draft["id"], step_id="s1").status_code == 409
    free_text = client.post(
        "/api/narration",
        json={"lesson_id": "lesson_demo", "step_id": "s1", "character_id": "char_demo", "kind": "hint", "text": "say this"},
    )
    assert free_text.status_code == 422  # arbitrary text can never reach the speech model


def test_narration_respects_the_parents_audio_setting(live):
    client, fake = live
    fake.json["DetectionResult"] = [{"objects": []}]
    from test_parent import GOOD_STEPS, _model_lesson

    fake.json["DraftLesson"] = [_model_lesson(GOOD_STEPS)]
    lesson = draft_lesson(client, audio_enabled=False)
    client.post(f"/api/lessons/{lesson['id']}/publish", json={"adult_confirmed": True})
    fake.json["CharacterDescription"] = [DESCRIPTION]
    fake.image = [_avatar_png()]
    character = approve_guide(client, _post_doodle(client).json()["id"])
    response = _narrate(client, lesson_id=lesson["id"], step_id="s1", character_id=character["id"])
    assert response.status_code == 409 and "turned off" in response.json()["detail"]
    assert fake.count("speech") == 0


def _live_lesson_and_character(client, fake):
    from test_parent import GOOD_STEPS, _model_lesson

    fake.json["DetectionResult"] = [{"objects": []}]
    fake.json["DraftLesson"] = [_model_lesson(GOOD_STEPS)]
    lesson = draft_lesson(client)
    lesson = client.post(f"/api/lessons/{lesson['id']}/publish", json={"adult_confirmed": True}).json()
    fake.json["CharacterDescription"] = [DESCRIPTION]
    fake.image = [_avatar_png()]
    return lesson, approve_guide(client, _post_doodle(client).json()["id"])


def test_live_narration_is_generated_once_then_served_from_cache(live):
    client, fake = live
    lesson, character = _live_lesson_and_character(client, fake)
    fake.speech = [_wav()]
    first = _narrate(client, lesson_id=lesson["id"], step_id="s1", character_id=character["id"]).json()
    assert first["source"] == "gemini_tts" and first["text"] == "Open your blue school bag."
    assert first["audio_url"].startswith(f"/media/characters/{character['id']}/tts_") and first["audio_url"].endswith(".wav")
    assert fake.calls[-1] == ("speech", "Open your blue school bag.", "Kore")  # exact approved narration

    audio = client.get(first["audio_url"])
    assert audio.headers["content-type"] == "audio/wav"
    with wave.open(io.BytesIO(audio.content)) as wav:
        assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (24000, 1, 2)

    again = _narrate(client, lesson_id=lesson["id"], step_id="s1", character_id=character["id"]).json()
    assert again == first and fake.count("speech") == 1  # Repeat costs nothing

    fake.speech = [_wav()]
    hint = _narrate(client, kind="hint", lesson_id=lesson["id"], step_id="s1", character_id=character["id"]).json()
    assert hint["audio_url"] != first["audio_url"] and hint["text"] == "Look at the blue bag."


def test_live_narration_failure_is_a_labelled_browser_fallback(live):
    client, fake = live
    lesson, character = _live_lesson_and_character(client, fake)
    fake.speech = [ai.AIUnavailable("no TTS entitlement")]
    response = _narrate(client, lesson_id=lesson["id"], step_id="s1", character_id=character["id"])
    assert response.status_code == 200
    assert response.json() == {"audio_url": None, "text": "Open your blue school bag.", "source": "browser"}


def test_uploads_of_other_image_types_work_for_doodles(client):
    for fmt, mime in (("JPEG", "image/jpeg"), ("WEBP", "image/webp")):
        response = client.post("/api/characters", files={"doodle": ("d", image_bytes(fmt), mime)})
        assert response.status_code == 201, fmt
