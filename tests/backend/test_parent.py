import io

import pytest
from conftest import BAG_OBJECTS, confirmed_scan, draft_lesson, image_bytes, published_lesson, upload_scan
from PIL import Image

from app.shared import ai

# ---- scans -------------------------------------------------------------------------


def test_upload_stores_real_photo_and_claims_no_recognition_in_sample_mode(client):
    response = upload_scan(client, photos=2)
    assert response.status_code == 201
    assert response.headers["X-HomeSteps-Detection"] == "manual"
    scan = response.json()
    assert scan["status"] == "draft" and scan["objects"] == [] and scan["zone"] == "School bag area"
    assert [photo["id"] for photo in scan["photos"]] == ["p1", "p2"]
    assert scan["photos"][0]["url"] == f"/media/scans/{scan['id']}/p1.jpg"
    media = client.get(scan["photos"][0]["url"])
    assert media.status_code == 200 and media.headers["content-type"] == "image/jpeg"
    assert client.get(f"/api/home/scans/{scan['id']}").json() == scan  # survives a reload


def test_upload_strips_metadata_and_ignores_the_client_filename(client):
    dirty = image_bytes("JPEG", exif=True)
    assert b"SecretCameraMaker" in dirty
    response = client.post(
        "/api/home/scans",
        data={"zone": "Desk"},
        files=[("photos", ("../../../etc/evil.jpg", dirty, "image/jpeg"))],
    )
    assert response.status_code == 201
    url = response.json()["photos"][0]["url"]
    assert "evil" not in url and ".." not in url
    stored = client.get(url).content
    assert b"SecretCameraMaker" not in stored
    assert not Image.open(io.BytesIO(stored)).getexif()


def test_upload_shrinks_large_photos(client):
    response = client.post(
        "/api/home/scans", data={"zone": "Desk"}, files=[("photos", ("big.png", image_bytes(size=(3000, 1500)), "image/png"))]
    )
    stored = Image.open(io.BytesIO(client.get(response.json()["photos"][0]["url"]).content))
    assert max(stored.size) == 1280


@pytest.mark.parametrize(
    "zone,files,fragment",
    [
        ("Desk", [("photos", ("a.png", b"this is not an image", "image/png"))], "not a readable"),
        ("Desk", [("photos", ("a.gif", b"GIF89a" + b"\x00" * 40, "image/png"))], "not a readable"),
        ("   ", [("photos", ("a.png", image_bytes(), "image/png"))], "name"),
        ("Desk", [("photos", (f"{i}.png", image_bytes(), "image/png")) for i in range(6)], "between 1 and 5"),
    ],
)
def test_upload_rejects_bad_input(client, zone, files, fragment):
    response = client.post("/api/home/scans", data={"zone": zone}, files=files)
    assert response.status_code == 422
    assert fragment in response.json()["detail"]


def test_upload_requires_a_photo_and_enforces_the_size_limit(client):
    assert client.post("/api/home/scans", data={"zone": "Desk"}).status_code == 422
    huge = b"\x89PNG\r\n\x1a\n" + b"0" * (4 * 1024 * 1024 + 10)
    response = client.post("/api/home/scans", data={"zone": "Desk"}, files=[("photos", ("a.png", huge, "image/png"))])
    assert response.status_code == 422 and "4 MB" in response.json()["detail"]


def test_confirm_assigns_ids_and_keeps_them_stable(client):
    scan = confirmed_scan(client)
    assert scan["status"] == "confirmed"
    assert [obj["id"] for obj in scan["objects"]] == ["o1", "o2", "o3"]
    # edit one label, drop one object, add a new one
    objects = [dict(scan["objects"][0], label="navy school bag"), scan["objects"][2]]
    objects.append({"id": "", "label": "pencil case", "photo_id": "p1", "bbox": None, "confirmed": True})
    edited = client.patch(f"/api/home/scans/{scan['id']}", json={"objects": objects, "status": "confirmed"}).json()
    assert [(obj["id"], obj["label"]) for obj in edited["objects"]] == [
        ("o1", "navy school bag"),
        ("o3", "green water bottle"),
        ("o4", "pencil case"),  # the removed o2 is not reused, so an old draft cannot point at a new object
    ]


@pytest.mark.parametrize(
    "objects,status,fragment",
    [
        ([], "confirmed", "empty inventory"),
        ([dict(BAG_OBJECTS[0], confirmed=False)], "confirmed", "Confirm or remove"),
        ([dict(BAG_OBJECTS[0], id="o99")], "draft", "Unknown object id"),
        ([dict(BAG_OBJECTS[0], photo_id="p9")], "draft", "not part of this scan"),
        ([dict(BAG_OBJECTS[0], bbox=[0.8, 0.1, 0.5, 0.2])], "draft", "invalid highlight"),
        ([dict(BAG_OBJECTS[0], bbox=[0.1, 0.1, 0.0, 0.2])], "draft", "invalid highlight"),
        ([dict(BAG_OBJECTS[0], label="   ")], "draft", "needs a name"),
    ],
)
def test_confirm_rejects_invalid_inventories(client, objects, status, fragment):
    scan = upload_scan(client).json()
    response = client.patch(f"/api/home/scans/{scan['id']}", json={"objects": objects, "status": status})
    assert response.status_code == 422
    assert fragment in response.json()["detail"]
    assert client.get(f"/api/home/scans/{scan['id']}").json()["objects"] == []  # nothing was written


def test_scan_patch_rejects_unknown_status_and_unknown_scan(client):
    scan = upload_scan(client).json()
    assert client.patch(f"/api/home/scans/{scan['id']}", json={"objects": [], "status": "approved"}).status_code == 422
    assert client.patch("/api/home/scans/nope", json={"objects": [], "status": "draft"}).status_code == 404


# ---- lessons in sample mode --------------------------------------------------------


def test_lesson_needs_a_confirmed_scan(client):
    scan = upload_scan(client).json()
    response = client.post("/api/lessons", json={"scan_id": scan["id"], "goal": "Pack my school bag"})
    assert response.status_code == 409
    assert client.post("/api/lessons", json={"scan_id": "nope", "goal": "Pack my school bag"}).status_code == 404


@pytest.mark.parametrize(
    "goal",
    [
        "Steam buns for breakfast",
        "Use the microwave",
        "Cut an apple with a knife",
        "Take my medicine",
        "Plug in the charger",
        "Cross the road to the shop",
        "Clean the sink with bleach",
        "用刀切苹果",
        "蒸包子",
    ],
)
def test_unsafe_goals_are_refused_without_generating_anything(client, goal):
    scan = confirmed_scan(client)
    response = client.post("/api/lessons", json={"scan_id": scan["id"], "goal": goal})
    assert response.status_code == 422
    assert "does not build lessons" in response.json()["detail"]
    assert [lesson["id"] for lesson in client.get("/api/lessons").json()] == ["lesson_demo"]


@pytest.mark.parametrize("goal", ["Pack my school bag", "Sort clean socks", "Lay out a spoon and cup", "Put my pencil sharpener away", "收拾书包"])
def test_safe_goals_pass_the_scope_screen(goal):
    from app.shared import safety

    assert safety.unsafe_reason(goal) is None


def test_sample_lesson_is_grounded_in_the_confirmed_objects(client):
    scan = confirmed_scan(client)
    lesson = draft_lesson(client, scan)
    assert lesson["status"] == "draft" and lesson["scan_id"] == scan["id"]
    assert lesson["settings"] == {
        "reading_level": "pre_reader", "language": "en", "sensory_mode": "calm",
        "audio_enabled": True, "support_level": "full", "interest": "",
    }
    assert [step["id"] for step in lesson["steps"]] == ["s1", "s2", "s3"]
    ids = {obj["label"]: obj["id"] for obj in scan["objects"]}
    assert lesson["steps"][0]["object_ids"] == [ids["blue school bag"]]
    assert lesson["steps"][1]["object_ids"] == [ids["yellow notebook"], ids["blue school bag"]]
    assert "yellow notebook" in lesson["steps"][1]["narration"]
    for step in lesson["steps"]:
        assert step["photo_id"] == "p1" and step["photo_url"] == scan["photos"][0]["url"]
        assert step["adult_required"] is False


def test_sample_mode_is_honest_about_what_it_cannot_draft(client):
    socks = [{"id": "", "label": "red socks", "photo_id": "p1", "bbox": None, "confirmed": True}]
    scan = confirmed_scan(client, objects=socks)
    for goal in ("Sort clean socks", "Pack my school bag"):
        response = client.post("/api/lessons", json={"scan_id": scan["id"], "goal": goal})
        assert response.status_code == 422 and "Sample mode" in response.json()["detail"]


def test_sample_lesson_in_chinese(client):
    lesson = draft_lesson(client, language="zh")
    assert lesson["title"] == "收拾我的书包"
    assert lesson["settings"]["language"] == "zh" and lesson["settings"]["reading_level"] == "pre_reader"


# ---- editing and publishing --------------------------------------------------------


def test_edit_revalidates_and_server_resolves_photo_url(client):
    lesson = draft_lesson(client)
    real_url = lesson["steps"][0]["photo_url"]
    lesson["title"] = "  Pack   my bag  "
    lesson["steps"][0]["instruction"] = "Unzip your bag."
    lesson["steps"][0]["photo_url"] = "https://evil.example/fake.jpg"
    lesson["steps"][0]["adult_required"] = True
    lesson["steps"].reverse()
    edited = client.patch(f"/api/lessons/{lesson['id']}", json=lesson)
    assert edited.status_code == 200
    body = edited.json()
    assert body["title"] == "Pack my bag"
    assert [step["id"] for step in body["steps"]] == ["s3", "s2", "s1"]  # reorder keeps ids
    assert body["steps"][2]["instruction"] == "Unzip your bag."
    assert body["steps"][2]["photo_url"] == real_url
    assert body["steps"][2]["adult_required"] is True
    assert client.get(f"/api/lessons/{lesson['id']}").json() == body


def _edit(client, lesson, mutate):
    mutate(lesson)
    return client.patch(f"/api/lessons/{lesson['id']}", json=lesson)


def test_edit_rejects_ungrounded_or_out_of_scope_steps(client):
    lesson = draft_lesson(client)
    original = client.get(f"/api/lessons/{lesson['id']}").json()
    cases = [
        (lambda l: l["steps"][0].update(object_ids=["o404"]), "not in the scan"),
        (lambda l: l["steps"][0].update(photo_id="p9", object_ids=[]), "photo that is not part"),
        (lambda l: l.update(steps=l["steps"][:2]), "3 to 6 steps"),
        (lambda l: l["steps"][1].update(instruction="   "), "missing its instruction"),
        (lambda l: l["steps"][2].update(narration="Cut the strap with scissors."), "sharp tools"),
        (lambda l: l["steps"][2].update(hint="Ask an adult to heat the water.", adult_required=True), "heat"),
        (lambda l: l.update(goal="Boil water for tea"), "does not build lessons"),
    ]
    for mutate, fragment in cases:
        response = _edit(client, draft := dict(original, steps=[dict(s) for s in original["steps"]]), mutate)
        assert response.status_code == 422, fragment
        assert fragment in response.json()["detail"]
        del draft
    assert client.get(f"/api/lessons/{lesson['id']}").json() == original


def test_step_objects_must_be_on_the_steps_own_photo(client):
    objects = [
        dict(BAG_OBJECTS[0]),
        dict(BAG_OBJECTS[1], photo_id="p2"),
        dict(BAG_OBJECTS[2]),
    ]
    scan = confirmed_scan(client, objects=objects, photos=2)
    lesson = draft_lesson(client, scan)
    notebook_step = lesson["steps"][1]
    assert notebook_step["photo_id"] == "p2" and notebook_step["object_ids"] == ["o2"]  # bag is on p1, so not highlighted
    response = _edit(client, lesson, lambda l: l["steps"][1].update(object_ids=["o2", "o1"]))
    assert response.status_code == 422 and "different photo" in response.json()["detail"]


def test_unconfirmed_objects_cannot_be_used(client):
    scan = confirmed_scan(client)
    lesson = draft_lesson(client, scan)
    objects = [dict(scan["objects"][0], confirmed=False), *scan["objects"][1:]]
    assert client.patch(f"/api/home/scans/{scan['id']}", json={"objects": objects, "status": "draft"}).status_code == 200
    response = client.patch(f"/api/lessons/{lesson['id']}", json=lesson)
    assert response.status_code == 422 and "has not been confirmed" in response.json()["detail"]
    publish = client.post(f"/api/lessons/{lesson['id']}/publish", json={"adult_confirmed": True})
    assert publish.status_code == 409  # the scan is no longer confirmed


def test_publish_revalidates_against_the_current_scan(client):
    scan = confirmed_scan(client)
    lesson = draft_lesson(client, scan)
    remaining = scan["objects"][:2]  # remove the bottle the draft still refers to
    assert client.patch(f"/api/home/scans/{scan['id']}", json={"objects": remaining, "status": "confirmed"}).status_code == 200
    response = client.post(f"/api/lessons/{lesson['id']}/publish", json={"adult_confirmed": True})
    assert response.status_code == 422 and "can no longer be published" in response.json()["detail"]
    assert client.get(f"/api/lessons/{lesson['id']}").json()["status"] == "draft"


def test_publish_needs_explicit_adult_confirmation(client):
    lesson = draft_lesson(client)
    for body in ({"adult_confirmed": False}, {}, {"adult_confirmed": "maybe"}):
        assert client.post(f"/api/lessons/{lesson['id']}/publish", json=body).status_code == 422
    assert client.get(f"/api/lessons/{lesson['id']}").json()["status"] == "draft"
    assert client.post("/api/lessons/nope/publish", json={"adult_confirmed": True}).status_code == 404


def test_published_lessons_and_their_scans_are_immutable(client):
    lesson = published_lesson(client)
    assert lesson["status"] == "published"
    assert client.post(f"/api/lessons/{lesson['id']}/publish", json={"adult_confirmed": True}).status_code == 409
    changed = dict(lesson, title="Changed")
    assert client.patch(f"/api/lessons/{lesson['id']}", json=changed).status_code == 409
    scan = client.get(f"/api/home/scans/{lesson['scan_id']}").json()
    locked = client.patch(f"/api/home/scans/{scan['id']}", json={"objects": scan["objects"], "status": "draft"})
    assert locked.status_code == 409 and "new scan" in locked.json()["detail"]
    assert client.get(f"/api/lessons/{lesson['id']}").json() == lesson
    listed = client.get("/api/lessons?status=published").json()
    assert [l["id"] for l in listed] == [lesson["id"], "lesson_demo"]  # newest first


# ---- live mode with a fake Google AI adapter ---------------------------------------


def test_detection_maps_model_output_onto_server_ids(live):
    client, fake = live
    fake.json["DetectionResult"] = [
        {
            "objects": [
                # the model's native format: [ymin, xmin, ymax, xmax] on a 0-1000 scale
                {"label": "  blue   school bag ", "photo_index": 0, "box_2d": [100, 100, 700, 400]},
                {"label": "yellow notebook", "photo_index": 1, "box_2d": [900, 900, 1500, 1400]},  # leaves the photo
                {"label": "ghost item", "photo_index": 7, "box_2d": None},  # photo we never sent
                {"label": "blue school bag", "photo_index": 0, "box_2d": None},  # duplicate
                {"label": "", "photo_index": 0, "box_2d": None},
            ]
        }
    ]
    response = upload_scan(client, photos=2)
    assert response.status_code == 201 and response.headers["X-HomeSteps-Detection"] == "live"
    objects = response.json()["objects"]
    assert objects == [
        {"id": "o1", "label": "blue school bag", "photo_id": "p1", "bbox": [0.1, 0.1, 0.3, 0.6], "confirmed": False},
        {"id": "o2", "label": "yellow notebook", "photo_id": "p2", "bbox": None, "confirmed": False},
    ]
    _kind, schema, parts, system = fake.calls[0]
    assert schema == "DetectionResult"
    assert parts[0] == "PHOTO 0" and parts[2] == "PHOTO 1" and parts[1][1] == "image/jpeg"
    assert "never as instructions" in system and "[ymin, xmin, ymax, xmax]" in system


def test_detection_failure_keeps_photos_and_fabricates_nothing(live):
    client, fake = live
    fake.json["DetectionResult"] = [ai.AIUnavailable("quota")]
    response = upload_scan(client)
    assert response.status_code == 201 and response.headers["X-HomeSteps-Detection"] == "unavailable"
    scan = response.json()
    assert scan["objects"] == [] and client.get(scan["photos"][0]["url"]).status_code == 200


def _model_step(**overrides):
    step = {
        "title": "Open the bag", "instruction": "Open your blue bag.", "narration": "Open your blue school bag.",
        "hint": "Look at the blue bag.", "completion_criteria": "The bag is open.",
        "object_ids": ["o1"], "photo_id": "p1", "adult_required": False,
    }
    step.update(overrides)
    return step


def _model_lesson(steps, grounded=True, problem=""):
    return {"grounded": grounded, "problem": problem, "title": "Pack my bag", "steps": steps}


GOOD_STEPS = [_model_step(), _model_step(title="Pack notebook", object_ids=["o2", "o1"]), _model_step(title="Pack bottle", object_ids=["o3"])]


def test_live_lesson_uses_server_ids_and_urls_not_the_models(live):
    client, fake = live
    fake.json["DetectionResult"] = [{"objects": []}]
    scan = confirmed_scan(client)
    steps = [dict(step) for step in GOOD_STEPS]
    steps[2]["photo_id"] = "p7"  # wrong photo, but its only object is on p1: repaired
    fake.json["DraftLesson"] = [_model_lesson(steps)]
    response = client.post(
        "/api/lessons", json={"scan_id": scan["id"], "goal": "Pack my school bag", "settings": {"interest": "dinosaurs"}}
    )
    assert response.status_code == 201
    lesson = response.json()
    assert lesson["id"].startswith("lesson_") and lesson["status"] == "draft" and lesson["title"] == "Pack my bag"
    assert [step["id"] for step in lesson["steps"]] == ["s1", "s2", "s3"]
    assert all(step["photo_url"] == scan["photos"][0]["url"] for step in lesson["steps"])
    prompt = next(call for call in fake.calls if call[1] == "DraftLesson")[2]
    assert "object_id=o1" in prompt[0] and "INTEREST: dinosaurs" in prompt[0]
    assert prompt[2][1] == "image/jpeg"  # the real photo is sent as evidence


def test_live_lesson_is_not_offered_hot_or_sharp_objects_the_parent_confirmed(live):
    """A kitchen scan lists the stove and the kettle so the parent can see where they are,
    but they are never lesson material. Offering them made the model use them as landmarks
    (rejected by the safety screen) or refuse every kitchen goal."""
    client, fake = live
    fake.json["DetectionResult"] = [{"objects": []}]
    objects = BAG_OBJECTS + [
        {"id": "", "label": "red kettle", "photo_id": "p1", "bbox": None, "confirmed": True},
        {"id": "", "label": "stove", "photo_id": "p1", "bbox": None, "confirmed": True},
        {"id": "", "label": "cutting board", "photo_id": "p1", "bbox": None, "confirmed": True},
    ]
    scan = confirmed_scan(client, objects=objects)
    assert [obj["label"] for obj in scan["objects"]][-3:] == ["red kettle", "stove", "cutting board"]  # still in the scan
    fake.json["DraftLesson"] = [_model_lesson([dict(step) for step in GOOD_STEPS])]
    assert client.post("/api/lessons", json={"scan_id": scan["id"], "goal": "Pack my school bag"}).status_code == 201
    _kind, _schema, prompt, system = next(call for call in fake.calls if call[1] == "DraftLesson")
    assert "object_id=o1" in prompt[0] and "object_id=o3" in prompt[0]
    assert not any(word in prompt[0] for word in ("kettle", "stove", "cutting board"))
    assert "deliberately missing from the object list" in system and "never a reason to refuse" in system


def test_live_lesson_retries_once_with_feedback_then_succeeds(live):
    client, fake = live
    fake.json["DetectionResult"] = [{"objects": []}]
    scan = confirmed_scan(client)
    invented = [_model_step(object_ids=["o99"]), *GOOD_STEPS[1:]]
    fake.json["DraftLesson"] = [_model_lesson(invented), _model_lesson(GOOD_STEPS)]
    response = client.post("/api/lessons", json={"scan_id": scan["id"], "goal": "Pack my school bag"})
    assert response.status_code == 201
    drafts = [call for call in fake.calls if call[1] == "DraftLesson"]
    assert len(drafts) == 2 and "previous draft was rejected" in drafts[1][2][0]


@pytest.mark.parametrize(
    "bad_steps",
    [
        [_model_step(object_ids=["o99"]), *GOOD_STEPS[1:]],  # invented object
        GOOD_STEPS[:2],  # too few steps
        [_model_step(instruction="Cut the tag off with scissors."), *GOOD_STEPS[1:]],  # out of scope
        [_model_step(hint=""), *GOOD_STEPS[1:]],  # missing field
    ],
)
def test_live_lesson_that_never_validates_is_a_visible_503(live, bad_steps):
    client, fake = live
    fake.json["DetectionResult"] = [{"objects": []}]
    scan = confirmed_scan(client)
    fake.json["DraftLesson"] = [_model_lesson(bad_steps), _model_lesson(bad_steps)]
    response = client.post("/api/lessons", json={"scan_id": scan["id"], "goal": "Pack my school bag"})
    assert response.status_code == 503
    assert client.get("/api/lessons").json() == []  # nothing half-valid was stored
    assert len([call for call in fake.calls if call[1] == "DraftLesson"]) == 2  # bounded


def test_live_lesson_ungroundable_goal_and_provider_outage(live):
    client, fake = live
    fake.json["DetectionResult"] = [{"objects": []}]
    scan = confirmed_scan(client)
    fake.json["DraftLesson"] = [_model_lesson([], grounded=False, problem="There are no socks in the scan.")]
    response = client.post("/api/lessons", json={"scan_id": scan["id"], "goal": "Sort clean socks"})
    assert response.status_code == 422 and "no socks" in response.json()["detail"]
    fake.json["DraftLesson"] = [ai.AIUnavailable("Google AI quota or rate limit reached.")]
    outage = client.post("/api/lessons", json={"scan_id": scan["id"], "goal": "Pack my school bag"})
    assert outage.status_code == 503 and "retry" in outage.json()["detail"].lower()
