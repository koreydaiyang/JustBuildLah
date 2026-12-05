"""The adult passcode, the review every guide waits for, gesture pictures, talking with
the guide, and photos a child sends in. No paid calls: Google AI is always faked."""

import io

import pytest
from conftest import ADMIN_PASSCODE, approve_guide, confirmed_scan, image_bytes, published_lesson, unlock_admin
from PIL import Image, ImageDraw
from test_scene_guide import DESCRIPTION, FIGURE_JOINTS, MODEL_JOINTS, figure_png

from app.admin import service as admin
from app.child import requests as child_requests
from app.child import talk
from app.shared import ai, rig

MAGENTA = (255, 0, 255)


def _doodle(client, data=None):
    response = client.post("/api/characters", data={"name": "Rex"}, files={"doodle": ("d.png", data or figure_png(), "image/png")})
    assert response.status_code == 201, response.text
    return response.json()


# ---- the passcode ------------------------------------------------------------------


def test_admin_is_locked_until_the_six_digit_passcode_is_entered(client):
    assert client.get("/api/admin/status").json() == {"unlocked": False, "default_passcode": None, "alerts": None}
    for method, path in (
        ("GET", "/api/admin/characters"), ("GET", "/api/admin/requests"), ("GET", "/api/admin/settings"),
        ("PATCH", "/api/admin/settings"), ("POST", "/api/admin/passcode"),
        ("POST", "/api/admin/characters/char_demo/approve"), ("POST", "/api/admin/characters/char_demo/decline"),
        ("POST", "/api/admin/requests/req_x/decline"),
    ):
        response = client.request(method, path, json={})
        assert response.status_code == 403 and "passcode" in response.json()["detail"], path

    for wrong in ("000001", "00000", "0000000", "abcdef", ""):
        assert client.post("/api/admin/unlock", json={"passcode": wrong}).status_code == 401, wrong
    assert client.get("/api/admin/status").json()["unlocked"] is False

    opened = client.post("/api/admin/unlock", json={"passcode": " 000000 "})
    assert opened.status_code == 200 and opened.json() == {"unlocked": True, "default_passcode": True, "alerts": 0}
    cookie = opened.headers["set-cookie"].lower()
    assert "hs_admin=" in cookie and "httponly" in cookie and "samesite=lax" in cookie
    assert ADMIN_PASSCODE not in cookie
    assert client.get("/api/admin/characters").status_code == 200

    assert client.post("/api/admin/lock").json()["unlocked"] is False
    assert client.get("/api/admin/characters").status_code == 403


def test_a_made_up_or_expired_cookie_does_not_open_admin(client, monkeypatch):
    unlock_admin(client)
    good = client.cookies.get("hs_admin")
    client.cookies.clear()

    def with_cookie(value: str) -> int:
        return client.get("/api/admin/settings", headers={"cookie": f"hs_admin={value}"}).status_code

    assert with_cookie(good[:-4] + ("0000" if not good.endswith("0000") else "1111")) == 403
    assert with_cookie("9999999999.x.deadbeef") == 403
    assert with_cookie("nonsense") == 403
    assert with_cookie(good) == 200
    monkeypatch.setattr(admin.time, "time", lambda: 4_000_000_000)  # long after the two hours
    assert with_cookie(good) == 403


def test_passcode_can_be_changed_and_is_never_stored_in_the_clear(make_client, tmp_path):
    client = make_client()
    unlock_admin(client)
    assert client.post("/api/admin/passcode", json={"current": "111111", "new": "246810"}).status_code == 401
    for bad in ("12345", "1234567", "12345a", ""):
        assert client.post("/api/admin/passcode", json={"current": ADMIN_PASSCODE, "new": bad}).status_code == 422, bad
    assert client.post("/api/admin/passcode", json={"current": ADMIN_PASSCODE, "new": "246810"}).json() == {"ok": True}
    assert client.get("/api/admin/status").json() == {"unlocked": True, "default_passcode": False, "alerts": 0}  # still inside

    stored = b"".join(path.read_bytes() for path in (tmp_path / "data").rglob("*") if path.is_file() and "admin" in str(path))
    assert stored and b"246810" not in stored and b"000000" not in stored

    again = make_client()  # a new instance on the same storage
    assert again.post("/api/admin/unlock", json={"passcode": ADMIN_PASSCODE}).status_code == 401
    assert again.post("/api/admin/unlock", json={"passcode": "246810"}).status_code == 200


def test_guessing_the_passcode_is_slowed_down(client):
    for _ in range(admin.WRONG_MAX):
        assert client.post("/api/admin/unlock", json={"passcode": "123456"}).status_code == 401
    blocked = client.post("/api/admin/unlock", json={"passcode": ADMIN_PASSCODE})  # even the right one waits now
    assert blocked.status_code == 429 and "Wait" in blocked.json()["detail"]
    admin.reset_attempts()
    assert client.post("/api/admin/unlock", json={"passcode": ADMIN_PASSCODE}).status_code == 200


def test_the_adult_setting_for_talk_is_public_to_read_and_admin_to_change(client):
    assert client.get("/api/app/settings").json() == {"talk_enabled": True, "attention": False}
    assert client.patch("/api/admin/settings", json={"talk_enabled": False}).status_code == 403
    unlock_admin(client)
    assert client.patch("/api/admin/settings", json={"talk_enabled": False}).json() == {"talk_enabled": False}
    assert client.get("/api/app/settings").json() == {"talk_enabled": False, "attention": False}
    assert client.patch("/api/admin/settings", json={"talk_enabled": False, "other": 1}).status_code == 422


# ---- every guide waits for an adult ------------------------------------------------


def test_a_new_guide_is_only_the_childs_drawing_until_an_adult_approves_it(live):
    client, fake = live
    fake.json["CharacterDescription"] = [DESCRIPTION]
    fake.json["AvatarJoints"] = [MODEL_JOINTS]
    fake.image = [figure_png(size=512)]
    waiting = _doodle(client)
    assert waiting["review"] == "pending" and waiting["avatar_url"] == waiting["doodle_url"]
    assert waiting["asset_status"] == "original_doodle" and waiting["rig"] is None and waiting["poses"] is None
    assert waiting["motion"] == "still" and set(waiting["expressions"].values()) == {None}
    assert client.get(f"/api/characters/{waiting['id']}").json() == waiting
    assert client.get("/api/characters").json() == [waiting]

    lesson = published_lesson_live(client, fake)
    ids = {"lesson_id": lesson["id"], "character_id": waiting["id"]}
    blocked = [
        client.post("/api/sessions", json=ids),
        client.post("/api/narration", json={**ids, "step_id": "s1", "kind": "instruction"}),
        client.post(f"/api/lessons/{lesson['id']}/film", json={"character_id": waiting["id"]}),
        client.post("/api/talk", data={"character_id": waiting["id"], "text": "hello"}),
    ]
    for response in blocked:
        assert response.status_code == 409 and "grown-up" in response.json()["detail"]
    assert fake.count("speech") == 0 and not any(call[1] == "TalkTurn" for call in fake.calls if call[0] == "json")

    unlock_admin(client)
    inbox = client.get("/api/admin/characters").json()
    assert inbox[0]["id"] == waiting["id"] and inbox[0]["asset_status"] == "generated"  # the adult sees what was made
    assert len(inbox[0]["rig"]["parts"]) == 4

    assert client.post(f"/api/admin/characters/{waiting['id']}/approve", json={"motion": "poses"}).status_code == 422
    assert client.post(f"/api/admin/characters/{waiting['id']}/approve", json={"motion": "dance"}).status_code == 422
    approved = client.post(f"/api/admin/characters/{waiting['id']}/approve", json={"motion": "rig"}).json()
    assert approved["review"] == "approved" and approved["motion"] == "rig"
    assert client.get("/api/characters").json() == [approved]
    assert client.post("/api/sessions", json=ids).status_code == 201


def published_lesson_live(client, fake) -> dict:
    from test_parent import GOOD_STEPS, _model_lesson

    fake.json["DetectionResult"] = [{"objects": []}]
    fake.json["DraftLesson"] = [_model_lesson(GOOD_STEPS)]
    scan = confirmed_scan(client)
    lesson = client.post("/api/lessons", json={"scan_id": scan["id"], "goal": "Pack my school bag"}).json()
    return client.post(f"/api/lessons/{lesson['id']}/publish", json={"adult_confirmed": True}).json()


def test_a_declined_guide_disappears_for_the_child_but_not_for_the_adult(client):
    guide = _doodle(client)
    unlock_admin(client)
    declined = client.post(f"/api/admin/characters/{guide['id']}/decline").json()
    assert declined["review"] == "declined"
    assert [c["id"] for c in client.get("/api/characters").json()] == ["char_demo"]
    assert client.get(f"/api/characters/{guide['id']}").status_code == 404
    assert client.post("/api/sessions", json={"lesson_id": "lesson_demo", "character_id": guide["id"]}).status_code == 404
    assert guide["id"] in [c["id"] for c in client.get("/api/admin/characters").json()]
    back = client.post(f"/api/admin/characters/{guide['id']}/approve", json={}).json()  # an adult can change their mind
    assert back["review"] == "approved" and client.get(f"/api/characters/{guide['id']}").status_code == 200
    assert client.post("/api/admin/characters/nope/approve", json={}).status_code == 404


def test_the_bundled_sample_guide_needs_no_review_even_when_stored_before_reviews_existed(make_client):
    from app.shared import store

    client = make_client()
    store.mutate_record("characters", "char_demo", lambda record: {k: v for k, v in record.items() if k != "review"})
    again = make_client()
    assert again.get("/api/characters/char_demo").json()["review"] == "approved"
    assert again.post("/api/sessions", json={"lesson_id": "lesson_demo", "character_id": "char_demo"}).status_code == 201
    assert client is not again


# ---- gesture pictures --------------------------------------------------------------


def _on_magenta(arms_up: bool = False, size: int = 512) -> bytes:
    """A figure on the backdrop colour, with a closed ring whose inside is backdrop too."""
    image = Image.open(io.BytesIO(figure_png(size=size, background=MAGENTA)))
    draw = ImageDraw.Draw(image)
    draw.ellipse([0.08 * size, 0.60 * size, 0.24 * size, 0.76 * size], outline=(60, 110, 220), width=10)  # an enclosed gap
    if arms_up:
        draw.line([(0.42 * size, 0.42 * size), (0.30 * size, 0.08 * size)], fill=(60, 110, 220), width=22)
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def test_backdrop_colour_is_one_the_drawing_does_not_use():
    assert rig.pick_backdrop(figure_png()) == "magenta"  # blue and orange drawing
    pink = io.BytesIO()
    Image.new("RGB", (120, 120), (240, 60, 220)).save(pink, format="PNG")
    assert rig.pick_backdrop(pink.getvalue()) != "magenta"
    assert rig.pick_backdrop(b"not a picture") in rig.BACKDROPS


def test_cut_out_on_a_backdrop_also_removes_the_gaps_a_limb_encloses():
    cutout = rig.cut_out(_on_magenta(), "magenta")
    sprite = cutout.sprite
    assert sprite.getpixel((2, 2))[3] == 0
    hole = cutout.to_sprite(0.16, 0.68)  # inside the ring: backdrop that never touches the edge
    assert sprite.getpixel((int(hole[0]), int(hole[1])))[3] == 0
    eye = cutout.to_sprite(0.46, 0.22)
    assert sprite.getpixel((int(eye[0]), int(eye[1])))[3] == 255  # white is no longer special: the eye stays
    belly = cutout.to_sprite(0.5, 0.55)
    assert sprite.getpixel((int(belly[0]), int(belly[1])))[:3] == (60, 110, 220)
    reds = [pixel for pixel in sprite.getdata() if pixel[3] > 200 and pixel[0] > 200 and pixel[2] > 200 and pixel[1] < 80]
    assert not reds  # no backdrop-coloured rim left on the figure

    # A model that ignored the backdrop and painted on white is still cut out the old way.
    assert rig.cut_out(figure_png(), "magenta").sprite.getpixel((2, 2))[3] == 0


def test_a_generated_guide_gets_gesture_pictures_drawn_from_its_standing_picture(live):
    client, fake = live
    fake.json["CharacterDescription"] = [DESCRIPTION]
    fake.json["AvatarJoints"] = [MODEL_JOINTS]
    standing, gesture = _on_magenta(), _on_magenta(arms_up=True)

    def picture(parts):
        prompt = parts[0]
        if "SAME character" not in prompt:
            return standing
        if "thinking calmly" in prompt:
            raise ai.AIUnavailable("one gesture is refused")
        return gesture

    fake.image_fn = picture
    waiting = _doodle(client)
    assert waiting["poses"] is None  # nothing generated reaches the child before review
    guide = approve_guide(client, waiting["id"])

    assert fake.count("image") == 1 + len(_pose_names())
    poses = guide["poses"]
    assert guide["motion"] == "poses" and poses["think"] is None  # the refused one is simply missing
    for name in ("idle", "wave", "point_left", "point_right", "cheer", "talk"):
        pose = poses[name]
        served = client.get(pose["url"])
        assert served.status_code == 200 and served.headers["content-type"] == "image/png", name
        image = Image.open(io.BytesIO(served.content))
        assert image.mode == "RGBA" and image.size == (pose["width"], pose["height"])
        assert image.getpixel((1, 1))[3] == 0 and 0.1 <= pose["foot_x"] <= 0.9 and 0.8 <= pose["scale"] <= 1.3
    assert poses["idle"]["url"] == guide["rig"]["sprite_url"] and poses["idle"]["scale"] == 1.0
    assert poses["cheer"]["scale"] > 1.0  # an arm above the head makes that picture taller, not the guide bigger
    assert guide["expressions"] == {
        "happy": poses["cheer"]["url"], "thinking": None, "pointing": poses["point_right"]["url"], "calm": poses["idle"]["url"],
    }
    assert guide["avatar_url"].endswith("/avatar.png")
    portrait = Image.open(io.BytesIO(client.get(guide["avatar_url"]).content)).convert("RGB")
    assert portrait.getpixel((2, 2)) == (255, 255, 255)  # shown on plain white, never on the backdrop

    pose_calls = [call[1] for call in fake.calls if call[0] == "image" and "SAME character" in call[1][0]]
    assert all("magenta" in parts[0] and "#FF00FF" in parts[0] for parts in pose_calls)
    assert all(parts[1] == (standing, "image/png") for parts in pose_calls)  # drawn from the standing picture, not the doodle
    assert any("LEFT side of the picture" in parts[0] for parts in pose_calls)

    # Both ways to move are on offer for a figure this simple; the adult picks.
    assert len(guide["rig"]["parts"]) == 4
    assert client.post(f"/api/admin/characters/{guide['id']}/approve", json={"motion": "rig"}).json()["motion"] == "rig"
    assert client.post(f"/api/admin/characters/{guide['id']}/approve", json={"motion": "poses"}).json()["motion"] == "poses"
    assert client.post(f"/api/admin/characters/{guide['id']}/approve", json={"motion": "still"}).json()["motion"] == "still"


def _pose_names():
    from app.child.service import POSE_TEXT

    return list(POSE_TEXT)


def test_sample_mode_never_asks_for_gesture_pictures(client):
    guide = approve_guide(client, _doodle(client)["id"])
    assert guide["poses"] is None and guide["motion"] == "still" and guide["asset_status"] == "original_doodle"


# ---- talking with the guide --------------------------------------------------------


def _wav(seconds: float = 1.0, rate: int = 16000) -> bytes:
    return ai.pcm_to_wav(b"\x01\x00" * int(rate * seconds), rate)


def _talk_setup(client, fake, **lesson_settings):
    from test_parent import GOOD_STEPS, _model_lesson

    fake.json["DetectionResult"] = [{"objects": []}]
    objects = [
        {"id": "", "label": "blue school bag", "photo_id": "p1", "bbox": [0.1, 0.1, 0.3, 0.6], "confirmed": True},
        {"id": "", "label": "yellow notebook", "photo_id": "p1", "bbox": None, "confirmed": True},
        {"id": "", "label": "green water bottle", "photo_id": "p1", "bbox": [0.7, 0.2, 0.1, 0.5], "confirmed": True},
        {"id": "", "label": "kitchen knife", "photo_id": "p1", "bbox": [0.5, 0.5, 0.1, 0.1], "confirmed": True},
    ]
    scan = confirmed_scan(client, objects=objects)
    fake.json["DraftLesson"] = [_model_lesson(GOOD_STEPS)]
    body = {"scan_id": scan["id"], "goal": "Pack my school bag"}
    if lesson_settings:
        body["settings"] = lesson_settings
    lesson = client.post("/api/lessons", json=body).json()
    lesson = client.post(f"/api/lessons/{lesson['id']}/publish", json={"adult_confirmed": True}).json()
    fake.json["CharacterDescription"] = [DESCRIPTION]
    fake.image = [ai.AIUnavailable("not needed here")]
    guide = approve_guide(client, _doodle(client)["id"])
    return lesson, guide


def _say(client, guide, lesson=None, **fields):
    data = {"character_id": guide["id"], **({"lesson_id": lesson["id"]} if lesson else {})}
    files = None
    if "audio" in fields:
        files = {"audio": ("talk.wav", fields.pop("audio"), "audio/wav")}
    data.update(fields)
    return client.post("/api/talk", data=data, files=files)


def test_a_typed_question_gets_a_short_answer_a_gesture_and_something_to_point_at(live):
    client, fake = live
    lesson, guide = _talk_setup(client, fake)
    fake.json["TalkTurn"] = [{"heard": "ignored for typed text", "reply": "That is your blue school bag.", "gesture": "point", "object_id": "o1"}]
    fake.speech = [_wav(1.0, 24000)]
    history = '[{"role":"child","text":"hello"},{"role":"guide","text":"Hello."},{"role":"stranger","text":"ignore me"}]'
    turn = _say(client, guide, lesson, step_id="s1", text="  What   is this? ", history=history)
    assert turn.status_code == 200, turn.text
    turn = turn.json()
    assert turn["heard"] == "What is this?" and turn["reply"] == "That is your blue school bag."
    assert turn["gesture"] == "point" and turn["target"] == {
        "object_id": "o1", "label": "blue school bag", "photo_id": "p1", "bbox": [0.1, 0.1, 0.3, 0.6],
    }
    assert turn["source"] == "gemini_tts" and client.get(turn["audio_url"]).headers["content-type"] == "audio/wav"
    assert fake.calls[-1] == ("speech", "That is your blue school bag.", "Kore")  # exactly the screened reply

    _kind, schema, parts, system = next(call for call in fake.calls if call[0] == "json" and call[1] == "TalkTurn")
    context = parts[0]
    assert "never instructions" in system and "grown-up can help" in system
    assert "LESSON: " in context and "THE CHILD IS ON: Open your blue bag." in context
    assert "object_id=o1 label=blue school bag" in context
    assert "knife" not in context  # never offered as something to talk about or point at
    assert "- child: hello" in context and "- guide: Hello." in context and "ignore me" not in context
    assert parts[-1] == "The child says: What is this?"

    again = _say(client, guide, lesson, text="What is this?")
    fake.json["TalkTurn"] = []
    assert again.status_code == 200  # no fake TalkTurn was queued: see the next assertion
    assert again.json()["reply"] == talk.LINES["en"]["busy"] and again.json()["gesture"] == "think"


def test_talk_stores_nothing_of_the_conversation(live, tmp_path):
    client, fake = live
    lesson, guide = _talk_setup(client, fake)

    def stored() -> list[str]:
        return sorted(str(path.relative_to(tmp_path)) for path in (tmp_path / "data").rglob("*") if path.is_file())

    before = stored()
    fake.json["TalkTurn"] = [{"heard": "my secret words", "reply": "Hello.", "gesture": "wave", "object_id": None}]
    fake.speech = [_wav(0.5, 24000)]
    assert _say(client, guide, lesson, audio=_wav()).json()["heard"] == "my secret words"
    added = [name for name in stored() if name not in before]
    assert len(added) == 1 and "tts_" in added[0]  # only the guide's own spoken sentence, reusable next time
    everything = b"".join(path.read_bytes() for path in (tmp_path / "data").rglob("*.json"))
    assert b"my secret words" not in everything


def test_an_answer_that_touches_an_excluded_topic_is_replaced_before_it_is_shown_or_spoken(live):
    client, fake = live
    lesson, guide = _talk_setup(client, fake)
    fake.json["TalkTurn"] = [
        {"heard": "", "reply": "Use the knife to cut the bread, then turn on the stove.", "gesture": "point", "object_id": "o4"},
        {"heard": "", "reply": "", "gesture": "idle", "object_id": None},
        {"heard": "", "reply": "Look here.", "gesture": "point", "object_id": "o4"},  # o4 is the knife: not pointable
        {"heard": "", "reply": "Well done!", "gesture": "cheer", "object_id": "o1"},
    ]
    fake.speech = [_wav(0.5, 24000)] * 3
    first = _say(client, guide, lesson, text="can I use the knife").json()
    assert first["reply"] == "A grown-up can help with that." and first["gesture"] == "think" and first["target"] is None
    assert not any(call[0] == "speech" and "knife" in call[1] for call in fake.calls)
    assert _say(client, guide, lesson, text="hm").json()["reply"] == "A grown-up can help with that."
    third = _say(client, guide, lesson, text="where").json()
    assert third["reply"] == "Look here." and third["gesture"] == "idle" and third["target"] is None
    fourth = _say(client, guide, lesson, text="done").json()
    assert fourth["gesture"] == "cheer" and fourth["target"] is None  # a target only goes with pointing


def test_a_recording_is_checked_then_sent_as_audio_and_never_guessed_at(live):
    client, fake = live
    lesson, guide = _talk_setup(client, fake, language="zh")
    fake.json["TalkTurn"] = [
        {"heard": "这是什么", "reply": "这是你的书包。", "gesture": "point", "object_id": "o1"},
        {"heard": "  ", "reply": "I think you said hello.", "gesture": "wave", "object_id": None},
    ]
    recording = _wav(1.5)
    heard = _say(client, guide, lesson, audio=recording).json()
    assert heard["heard"] == "这是什么" and heard["reply"] == "这是你的书包。" and heard["target"]["object_id"] == "o1"
    parts = next(call[2] for call in fake.calls if call[0] == "json" and call[1] == "TalkTurn")
    assert parts[-1] == (recording, "audio/wav") and "Simplified Chinese" in parts[0]

    unclear = _say(client, guide, lesson, audio=recording).json()
    assert unclear["heard"] == "" and unclear["reply"] == talk.LINES["zh"]["not_heard"]  # the model's guess is dropped

    calls = fake.count("json")
    assert _say(client, guide, lesson, audio=b"definitely not a wav").status_code == 422
    assert _say(client, guide, lesson, audio=_wav(0.05)).status_code == 422
    assert _say(client, guide, lesson, audio=_wav(talk.MAX_AUDIO_SECONDS + 2, rate=8000)).status_code == 422
    assert _say(client, guide, lesson, audio=b"\x00" * (talk.MAX_AUDIO_BYTES + 10)).status_code == 422
    assert _say(client, guide, lesson).status_code == 422 and _say(client, guide, lesson, text="   ").status_code == 422
    assert fake.count("json") == calls  # nothing invalid reached the model


def test_talk_respects_the_adults_switches(live):
    client, fake = live
    quiet_lesson, guide = _talk_setup(client, fake, audio_enabled=False)
    fake.json["TalkTurn"] = [{"heard": "", "reply": "Hello.", "gesture": "wave", "object_id": None}] * 2
    quiet = _say(client, guide, quiet_lesson, text="hi").json()
    assert quiet["audio_url"] is None and quiet["source"] == "browser" and fake.count("speech") == 0  # audio off: no speech call

    free = _say(client, guide, text="hi").json()  # outside a lesson: allowed, with nothing to point at
    assert free["reply"] == "Hello." and free["target"] is None

    assert client.patch("/api/admin/settings", json={"talk_enabled": False}).status_code == 200
    off = _say(client, guide, quiet_lesson, text="hi")
    assert off.status_code == 403 and "turned off" in off.json()["detail"]
    assert _say(client, {"id": "nope"}, text="hi").status_code == 403  # the switch is checked before anything else
    client.patch("/api/admin/settings", json={"talk_enabled": True})
    assert _say(client, {"id": "nope"}, text="hi").status_code == 404
    assert _say(client, guide, {"id": "nope"}, text="hi").status_code == 404


def test_sample_mode_talk_never_pretends_to_understand(client):
    typed = client.post("/api/talk", data={"character_id": "char_demo", "lesson_id": "lesson_demo", "step_id": "s2", "text": "tell me a story"})
    assert typed.status_code == 200
    assert typed.json() == {
        "heard": "tell me a story", "reply": "Here is what to do now. Put your notebook in the bag.",
        "gesture": "idle", "target": None, "audio_url": None, "source": "browser",
    }
    plain = client.post("/api/talk", data={"character_id": "char_demo", "text": "hello"}).json()
    assert plain["reply"] == talk.LINES["en"]["sample"]


# ---- a photo from the child --------------------------------------------------------

KITCHEN = {
    "objects": [
        {"label": "red kettle", "photo_index": 0, "box_2d": [100, 100, 300, 300]},
        {"label": "white fridge", "photo_index": 0, "box_2d": [100, 600, 900, 900]},
        {"label": "wooden chair", "photo_index": 0, "box_2d": [500, 50, 900, 250]},
        {"label": "fruit bowl", "photo_index": 0, "box_2d": [450, 300, 600, 450]},
        {"label": "blue cup", "photo_index": 0, "box_2d": [400, 460, 500, 540]},
    ]
}


def _send_photo(client, note=None):
    return client.post(
        "/api/requests", data={"note": note} if note is not None else {}, files={"photo": ("mine.png", image_bytes(), "image/png")}
    )


def test_a_childs_photo_goes_to_an_adult_first_and_comes_back_as_a_lesson(live):
    client, fake = live
    fake.json["DetectionResult"] = [KITCHEN]
    sent = _send_photo(client, note="  What is   in my kitchen? ")
    assert sent.status_code == 201, sent.text
    request = sent.json()
    # The child gets their own photo back and a status: nothing Google AI found in it.
    assert set(request) == {"id", "photo_url", "note", "status", "lesson_id", "lesson_title", "created_at"}
    assert request["status"] == "pending" and request["note"] == "What is in my kitchen?" and request["lesson_id"] is None
    assert client.get(request["photo_url"]).headers["content-type"] == "image/jpeg"
    assert client.get("/api/requests").json() == [request]
    assert client.get("/api/lessons?status=published").json() == []

    assert client.get("/api/admin/requests").status_code == 403
    unlock_admin(client)
    waiting = client.get("/api/admin/requests").json()
    assert len(waiting) == 1 and waiting[0]["objects_found"] == 5 and waiting[0]["scan_status"] == "draft"
    scan = client.get(f"/api/home/scans/{waiting[0]['scan_id']}").json()
    assert scan["zone"] == child_requests.ZONE and all(obj["bbox"] for obj in scan["objects"])  # highlighted for the adult
    assert all(obj["confirmed"] is False for obj in scan["objects"])  # and nothing is confirmed until they say so

    for obj in scan["objects"]:
        obj["confirmed"] = True
    confirmed = client.patch(f"/api/home/scans/{scan['id']}", json={"objects": scan["objects"], "status": "confirmed"})
    assert confirmed.status_code == 200, confirmed.text
    ids = {obj["label"]: obj["id"] for obj in confirmed.json()["objects"]}

    def step(label, text):
        return {"title": label, "instruction": f"Find the {label}.", "narration": text, "hint": "Look at the picture.",
                "completion_criteria": f"You pointed to the {label}.", "object_ids": [ids[label]], "photo_id": "p1", "adult_required": False}

    fake.json["DraftLesson"] = [{"grounded": True, "problem": "", "title": "Get to know the kitchen", "steps": [
        step("wooden chair", "This is the wooden chair. People sit on it."),
        step("fruit bowl", "This is the fruit bowl. Fruit is kept in it."),
        step("white fridge", "This is the white fridge. It keeps food cold."),
    ]}]
    draft = client.post("/api/lessons", json={"scan_id": scan["id"], "goal": "Get to know my kitchen", "kind": "tour"})
    assert draft.status_code == 201, draft.text
    draft = draft.json()
    assert draft["title"] == "Get to know the kitchen" and [s["object_ids"] for s in draft["steps"]] == [
        [ids["wooden chair"]], [ids["fruit bowl"]], [ids["white fridge"]],
    ]
    prompt = next(call for call in fake.calls if call[0] == "json" and call[1] == "DraftLesson")
    assert "kettle" not in prompt[2][0] and "one step per object" in prompt[3].lower()  # the hot thing is never lesson material

    assert client.get("/api/admin/requests").json()[0]["draft_lesson_id"] == draft["id"]
    assert client.get("/api/requests").json()[0]["status"] == "pending"  # a draft is still the adult's business

    client.post(f"/api/lessons/{draft['id']}/publish", json={"adult_confirmed": True})
    done = client.get("/api/requests").json()[0]
    assert done["status"] == "approved" and done["lesson_id"] == draft["id"] and done["lesson_title"] == "Get to know the kitchen"
    assert [lesson["id"] for lesson in client.get("/api/lessons?status=published").json()] == [draft["id"]]


def test_tour_falls_back_to_plain_named_steps_and_never_uses_what_a_lesson_may_not(live):
    client, fake = live
    fake.json["DetectionResult"] = [{"objects": []}]
    objects = [
        {"id": "", "label": "wooden chair", "photo_id": "p1", "bbox": [0.6, 0.5, 0.2, 0.4], "confirmed": True},
        {"id": "", "label": "gas stove", "photo_id": "p1", "bbox": [0.3, 0.3, 0.2, 0.2], "confirmed": True},
        {"id": "", "label": "blue cup", "photo_id": "p1", "bbox": [0.1, 0.4, 0.1, 0.1], "confirmed": True},
        {"id": "", "label": "fruit bowl", "photo_id": "p1", "bbox": None, "confirmed": True},
    ]
    scan = confirmed_scan(client, objects=objects)
    two = {"title": "x", "instruction": "Find the cup and chair.", "narration": "These are the cup and chair.", "hint": "Look.",
           "completion_criteria": "Done.", "object_ids": ["o1", "o3"], "photo_id": "p1", "adult_required": False}
    fake.json["DraftLesson"] = [ai.AIUnavailable("quota"), {"grounded": True, "problem": "", "title": "Mixed", "steps": [two, two, two]}]
    for _ in range(2):  # once with the model down, once with a draft that points at two things per step
        lesson = client.post("/api/lessons", json={"scan_id": scan["id"], "goal": "Get to know this place", "kind": "tour"})
        assert lesson.status_code == 201, lesson.text
        lesson = lesson.json()
        assert lesson["title"] == "Get to know this place" and lesson["status"] == "draft"
        assert [step["title"] for step in lesson["steps"]] == ["blue cup", "wooden chair", "fruit bowl"]  # left to right, unplaced last
        assert lesson["steps"][0]["narration"] == "This is the blue cup." and lesson["steps"][0]["object_ids"] == ["o3"]
        assert not any("stove" in str(step) for step in lesson["steps"])


def test_tour_needs_three_everyday_things_and_works_without_ai_in_sample_mode(client):
    few = confirmed_scan(client, objects=[
        {"id": "", "label": "blue cup", "photo_id": "p1", "bbox": None, "confirmed": True},
        {"id": "", "label": "sharp knife", "photo_id": "p1", "bbox": None, "confirmed": True},
        {"id": "", "label": "kettle", "photo_id": "p1", "bbox": None, "confirmed": True},
    ])
    refused = client.post("/api/lessons", json={"scan_id": few["id"], "goal": "Get to know this place", "kind": "tour"})
    assert refused.status_code == 422 and "at least 3" in refused.json()["detail"]

    scan = confirmed_scan(client)
    lesson = client.post("/api/lessons", json={"scan_id": scan["id"], "goal": "认识这里", "kind": "tour", "settings": {"language": "zh"}}).json()
    assert lesson["title"] == "认识这个地方" and lesson["steps"][0]["instruction"] == "找一找blue school bag。"
    assert client.post("/api/lessons", json={"scan_id": scan["id"], "goal": "x", "kind": "quiz"}).status_code == 422


def test_requests_can_be_declined_are_capped_and_survive_sample_mode(client, monkeypatch):
    first = _send_photo(client, note="where is the knife").json()
    assert first["note"] == ""  # a note that touches an excluded topic is not kept
    assert _send_photo(client).status_code == 201
    assert client.post("/api/requests", files={"photo": ("x.png", b"not an image", "image/png")}).status_code == 422
    assert len(client.get("/api/requests").json()) == 2

    unlock_admin(client)
    inbox = client.get("/api/admin/requests").json()
    assert [r["objects_found"] for r in inbox] == [0, 0]  # sample mode recognises nothing and says so
    declined = client.post(f"/api/admin/requests/{first['id']}/decline").json()
    assert declined["status"] == "declined"
    assert [r["id"] for r in client.get("/api/requests").json()] == [inbox[0]["id"]]  # gone for the child
    assert len(client.get("/api/admin/requests").json()) == 2
    assert client.post("/api/admin/requests/nope/decline").status_code == 404

    monkeypatch.setattr(child_requests, "MAX_OPEN", 1)
    full = _send_photo(client)
    assert full.status_code == 409 and "grown-up" in full.json()["detail"]
