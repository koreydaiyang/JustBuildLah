"""Canonical records (Shared Integration Contract v2.0, section 3) plus request bodies
and the internal schemas used for Google AI structured output."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def valid_bbox(box: object) -> bool:
    """Normalized [x, y, w, h], top-left origin, positive size, inside the image."""
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        return False
    try:
        x, y, w, h = (float(v) for v in box)
    except (TypeError, ValueError):
        return False
    if not all(math.isfinite(v) for v in (x, y, w, h)):
        return False
    eps = 1e-6
    return x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= 1 + eps and y + h <= 1 + eps


def box_2d_to_bbox(box: object) -> list[float] | None:
    """Gemini's native location format is [ymin, xmin, ymax, xmax] on a 0-1000 scale.
    Convert it to the contract's normalized [x, y, w, h]; anything malformed, empty or
    outside the photo becomes None (no highlight) rather than a guessed box."""
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        return None
    try:
        ymin, xmin, ymax, xmax = (float(v) for v in box)
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(v) and -5 <= v <= 1005 for v in (ymin, xmin, ymax, xmax)):
        return None
    ymin, xmin, ymax, xmax = (min(1000.0, max(0.0, v)) / 1000 for v in (ymin, xmin, ymax, xmax))
    if xmax - xmin < 0.01 or ymax - ymin < 0.01:
        return None
    bbox = [round(xmin, 4), round(ymin, 4), round(xmax - xmin, 4), round(ymax - ymin, 4)]
    return bbox if valid_bbox(bbox) else None


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- canonical records -------------------------------------------------------------


class Settings(Record):
    reading_level: Literal["pre_reader", "early", "confident"] = "pre_reader"
    language: Literal["en", "zh"] = "en"
    sensory_mode: Literal["calm", "standard"] = "calm"
    audio_enabled: bool = True
    support_level: Literal["full", "visual", "minimal"] = "full"
    interest: str = Field(default="", max_length=60)


class Photo(Record):
    id: str
    url: str
    label: str


class HomeObject(Record):
    id: str
    label: str
    photo_id: str
    bbox: list[float] | None
    confirmed: bool

    @field_validator("bbox")
    @classmethod
    def _bbox(cls, value: list[float] | None) -> list[float] | None:
        if value is not None and not valid_bbox(value):
            raise ValueError("bbox must be normalized [x, y, w, h] inside the photo")
        return value


class Scan(Record):
    id: str
    zone: str
    photos: list[Photo]
    objects: list[HomeObject]
    status: Literal["draft", "confirmed"]
    created_at: str


class Step(Record):
    id: str
    title: str
    instruction: str
    narration: str
    hint: str
    completion_criteria: str
    object_ids: list[str]
    photo_id: str
    photo_url: str
    adult_required: bool


class Lesson(Record):
    id: str
    scan_id: str
    title: str
    goal: str
    settings: Settings
    status: Literal["draft", "published"]
    steps: list[Step]
    created_at: str
    # "skill": the child does a task. "tour": the things in a place, one per step.
    # "safety": a keep-safe rule about something the child must not use, such as a stove.
    kind: Literal["skill", "tour", "safety"] = "skill"


class Expressions(Record):
    happy: str | None = None
    thinking: str | None = None
    pointing: str | None = None
    calm: str | None = None


class Loops(Record):
    wave: str | None = None
    talk: str | None = None
    celebrate: str | None = None


class RigPart(Record):
    """One limb layer. `pivot` is the hinge it turns on and `tip` its far end (the hand
    or foot), both normalized to the layer image, which is the same size as the body."""

    name: Literal["arm_l", "arm_r", "leg_l", "leg_r"]  # left and right as seen on screen
    url: str
    pivot: list[float]
    tip: list[float]


class Rig(Record):
    """The guide as a paper puppet: a cut-out sprite, and when its limbs could be
    separated, a body layer plus limb layers that share one canvas size."""

    width: int
    height: int
    sprite_url: str
    body_url: str | None = None
    parts: list[RigPart] = Field(default_factory=list)


class Pose(Record):
    """One picture of the guide in a gesture, cut out of its background. `scale` is its
    height relative to the standing picture and `foot_x` where its feet are across its
    width, so every gesture can be drawn the same size, standing on the same spot."""

    url: str
    width: int
    height: int
    scale: float = 1.0
    foot_x: float = 0.5


class Poses(Record):
    idle: Pose | None = None
    wave: Pose | None = None
    point_left: Pose | None = None  # left and right as seen on screen
    point_right: Pose | None = None
    think: Pose | None = None
    cheer: Pose | None = None
    talk: Pose | None = None


class Character(Record):
    id: str
    name: str
    species: str
    visual_description: str
    personality: str
    catchphrase: str
    voice_name: str
    doodle_url: str
    avatar_url: str
    expressions: Expressions
    loops: Loops
    asset_status: Literal["generated", "original_doodle", "demo"]
    created_at: str
    # Everything below is additive to contract v2.0.
    rig: Rig | None = None  # the guide cut into limbs that turn on a hinge, when it is simple enough
    poses: Poses | None = None  # generated pictures of the guide in different gestures
    # How the guide moves: by switching gesture pictures, by turning its limbs, or as one piece.
    motion: Literal["poses", "rig", "still"] = "still"
    # A child sees and uses a guide only after an adult has approved it.
    review: Literal["pending", "approved", "declined"] = "pending"

    @model_validator(mode="before")
    @classmethod
    def _bundled_sample_is_reviewed(cls, data: object) -> object:
        # The sample guide ships with the app (asset_status "demo" is never given to a
        # child's upload), so it needs no review, including where it was stored before
        # reviews existed. Every other guide without a decision is waiting for one.
        if isinstance(data, dict) and "review" not in data and data.get("asset_status") == "demo":
            return {**data, "review": "approved"}
        return data


class StepResult(Record):
    step_id: str
    status: Literal["completed", "skipped"]
    hints_used: int
    adult_confirmed: bool
    completion_source: Literal["self_report", "adult_confirmed", "skipped"]
    at: str


class Session(Record):
    id: str
    lesson_id: str
    character_id: str
    current_step_index: int
    status: Literal["active", "paused", "finished"]
    results: list[StepResult]
    current_hints_used: int
    created_at: str
    updated_at: str


# ---- request bodies ----------------------------------------------------------------


class HomeObjectIn(Record):
    id: str = ""  # blank means "new object, server assigns the id"
    label: str
    photo_id: str
    bbox: list[float] | None = None
    confirmed: bool = False


class ScanPatch(Record):
    objects: list[HomeObjectIn] = Field(max_length=40)
    status: Literal["draft", "confirmed"]


class LessonCreate(Record):
    scan_id: str
    goal: str
    settings: Settings = Field(default_factory=Settings)
    # "skill" teaches a task; "tour" introduces the things in a place, one per step.
    kind: Literal["skill", "tour"] = "skill"


class StepIn(BaseModel):
    # The UI may send back a whole Step, including photo_url; the server resolves the
    # URL itself and ignores anything else it does not own.
    model_config = ConfigDict(extra="ignore")

    id: str = ""
    title: str
    instruction: str
    narration: str
    hint: str
    completion_criteria: str
    object_ids: list[str] = Field(default_factory=list, max_length=8)
    photo_id: str
    adult_required: bool = False


class LessonPatch(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str
    goal: str
    settings: Settings
    steps: list[StepIn] = Field(max_length=12)


class PublishBody(Record):
    adult_confirmed: bool


class SessionCreate(Record):
    lesson_id: str
    character_id: str


class SessionAction(Record):
    step_id: str | None = None
    action: Literal["hint", "complete", "skip", "pause", "resume"]
    adult_confirmed: bool | None = None


class NarrationRequest(Record):
    lesson_id: str
    step_id: str
    character_id: str
    kind: Literal["instruction", "hint"]


class NarrationResponse(Record):
    audio_url: str | None
    text: str
    source: Literal["gemini_tts", "browser"]


class UnlockBody(Record):
    code: str = Field(max_length=200)


class LocateBody(Record):
    label: str = Field(max_length=80)
    photo_id: str = Field(max_length=16)


class LocateResponse(Record):
    bbox: list[float] | None
    source: Literal["live", "manual", "unavailable"]


class PasscodeBody(Record):
    passcode: str = Field(max_length=32)


class PasscodeChange(Record):
    current: str = Field(max_length=32)
    new: str = Field(max_length=32)


class AdminStatus(Record):
    unlocked: bool
    default_passcode: bool | None = None  # only told to an adult who is already inside
    alerts: int | None = None  # unread things a child said that an adult should hear about; same rule


class AppSettings(Record):
    """Family-wide choices an adult makes in the admin area."""

    talk_enabled: bool = True


class ChildAppSettings(AppSettings):
    """What the child's pages may know. `attention` only says that something is waiting
    for a grown-up, never what."""

    attention: bool = False


class Alert(Record):
    """Something a child said to their guide that a grown-up should hear about. Only an
    adult who is inside can read these. `words` is emptied once it has been read."""

    id: str
    created_at: str
    concern: Literal["hurting themselves", "hurting someone", "being hurt by someone", "being in danger", "something worrying"]
    words: str
    guide_name: str
    lesson_title: str | None = None
    seen: bool = False


class ApproveBody(Record):
    motion: Literal["poses", "rig", "still"] | None = None


class ChildRequest(Record):
    """A photo a child sent in to ask what is in it. What the child gets back never
    includes anything Google AI found: that goes to an adult first."""

    id: str
    photo_url: str
    note: str
    status: Literal["pending", "approved", "declined"]
    lesson_id: str | None = None
    lesson_title: str | None = None
    created_at: str


class AdminRequest(ChildRequest):
    scan_id: str
    objects_found: int
    scan_status: Literal["draft", "confirmed"]
    draft_lesson_id: str | None = None


class TalkTarget(Record):
    object_id: str
    label: str
    photo_id: str
    bbox: list[float] | None


class TalkResponse(Record):
    heard: str
    reply: str
    gesture: Literal["idle", "wave", "point", "think", "cheer"]
    target: TalkTarget | None
    audio_url: str | None
    source: Literal["gemini_tts", "browser"]


class FilmBody(Record):
    character_id: str | None = Field(default=None, max_length=64)


class FilmTarget(Record):
    object_id: str
    label: str
    bbox: list[float] | None


class FilmScene(Record):
    """One beat of the lesson film. Everything shown or spoken comes from the lesson the
    parent reviewed, or from a fixed sentence around a parent-confirmed object name."""

    id: str
    kind: Literal["intro", "object", "step", "outro"]
    photo_id: str
    photo_url: str
    focus: list[float] | None  # where the camera settles; null = the whole photo
    targets: list[FilmTarget]
    caption: str
    narration: str
    audio_url: str | None
    duration_ms: int
    step_id: str | None = None
    step_number: int | None = None
    adult_required: bool = False


class Film(Record):
    lesson_id: str
    character_id: str | None
    title: str
    language: Literal["en", "zh"]
    audio: Literal["gemini_tts", "browser", "off"]
    scenes: list[FilmScene]
    total_ms: int


# ---- Google AI structured-output schemas (never persisted as-is) --------------------


class DetectedObject(Record):
    label: str
    photo_index: int
    box_2d: list[int] | None = None  # [ymin, xmin, ymax, xmax], 0-1000: the model's native format


class LocatedObject(Record):
    found: bool
    box_2d: list[int] | None = None


class AvatarJoints(Record):
    """Body points of a generated guide as [y, x] on a 0-1000 scale. Left and right are
    the left and right of the image."""

    head_top: list[int]
    neck: list[int]
    left_shoulder: list[int]
    left_hand: list[int]
    right_shoulder: list[int]
    right_hand: list[int]
    left_hip: list[int]
    left_foot: list[int]
    right_hip: list[int]
    right_foot: list[int]


class TalkTurn(Record):
    """What the model hears and answers in a conversation with the child."""

    heard: str
    reply: str
    gesture: Literal["idle", "wave", "point", "think", "cheer"]
    object_id: str | None = None
    # Whether the child's own words suggest they may be hurt or in danger.
    concern: Literal["none", "hurting themselves", "hurting someone", "being hurt by someone", "being in danger", "something worrying"] = "none"


class DetectionResult(Record):
    objects: list[DetectedObject]


class DraftStep(Record):
    title: str
    instruction: str
    narration: str
    hint: str
    completion_criteria: str
    object_ids: list[str]
    photo_id: str
    adult_required: bool


class DraftLesson(Record):
    grounded: bool
    problem: str
    title: str
    steps: list[DraftStep]
    # Things the adult's aim depends on that are not among the confirmed objects.
    missing_things: list[str] = Field(default_factory=list)


class SafetyDraft(DraftLesson):
    """A keep-safe lesson. "use" means the aim would have the child handle or operate
    the thing, which is never drafted."""

    approach: Literal["keep_away", "use"]


class CharacterDescription(Record):
    name: str
    species: str
    visual_description: str
    personality: str
    catchphrase: str
