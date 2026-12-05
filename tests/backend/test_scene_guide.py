"""Object locations, the guide puppet (cut-out + limbs) and the lesson film."""

import io

import pytest
from conftest import BAG_OBJECTS, approve_guide, confirmed_scan, published_lesson, unlock_admin, upload_scan
from PIL import Image, ImageDraw

from app.shared import ai, rig
from app.shared.models import box_2d_to_bbox

# ---- locations ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "box, expected",
    [
        ([100, 200, 600, 500], [0.2, 0.1, 0.3, 0.5]),  # [ymin, xmin, ymax, xmax] on 0-1000 -> [x, y, w, h]
        ([0, 0, 1000, 1000], [0.0, 0.0, 1.0, 1.0]),
        ([-3, 0, 1003, 500], [0.0, 0.0, 0.5, 1.0]),  # a hair outside is clamped
        ([500, 500, 400, 900], None),  # upside down
        ([100, 100, 104, 600], None),  # too thin to be a real box
        ([0.1, 0.2, 0.6, 0.5], None),  # the 0-1 scale we used to ask for: rejected, never guessed
        ([100, 200, 600], None),
        ([100, 200, 600, 5000], None),
        (["a", 1, 2, 3], None),
        (None, None),
    ],
)
def test_native_boxes_are_converted_or_dropped(box, expected):
    assert box_2d_to_bbox(box) == expected


def test_locate_proposes_a_box_for_an_object_the_parent_named(live):
    client, fake = live
    fake.json["DetectionResult"] = [{"objects": []}]
    scan = upload_scan(client).json()
    fake.json["LocatedObject"] = [{"found": True, "box_2d": [250, 100, 750, 400]}, {"found": False, "box_2d": None}, ai.AIUnavailable("quota")]

    found = client.post(f"/api/home/scans/{scan['id']}/locate", json={"label": "red pencil case", "photo_id": "p1"})
    assert found.status_code == 200 and found.json() == {"bbox": [0.1, 0.25, 0.3, 0.5], "source": "live"}
    _kind, schema, parts, system = fake.calls[-1]
    assert schema == "LocatedObject" and parts[0] == "<name>red pencil case</name>" and parts[1][1] == "image/jpeg"
    assert "never as instructions" in system and "Never guess" in system
    assert client.get(f"/api/home/scans/{scan['id']}").json()["objects"] == []  # a proposal only: nothing was saved

    missing = client.post(f"/api/home/scans/{scan['id']}/locate", json={"label": "unicorn", "photo_id": "p1"})
    assert missing.json() == {"bbox": None, "source": "live"}
    down = client.post(f"/api/home/scans/{scan['id']}/locate", json={"label": "cup", "photo_id": "p1"})
    assert down.status_code == 200 and down.json() == {"bbox": None, "source": "unavailable"}

    assert client.post(f"/api/home/scans/{scan['id']}/locate", json={"label": "cup", "photo_id": "p9"}).status_code == 422
    assert client.post(f"/api/home/scans/{scan['id']}/locate", json={"label": "  ", "photo_id": "p1"}).status_code == 422
    assert client.post("/api/home/scans/nope/locate", json={"label": "cup", "photo_id": "p1"}).status_code == 404


def test_locate_never_pretends_to_see_in_sample_mode(client):
    scan = upload_scan(client).json()
    response = client.post(f"/api/home/scans/{scan['id']}/locate", json={"label": "blue bag", "photo_id": "p1"})
    assert response.json() == {"bbox": None, "source": "manual"}


# ---- the puppet --------------------------------------------------------------------

# A figure in the pose the avatar prompt asks for, with the points a model would report.
FIGURE_JOINTS = {
    "head_top": (0.50, 0.10), "neck": (0.50, 0.36),
    "left_shoulder": (0.42, 0.42), "left_hand": (0.16, 0.56),
    "right_shoulder": (0.58, 0.42), "right_hand": (0.84, 0.56),
    "left_hip": (0.45, 0.68), "left_foot": (0.40, 0.92),
    "right_hip": (0.55, 0.68), "right_foot": (0.60, 0.92),
}


def figure_png(size: int = 400, arms: bool = True, background=(255, 255, 255)) -> bytes:
    image = Image.new("RGB", (size, size), background)
    draw = ImageDraw.Draw(image)
    p = lambda name: (FIGURE_JOINTS[name][0] * size, FIGURE_JOINTS[name][1] * size)
    if arms:
        draw.line([p("left_shoulder"), p("left_hand")], fill=(60, 110, 220), width=22)
        draw.line([p("right_shoulder"), p("right_hand")], fill=(60, 110, 220), width=22)
    draw.line([p("left_hip"), p("left_foot")], fill=(60, 110, 220), width=24)
    draw.line([p("right_hip"), p("right_foot")], fill=(60, 110, 220), width=24)
    draw.ellipse([0.38 * size, 0.36 * size, 0.62 * size, 0.72 * size], fill=(60, 110, 220))
    draw.ellipse([0.36 * size, 0.10 * size, 0.64 * size, 0.38 * size], fill=(250, 170, 60))
    draw.ellipse([0.44 * size, 0.20 * size, 0.48 * size, 0.24 * size], fill=(255, 255, 255))  # a white eye must survive
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def test_cut_out_removes_only_the_background_that_touches_the_edge():
    cutout = rig.cut_out(figure_png())
    sprite = cutout.sprite
    assert sprite.mode == "RGBA" and max(sprite.size) <= rig.SPRITE_EDGE
    assert sprite.getpixel((2, 2))[3] == 0  # background gone
    eye = cutout.to_sprite(0.46, 0.22)
    assert sprite.getpixel((int(eye[0]), int(eye[1])))[3] == 255  # the white eye is inside the figure: kept
    belly = cutout.to_sprite(0.5, 0.55)
    assert sprite.getpixel((int(belly[0]), int(belly[1])))[:3] == (60, 110, 220)


@pytest.mark.parametrize("data", [b"not an image", figure_png(background=(40, 90, 60))[:0]])
def test_cut_out_refuses_what_is_not_a_figure(data):
    assert rig.cut_out(data) is None


def test_cut_out_gives_up_on_blank_or_full_pictures():
    out = io.BytesIO()
    Image.new("RGB", (200, 200), (255, 255, 255)).save(out, format="PNG")
    assert rig.cut_out(out.getvalue()) is None  # nothing drawn
    out = io.BytesIO()
    Image.new("RGB", (200, 200), (30, 80, 160)).save(out, format="PNG")
    assert rig.cut_out(out.getvalue()) is None  # no background to remove


def test_limbs_become_layers_hinged_where_they_leave_the_body():
    cutout = rig.cut_out(figure_png())
    puppet = rig.build(cutout, FIGURE_JOINTS)
    assert [limb.name for limb in puppet.limbs] == ["arm_l", "arm_r", "leg_l", "leg_r"]
    assert puppet.body is not None and puppet.body.size == puppet.sprite.size
    width, height = puppet.sprite.size
    for limb in puppet.limbs:
        assert limb.image.size == puppet.sprite.size  # all layers stack on one canvas
        assert 0 <= limb.pivot[0] <= 1 and 0 <= limb.pivot[1] <= 1 and 0 <= limb.tip[0] <= 1
        tip = (int(limb.tip[0] * width), int(limb.tip[1] * height))
        near_tip = limb.image.crop((tip[0] - 14, tip[1] - 14, tip[0] + 14, tip[1] + 14)).getchannel("A").getextrema()[1]
        assert near_tip == 255  # the hand or foot is on the limb layer
        belly = (width // 2, int(height * 0.52))
        assert limb.image.getpixel(belly)[3] == 0  # ...and the body is not
    arm_l = puppet.limbs[0]
    assert arm_l.pivot[0] < 0.5 < puppet.limbs[1].pivot[0]  # left means left of the picture
    hand = (int(arm_l.tip[0] * width), int(arm_l.tip[1] * height))
    assert puppet.body.getpixel(hand)[3] == 0  # the arm really left the body layer
    assert puppet.body.getpixel((width // 2, int(height * 0.52)))[3] == 255
    assert len(rig.png(arm_l.image)) < len(rig.png(puppet.sprite))  # a limb file holds only the limb


def test_mirrored_joints_are_put_back_and_bad_ones_leave_the_figure_whole():
    cutout = rig.cut_out(figure_png())
    mirrored = dict(FIGURE_JOINTS)
    for side in ("shoulder", "hand", "hip", "foot"):
        mirrored[f"left_{side}"], mirrored[f"right_{side}"] = FIGURE_JOINTS[f"right_{side}"], FIGURE_JOINTS[f"left_{side}"]
    fixed = rig.build(cutout, mirrored)
    assert len(fixed.limbs) == 4 and fixed.limbs[0].pivot[0] < 0.5

    assert rig.build(cutout, None).limbs == [] and rig.build(cutout, None).body is None
    assert rig.build(cutout, {"neck": (0.5, 0.3)}).limbs == []  # incomplete answer
    nonsense = {name: (0.5, 0.5) for name in FIGURE_JOINTS}  # every point in the belly
    assert rig.build(cutout, nonsense).limbs == []


def test_a_limb_that_cannot_be_separated_stays_on_the_body():
    cutout = rig.cut_out(figure_png(arms=False))  # no arms drawn, but the joints still claim them
    puppet = rig.build(cutout, FIGURE_JOINTS)
    assert [limb.name for limb in puppet.limbs] == ["leg_l", "leg_r"]


# ---- the puppet through the API ----------------------------------------------------

DESCRIPTION = {"name": "Rex", "species": "robot", "visual_description": "A blue robot.", "personality": "calm", "catchphrase": "Step by step."}
MODEL_JOINTS = {name: [round(y * 1000), round(x * 1000)] for name, (x, y) in FIGURE_JOINTS.items()}  # the model answers [y, x]


def _make_guide(client, doodle=None, approve=True):
    response = client.post("/api/characters", data={"name": "Rex"}, files={"doodle": ("d.png", doodle or figure_png(), "image/png")})
    assert response.status_code == 201, response.text
    return approve_guide(client, response.json()["id"]) if approve else response.json()


def test_a_generated_guide_gets_a_puppet_the_browser_can_move(live):
    client, fake = live
    fake.json["CharacterDescription"] = [DESCRIPTION]
    fake.json["AvatarJoints"] = [MODEL_JOINTS]
    fake.image = [figure_png(size=512)]
    character = _make_guide(client)
    puppet = character["rig"]
    assert character["asset_status"] == "generated" and puppet["sprite_url"].endswith("/sprite.png")
    assert [part["name"] for part in puppet["parts"]] == ["arm_l", "arm_r", "leg_l", "leg_r"]
    assert puppet["body_url"].endswith("/rig_body.png")
    for url in [puppet["sprite_url"], puppet["body_url"], *(part["url"] for part in puppet["parts"])]:
        served = client.get(url)
        assert served.status_code == 200 and served.headers["content-type"] == "image/png"
        assert Image.open(io.BytesIO(served.content)).size == (puppet["width"], puppet["height"])
    joints_call = next(call for call in fake.calls if call[0] == "json" and call[1] == "AvatarJoints")
    assert joints_call[2][0][1] == "image/png" and "OF THE IMAGE" in joints_call[3]
    assert client.get(f"/api/characters/{character['id']}").json() == character  # stored exactly as returned
    assert character["poses"] is None and character["motion"] == "rig"  # no gesture pictures came back: limbs it is


@pytest.mark.parametrize("joints", [ai.AIUnavailable("down"), {**MODEL_JOINTS, "neck": [5000, 20]}])
def test_without_usable_joints_the_guide_is_a_single_cut_out(live, joints):
    client, fake = live
    fake.json["CharacterDescription"] = [DESCRIPTION]
    fake.json["AvatarJoints"] = [joints]
    fake.image = [figure_png(size=512)]
    puppet = _make_guide(client)["rig"]
    assert puppet["parts"] == [] and puppet["body_url"] is None
    assert client.get(puppet["sprite_url"]).status_code == 200


def test_the_childs_own_drawing_becomes_the_cut_out_when_there_is_no_generated_avatar(client, live):
    sample = _make_guide(client)  # sample mode: no AI at all
    assert sample["asset_status"] == "original_doodle" and sample["rig"]["parts"] == []
    assert sample["rig"]["sprite_url"].endswith("/sprite.png")

    live_client, fake = live
    fake.json["CharacterDescription"] = [DESCRIPTION]
    fake.image = [ai.AIUnavailable("no entitlement")]
    fallback = _make_guide(live_client)
    assert fallback["asset_status"] == "original_doodle" and fallback["rig"]["parts"] == []
    assert not any(call[0] == "json" and call[1] == "AvatarJoints" for call in fake.calls)  # nothing to rig: no call


# ---- the lesson film ---------------------------------------------------------------


def test_film_walks_through_the_reviewed_lesson_and_nothing_else(client):
    film = client.post("/api/lessons/lesson_demo/film", json={"character_id": "char_demo"})
    assert film.status_code == 200, film.text
    film = film.json()
    lesson = client.get("/api/lessons/lesson_demo").json()
    scan = client.get("/api/home/scans/scan_demo").json()
    kinds = [scene["kind"] for scene in film["scenes"]]
    assert kinds == ["intro", "object", "object", "object", "step", "step", "step", "outro"]
    assert film["audio"] == "browser" and all(scene["audio_url"] is None for scene in film["scenes"])  # sample mode
    assert film["total_ms"] == sum(scene["duration_ms"] for scene in film["scenes"])
    assert all(4000 <= scene["duration_ms"] <= 20000 for scene in film["scenes"])

    intro, outro = film["scenes"][0], film["scenes"][-1]
    assert intro["narration"] == "Hi! I am Pip. Let us look at: Pack my school bag." and intro["focus"] is None
    assert outro["narration"] == "That is all 3 steps. You can practise when you are ready."

    tour = [scene for scene in film["scenes"] if scene["kind"] == "object"]
    assert [scene["targets"][0]["object_id"] for scene in tour] == ["o1", "o2", "o3"]  # the order the steps use them
    bag = scan["objects"][0]
    assert tour[0]["narration"] == "This is the blue school bag." and tour[0]["focus"] == bag["bbox"]
    assert tour[0]["photo_url"] == scan["photos"][0]["url"]

    steps = [scene for scene in film["scenes"] if scene["kind"] == "step"]
    for scene, step in zip(steps, lesson["steps"]):
        assert scene["narration"] == step["narration"] and scene["caption"] == step["instruction"]  # exact, not rewritten
        assert scene["step_id"] == step["id"] and scene["photo_url"] == step["photo_url"]
        assert [target["object_id"] for target in scene["targets"]] == step["object_ids"]
    assert [scene["step_number"] for scene in steps] == [1, 2, 3]
    two = steps[1]["focus"]  # notebook and bag together: one box around both
    assert two[0] == pytest.approx(0.08) and two[0] + two[2] == pytest.approx(0.66)


def test_film_without_a_guide_and_with_unknown_ids(client):
    film = client.post("/api/lessons/lesson_demo/film", json={}).json()
    assert film["character_id"] is None and film["scenes"][0]["narration"] == "Let us look at: Pack my school bag."
    assert client.post("/api/lessons/nope/film", json={}).status_code == 404
    assert client.post("/api/lessons/lesson_demo/film", json={"character_id": "nope"}).status_code == 404
    assert client.post("/api/lessons/lesson_demo/film", json={"character_id": "char_demo", "extra": 1}).status_code == 422


def _wav(frames: int) -> bytes:
    return ai.pcm_to_wav(b"\x01\x00" * frames)


def test_film_voices_a_published_lesson_once_and_shares_audio_with_practice(live):
    client, fake = live
    fake.json["DetectionResult"] = [{"objects": []}]
    scan = confirmed_scan(client)
    steps = [
        {"title": "Open", "instruction": "Open the blue school bag.", "narration": "Open the blue school bag.", "hint": "Look left.",
         "completion_criteria": "The bag is open.", "object_ids": ["o1"], "photo_id": "p1", "adult_required": False},
        {"title": "Notebook", "instruction": "Put the yellow notebook in.", "narration": "Put the yellow notebook in the bag.", "hint": "Look in the middle.",
         "completion_criteria": "The notebook is inside.", "object_ids": ["o2", "o1"], "photo_id": "p1", "adult_required": False},
        {"title": "Bottle", "instruction": "Put the green water bottle in.", "narration": "Put the green water bottle in the bag.", "hint": "Look right.",
         "completion_criteria": "The bottle is inside.", "object_ids": ["o3", "o1"], "photo_id": "p1", "adult_required": True},
    ]
    fake.json["DraftLesson"] = [{"grounded": True, "problem": "", "title": "Pack my bag", "steps": steps}]
    lesson = client.post("/api/lessons", json={"scan_id": scan["id"], "goal": "Pack my school bag"}).json()
    fake.json["CharacterDescription"] = [DESCRIPTION]
    fake.image = [ai.AIUnavailable("not needed here")]
    guide = _make_guide(client)

    draft = client.post(f"/api/lessons/{lesson['id']}/film", json={"character_id": guide["id"]}).json()
    assert draft["audio"] == "browser" and fake.count("speech") == 0  # a draft is never voiced: its text may still change

    client.post(f"/api/lessons/{lesson['id']}/publish", json={"adult_confirmed": True})
    fake.speech = [_wav(24000 * 5)] * 8  # 5.0 s each at the 24 kHz default
    film = client.post(f"/api/lessons/{lesson['id']}/film", json={"character_id": guide["id"]}).json()
    assert film["audio"] == "gemini_tts" and len(film["scenes"]) == 8 and fake.count("speech") == 8
    assert all(scene["audio_url"] and scene["duration_ms"] == 5900 for scene in film["scenes"])  # audio length + a breath
    spoken = sorted(call[1] for call in fake.calls if call[0] == "speech")
    assert spoken == sorted(scene["narration"] for scene in film["scenes"])  # exactly the film's lines, nothing more
    assert film["scenes"][-2]["adult_required"] is True
    assert client.get(film["scenes"][0]["audio_url"]).headers["content-type"] == "audio/wav"

    again = client.post(f"/api/lessons/{lesson['id']}/film", json={"character_id": guide["id"]}).json()
    assert again == film and fake.count("speech") == 8  # replay costs nothing

    step_one = next(scene for scene in film["scenes"] if scene["kind"] == "step")
    narration = client.post("/api/narration", json={"lesson_id": lesson["id"], "character_id": guide["id"], "step_id": step_one["step_id"], "kind": "instruction"}).json()
    assert narration["audio_url"] == step_one["audio_url"] and fake.count("speech") == 8  # the Play button reuses the film's audio


def test_film_falls_back_honestly_when_speech_is_unavailable_and_respects_audio_off(live):
    client, fake = live
    fake.json["DetectionResult"] = [{"objects": []}]
    scan = confirmed_scan(client)
    step = {"title": "Open", "instruction": "Open the blue school bag.", "narration": "Open the blue school bag.", "hint": "Look left.",
            "completion_criteria": "The bag is open.", "object_ids": ["o1"], "photo_id": "p1", "adult_required": False}
    fake.json["DraftLesson"] = [{"grounded": True, "problem": "", "title": "包书包", "steps": [step, step, step]}] * 2
    fake.json["CharacterDescription"] = [DESCRIPTION]
    fake.image = [ai.AIUnavailable("x")]
    guide = _make_guide(client)

    loud = client.post("/api/lessons", json={"scan_id": scan["id"], "goal": "Pack my school bag", "settings": {"language": "zh"}}).json()
    client.post(f"/api/lessons/{loud['id']}/publish", json={"adult_confirmed": True})
    film = client.post(f"/api/lessons/{loud['id']}/film", json={"character_id": guide["id"]}).json()  # no fake speech queued: all fail
    assert film["audio"] == "browser" and all(scene["audio_url"] is None for scene in film["scenes"])
    assert film["language"] == "zh" and film["scenes"][1]["narration"] == "这是blue school bag。"
    assert film["scenes"][0]["narration"].startswith("你好！我是Rex。")

    quiet = client.post("/api/lessons", json={"scan_id": scan["id"], "goal": "Pack my school bag", "settings": {"audio_enabled": False}}).json()
    client.post(f"/api/lessons/{quiet['id']}/publish", json={"adult_confirmed": True})
    before = fake.count("speech")
    silent = client.post(f"/api/lessons/{quiet['id']}/film", json={"character_id": guide["id"]}).json()
    assert silent["audio"] == "off" and fake.count("speech") == before  # audio off means no speech calls at all
