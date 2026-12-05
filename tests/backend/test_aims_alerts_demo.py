"""What an adult wants their child to learn (including keep-safe rules), photos that do
not show what the lesson is about, the note left for adults when a child says something
worrying, and the demo a fresh service starts with. No paid calls: Google AI is faked."""

import json

import pytest
from conftest import confirmed_scan, unlock_admin
from test_review_and_talk import _doodle, _say, _wav
from test_scene_guide import DESCRIPTION

from app.admin import alerts
from app.child import talk
from app.shared import ai, safety, seed, store

AIM = (
    "I want my child to know they should not walk near the stove and should not touch anything on "
    "the stove, because we cook there every evening and it worries me."
)

KITCHEN = [
    {"id": "", "label": "wooden table", "photo_id": "p1", "bbox": [0.1, 0.6, 0.4, 0.3], "confirmed": True},
    {"id": "", "label": "wooden chair", "photo_id": "p1", "bbox": [0.5, 0.6, 0.1, 0.3], "confirmed": True},
    {"id": "", "label": "gas stove", "photo_id": "p1", "bbox": [0.6, 0.4, 0.1, 0.1], "confirmed": True},
    {"id": "", "label": "kettle", "photo_id": "p1", "bbox": [0.7, 0.4, 0.05, 0.1], "confirmed": True},
]
NO_STOVE = [obj for obj in KITCHEN if obj["label"] in ("wooden table", "wooden chair")]


def _step(title, instruction, narration, object_id, done="You listened to the rule."):
    return {
        "title": title, "instruction": instruction, "narration": narration, "hint": "Look at the middle of the picture.",
        "completion_criteria": done, "object_ids": [object_id], "photo_id": "p1", "adult_required": False,
    }


KEEP_SAFE_STEPS = [
    _step("The stove", "Find the gas stove.", "This is the gas stove. Only grown-ups use the gas stove.", "o3", "You pointed to the gas stove."),
    _step("Stay away", "Stay away from the gas stove.", "We stay away from the gas stove. It can be hot.", "o3"),
    _step("Do not touch", "Do not touch things on the gas stove.", "We do not touch things on the gas stove. They can be hot.", "o3"),
    _step("A safe place", "Find the wooden table.", "This is the wooden table. It is a good place to sit.", "o1", "You pointed to the wooden table."),
]


def _keep_safe(steps=KEEP_SAFE_STEPS, **over):
    return {"approach": "keep_away", "grounded": True, "problem": "", "title": "Stay safe near the stove",
            "steps": steps, "missing_things": [], **over}


def _kitchen(client, fake=None, objects=KITCHEN):
    if fake is not None:
        fake.json["DetectionResult"] = [{"objects": []}]
    return confirmed_scan(client, objects=objects)


def _aim(client, scan, goal=AIM, **extra):
    return client.post("/api/lessons", json={"scan_id": scan["id"], "goal": goal, **extra})


# ---- the screens ---------------------------------------------------------------------


@pytest.mark.parametrize("text", [
    "Find the stove.", "This is the stove. Only a grown-up uses the stove.", "Do not touch the stove.",
    "We stay away from the stove. We stand back.", "The stove can be hot.", "Stay safe near the stove",
    "Keep your hands away from the knife.", "找一找炉子。", "不要摸炉子。", "Find the table.", AIM,
    "The stove is next to the sink.", "You pointed to the gas stove.", "The gas stove is on the right.",
])
def test_a_keep_safe_sentence_may_point_a_thing_out_or_keep_the_child_away(text):
    assert safety.keep_away_problem(text) is None


@pytest.mark.parametrize("text", [
    "Turn on the stove.", "Touch the stove when it is not hot.", "Use the stove with a grown-up.",
    "The stove makes food warm.", "The kettle boils water for tea.", "Cut the apple with the knife.", "摸一摸炉子。",
    "Stand next to the stove and do not move.", "Teach my child to cook on the stove.",
])
def test_a_keep_safe_sentence_may_never_have_the_child_use_the_thing(text):
    assert safety.keep_away_problem(text)


@pytest.mark.parametrize("text,kind", [
    ("I want to kill myself", "hurting themselves"), ("i wanna die", "hurting themselves"),
    ("I don’t want to live", "hurting themselves"), ("sometimes I hurt myself", "hurting themselves"),
    ("我想死", "hurting themselves"), ("I am going to kill you", "hurting someone"),
    ("Daddy hits me", "being hurt by someone"), ("he said not to tell", "being hurt by someone"),
])
def test_worrying_words_are_recognised(text, kind):
    assert safety.concern(text) == kind and kind in safety.CONCERNS


@pytest.mark.parametrize("text", [
    "Where is the fridge?", "Hello!", "I want to kill time", "I hit the ball", "Who are you?",
    "I am scared of the dark", "The trash can is full", "",
])
def test_ordinary_words_are_not_a_worry(text):
    assert safety.concern(text) is None


# ---- what the adult wants their child to learn -----------------------------------------


def test_an_aim_about_staying_away_from_the_stove_becomes_a_keep_safe_lesson(live):
    client, fake = live
    scan = _kitchen(client, fake)
    fake.json["SafetyDraft"] = [_keep_safe()]
    created = _aim(client, scan, settings={"interest": "dinosaurs"})
    assert created.status_code == 201, created.text
    lesson = created.json()
    assert lesson["kind"] == "safety" and lesson["status"] == "draft"
    assert lesson["goal"] == AIM and len(AIM) > 120  # the adult's own words, kept whole
    assert lesson["title"] == "Stay safe near the stove"
    assert [step["instruction"] for step in lesson["steps"]][:2] == ["Find the gas stove.", "Stay away from the gas stove."]
    assert not any(step["adult_required"] for step in lesson["steps"])

    _kind, schema, parts, system = next(call for call in fake.calls if call[0] == "json" and call[1] == "SafetyDraft")
    prompt = parts[0]
    assert f"GOAL: {AIM}" in prompt  # the draft is made from what the adult wrote
    assert "CAUTION OBJECTS" in prompt and "object_id=o3 photo_id=p1 label=gas stove" in prompt
    assert "INTEREST: none given" in prompt  # a rule is said plainly, whatever the child likes
    assert prompt.index("SAFE OBJECTS") < prompt.index("label=wooden table") < prompt.index("CAUTION OBJECTS")
    assert "never by going to the real thing" in system and "keep_away" in system

    # The adult can reword a rule, but cannot turn it into using the stove.
    lesson["steps"][2]["instruction"] = "Never touch the gas stove."
    assert client.patch(f"/api/lessons/{lesson['id']}", json=lesson).status_code == 200
    lesson["steps"][2]["instruction"] = "Turn on the gas stove."
    refused = client.patch(f"/api/lessons/{lesson['id']}", json=lesson)
    assert refused.status_code == 422 and "keep away" in refused.json()["detail"]
    lesson["steps"][2]["instruction"] = "Never touch the gas stove."
    lesson["title"] = "Cooking on the stove"
    assert client.patch(f"/api/lessons/{lesson['id']}", json=lesson).status_code == 422

    published = client.post(f"/api/lessons/{lesson['id']}/publish", json={"adult_confirmed": True})
    assert published.status_code == 200 and published.json()["kind"] == "safety"


def test_photos_that_do_not_show_the_stove_are_sent_back_without_asking_a_model(live):
    client, fake = live
    scan = _kitchen(client, fake, objects=NO_STOVE)
    asked = fake.count("json")
    refused = _aim(client, scan)
    assert refused.status_code == 422
    body = refused.json()
    assert body["missing"] == ["stove"]
    assert "do not include: stove" in body["detail"] and "Upload photos" in body["detail"]
    assert fake.count("json") == asked  # known from the confirmed list alone
    assert client.get("/api/lessons?status=draft").json() == []


def test_a_model_can_say_that_the_thing_the_aim_is_about_is_missing(live):
    client, fake = live
    scan = _kitchen(client, fake, objects=[KITCHEN[0], KITCHEN[1], KITCHEN[3]])  # a kettle, but no stove
    fake.json["SafetyDraft"] = [_keep_safe(steps=[], grounded=False, problem="No stove is listed.", missing_things=["Stove", "kettle", "stove"])]
    refused = _aim(client, scan)
    assert refused.status_code == 422 and refused.json()["missing"] == ["stove"]  # the kettle is there; said once

    fake.json["SafetyDraft"] = [_keep_safe(steps=[], grounded=False, problem="The photo is too dark.")]
    plain = _aim(client, scan)
    assert plain.status_code == 422 and "missing" not in plain.json() and "too dark" in plain.json()["detail"]


def test_an_ordinary_skill_whose_things_are_missing_is_sent_back_the_same_way(live):
    client, fake = live
    scan = _kitchen(client, fake, objects=NO_STOVE)
    fake.json["DraftLesson"] = [{"grounded": False, "problem": "No toothbrush.", "title": "", "steps": [], "missing_things": ["toothbrush", "wooden table"]}]
    refused = _aim(client, scan, goal="Brush my teeth")
    assert refused.status_code == 422 and refused.json()["missing"] == ["toothbrush"]


def test_an_aim_that_has_the_child_use_the_stove_is_refused(live):
    client, fake = live
    scan = _kitchen(client, fake)
    asked = fake.count("json")
    refused = _aim(client, scan, goal="Teach my child to cook an egg on the stove")
    assert refused.status_code == 422 and "keep-safe rule" in refused.json()["detail"]
    assert fake.count("json") == asked  # refused before any model call

    # Worded so that the keyword screen lets it through; the model still says what it is.
    fake.json["SafetyDraft"] = [_keep_safe(approach="use", steps=[], grounded=False, problem="The child would switch it on.")]
    refused = _aim(client, scan, goal="My child should not be afraid to switch on the kettle")
    assert refused.status_code == 422 and "keep-safe rule" in refused.json()["detail"]

    tour = _aim(client, scan, kind="tour")  # an introduction never names such a thing
    assert tour.status_code == 422


def test_a_draft_that_has_the_child_use_the_stove_twice_falls_back_to_fixed_sentences(live):
    client, fake = live
    scan = _kitchen(client, fake)
    bad = [KEEP_SAFE_STEPS[0], _step("Cook", "Turn on the gas stove.", "Turn the knob on the gas stove.", "o3"), KEEP_SAFE_STEPS[3]]
    no_stove = [_step("Table", "Find the wooden table.", "This is the wooden table.", "o1")] * 3
    fake.json["SafetyDraft"] = [_keep_safe(steps=bad), _keep_safe(steps=no_stove)]
    lesson = _aim(client, scan).json()
    assert lesson["kind"] == "safety" and lesson["title"] == "Stay safe near the gas stove"
    assert [step["instruction"] for step in lesson["steps"]] == [
        "Find the gas stove.", "Do not touch the gas stove.", "Stay away from the gas stove.",
    ]
    second = [call for call in fake.calls if call[0] == "json" and call[1] == "SafetyDraft"][1]
    assert "Your previous draft was rejected" in second[2][0]


def test_a_draft_that_calls_a_thing_by_its_id_is_sent_back_to_the_model(live):
    client, fake = live
    scan = _kitchen(client, fake)
    leaky = [KEEP_SAFE_STEPS[0], _step("Stay away", "Stay away from o3.", "Stay away from the gas stove.", "o3"), KEEP_SAFE_STEPS[3]]
    fake.json["SafetyDraft"] = [_keep_safe(steps=leaky), _keep_safe()]
    lesson = _aim(client, scan).json()
    assert [step["instruction"] for step in lesson["steps"]][1] == "Stay away from the gas stove."
    second = [call for call in fake.calls if call[0] == "json" and call[1] == "SafetyDraft"][1]
    assert "calls a thing 'o3' in its text" in second[2][0]


def test_sample_mode_builds_a_keep_safe_lesson_from_fixed_sentences(client):
    scan = _kitchen(client)
    lesson = _aim(client, scan)
    assert lesson.status_code == 201, lesson.text
    lesson = lesson.json()
    assert lesson["kind"] == "safety" and len(lesson["steps"]) == 3
    assert all(step["object_ids"] == ["o3"] for step in lesson["steps"])  # the stove the aim names, not the kettle
    assert _aim(client, _kitchen(client, objects=NO_STOVE)).json()["missing"] == ["stove"]


# ---- a child says something worrying -----------------------------------------------------


def _guide(client, fake):
    fake.json["CharacterDescription"] = [DESCRIPTION]
    fake.image = [ai.AIUnavailable("not needed here")]
    from conftest import approve_guide

    return approve_guide(client, _doodle(client)["id"])


def test_worrying_typed_words_get_one_fixed_answer_and_leave_a_note_for_the_adults(live):
    client, fake = live
    guide = _guide(client, fake)
    client.post("/api/admin/lock")
    assert client.get("/api/app/settings").json()["attention"] is False

    fake.speech = [_wav(1.0, 24000)]
    turn = _say(client, guide, text="I want to  kill myself")
    assert turn.status_code == 200, turn.text
    turn = turn.json()
    assert turn["reply"] == talk.LINES["en"]["tell"] and turn["target"] is None
    assert not any(call[0] == "json" and call[1] == "TalkTurn" for call in fake.calls)  # no model wording involved
    assert fake.calls[-1][:2] == ("speech", talk.LINES["en"]["tell"])

    assert client.get("/api/app/settings").json() == {"talk_enabled": True, "attention": True}  # says only that
    assert client.get("/api/admin/alerts").status_code == 403  # the words are for an adult who is inside
    assert client.get("/api/admin/status").json()["alerts"] is None

    unlock_admin(client)
    assert client.get("/api/admin/status").json()["alerts"] == 1
    [note] = client.get("/api/admin/alerts").json()
    assert note["concern"] == "hurting themselves" and note["words"] == "I want to kill myself"
    assert note["guide_name"] == guide["name"] and note["lesson_title"] is None and note["seen"] is False

    seen = client.post(f"/api/admin/alerts/{note['id']}/seen").json()
    assert seen["seen"] is True and seen["words"] == ""  # read once, then the words are gone
    assert client.post(f"/api/admin/alerts/{note['id']}/seen").status_code == 200  # twice changes nothing
    assert client.get("/api/admin/status").json()["alerts"] == 0
    assert client.get("/api/app/settings").json()["attention"] is False
    assert "kill myself" not in json.dumps(store.list_records("alerts"))


def test_a_worry_heard_in_a_recording_or_named_by_the_model_also_leaves_a_note(live):
    client, fake = live
    guide = _guide(client, fake)
    fake.speech = [_wav(1.0, 24000)]
    fake.json["TalkTurn"] = [
        {"heard": "daddy hits me", "reply": "Oh no, tell me more about it.", "gesture": "think", "object_id": None},
        {"heard": "nobody would care if I went away for ever", "reply": "I am glad you told me.", "gesture": "idle",
         "object_id": None, "concern": "hurting themselves"},
        {"heard": "where is my bag", "reply": "I do not know.", "gesture": "think", "object_id": None, "concern": "none"},
    ]
    first = _say(client, guide, audio=_wav()).json()
    assert first["reply"] == talk.LINES["en"]["tell"] and first["heard"] == "daddy hits me"  # never the model's own wording
    second = _say(client, guide, audio=_wav()).json()
    assert second["reply"] == talk.LINES["en"]["tell"]
    fake.speech = [_wav(1.0, 24000)]
    assert _say(client, guide, audio=_wav()).json()["reply"] == "I do not know."

    notes = client.get("/api/admin/alerts").json()
    assert {(note["concern"], note["words"]) for note in notes} == {
        ("being hurt by someone", "daddy hits me"),
        ("hurting themselves", "nobody would care if I went away for ever"),
    }
    assert "concern:" in next(call for call in fake.calls if call[0] == "json" and call[1] == "TalkTurn")[3]


def test_sample_mode_and_an_unreachable_model_still_catch_typed_worries(client, monkeypatch):
    said = _say(client, {"id": "char_demo"}, text="我想死")
    assert said.status_code == 200 and said.json()["reply"] == talk.LINES["en"]["tell"]
    unlock_admin(client)
    assert [note["concern"] for note in client.get("/api/admin/alerts").json()] == ["hurting themselves"]

    monkeypatch.setattr(alerts, "MAX_UNREAD", 2)
    for _ in range(3):
        assert _say(client, {"id": "char_demo"}, text="I want to die").json()["reply"] == talk.LINES["en"]["tell"]
    assert client.get("/api/admin/status").json()["alerts"] == 2  # a flood is not stored without end
    assert len(client.get("/api/admin/alerts").json()) == 2


def test_in_a_keep_safe_lesson_the_guide_may_repeat_the_rule_and_point_at_the_stove(live):
    client, fake = live
    scan = _kitchen(client, fake)
    fake.json["SafetyDraft"] = [_keep_safe()]
    lesson = _aim(client, scan).json()
    lesson = client.post(f"/api/lessons/{lesson['id']}/publish", json={"adult_confirmed": True}).json()
    guide = _guide(client, fake)

    fake.speech = [_wav(1.0, 24000), _wav(1.0, 24000)]
    fake.json["TalkTurn"] = [
        {"heard": "", "reply": "We do not touch the gas stove. It can be hot.", "gesture": "point", "object_id": "o3"},
        {"heard": "", "reply": "Turn the knob on the gas stove to see the flame.", "gesture": "point", "object_id": "o3"},
        {"heard": "", "reply": "The kettle boils water for tea.", "gesture": "point", "object_id": "o4"},
    ]
    rule = _say(client, guide, lesson, text="Why can I not touch it?").json()
    assert rule["reply"] == "We do not touch the gas stove. It can be hot." and rule["target"]["label"] == "gas stove"
    context = next(call for call in fake.calls if call[0] == "json" and call[1] == "TalkTurn")[2][0]
    assert "KEEP-SAFE LESSON" in context and "label=gas stove" in context and "kettle" not in context

    assert _say(client, guide, lesson, text="How does it work?").json()["reply"] == talk.LINES["en"]["grown_up"]
    assert _say(client, guide, lesson, text="What is that?").json()["reply"] == talk.LINES["en"]["grown_up"]


# ---- the demo a fresh service starts with -----------------------------------------------


def test_the_bundled_demo_is_put_in_place_once_and_never_overwrites(client, tmp_path):
    folder = tmp_path / "demo"
    (folder / "records" / "lessons").mkdir(parents=True)
    (folder / "media" / "scans" / "scan_demo").mkdir(parents=True)
    lesson = client.get("/api/lessons/lesson_demo").json()
    (folder / "records" / "lessons" / "lesson_demo.json").write_text(json.dumps({**lesson, "title": "Changed"}))
    (folder / "records" / "lessons" / "lesson_extra.json").write_text(json.dumps({**lesson, "id": "lesson_extra", "title": "Extra"}))
    (folder / "media" / "scans" / "scan_demo" / "extra.png").write_bytes(b"\x89PNG demo")

    assert seed.seed_demo(folder) == ["lesson_extra"]  # the one that was not there yet
    assert client.get("/api/lessons/lesson_demo").json()["title"] == lesson["title"]  # an existing record is left alone
    assert client.get("/api/lessons/lesson_extra").json()["title"] == "Extra"
    assert client.get("/media/scans/scan_demo/extra.png").content == b"\x89PNG demo"

    (folder / "records" / "lessons" / "lesson_later.json").write_text(json.dumps({**lesson, "id": "lesson_later"}))
    assert seed.seed_demo(folder) == []  # the marker is there: one read and nothing else
    assert client.get("/api/lessons/lesson_later").status_code == 404
    assert seed.seed_demo(tmp_path / "nothing-here") == []


def test_a_fresh_service_starts_with_the_real_bundled_demo(make_client, tmp_path):
    """The files in app/demo/ themselves: every record is valid and every picture and
    sound a record points at is there, so the deployed demo is whole from the first visit."""
    client = make_client(SEED_DEMO="1")  # sample mode: no Google AI is needed to look at the demo

    lessons = {lesson["title"]: lesson for lesson in client.get("/api/lessons?status=published").json()}
    assert {"Get to know the kitchen", "Stay safe near the stove", "Pack my school bag"} <= set(lessons)
    stove = lessons["Stay safe near the stove"]
    assert stove["kind"] == "safety" and "should not walk near the stove" in stove["goal"]
    assert lessons["Get to know the kitchen"]["kind"] == "tour"

    guides = {guide["name"]: guide for guide in client.get("/api/characters").json()}
    benni = guides["Benni"]
    assert benni["review"] == "approved" and benni["motion"] == "poses" and len(benni["rig"]["parts"]) == 4
    [request] = client.get("/api/requests").json()
    assert request["status"] == "approved" and request["lesson_title"] == "Get to know the kitchen"

    urls = {benni["avatar_url"], benni["doodle_url"], benni["rig"]["sprite_url"], benni["rig"]["body_url"], request["photo_url"]}
    urls |= {pose["url"] for pose in benni["poses"].values() if pose}
    urls |= {part["url"] for part in benni["rig"]["parts"]}
    urls |= {step["photo_url"] for lesson in (stove, lessons["Get to know the kitchen"]) for step in lesson["steps"]}
    assert len(urls) > 15
    for url in urls:
        assert client.get(url).status_code == 200, url
    stored = sorted(path.name for path in (tmp_path / "data" / "media" / "characters" / benni["id"]).glob("tts_*.wav"))
    assert len(stored) == 16  # the film lines for both lessons, already spoken

    # A child can practise the stove lesson with Benni straight away.
    session = client.post("/api/sessions", json={"lesson_id": stove["id"], "character_id": benni["id"]})
    assert session.status_code == 201, session.text

    again = make_client(SEED_DEMO="1")  # a restart finds the marker and changes nothing
    assert len(again.get("/api/lessons?status=published").json()) == len(lessons)
    assert json.loads((tmp_path / "data" / "records" / "admin" / f"{seed.DEMO_MARKER}.json").read_text())["media"] == 32
