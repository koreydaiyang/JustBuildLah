"""Canonical records (Shared Integration Contract v2.0, section 3) plus request bodies
and the internal schemas used for Google AI structured output."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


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


class Expressions(Record):
    happy: str | None = None
    thinking: str | None = None
    pointing: str | None = None
    calm: str | None = None


class Loops(Record):
    wave: str | None = None
    talk: str | None = None
    celebrate: str | None = None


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


# ---- Google AI structured-output schemas (never persisted as-is) --------------------


class DetectedObject(Record):
    label: str
    photo_index: int
    bbox: list[float] | None = None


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


class CharacterDescription(Record):
    name: str
    species: str
    visual_description: str
    personality: str
    catchphrase: str
