"""The lesson film: one continuous, video-like walkthrough of a lesson.

It is a storyboard, not a rendered file. The browser plays it over the real photo: the
camera glides to each object, the child's guide points at it, a caption appears and the
narration plays. Nothing in it is new teaching content. Every scene is either a step the
parent reviewed, or a fixed sentence around an object name the parent confirmed.
"""

from __future__ import annotations

import io
import logging
import wave

from app.child import service
from app.config import get_settings
from app.parent import service as parent
from app.shared import store
from app.shared.models import Character, Film, FilmScene, FilmTarget, HomeObject, Lesson

log = logging.getLogger("homesteps.film")

LINES = {
    "en": {
        "intro_named": "Hi! I am {name}. Let us look at: {title}.",
        "intro": "Let us look at: {title}.",
        "object": "This is the {label}.",
        "outro": "That is all {count} steps. You can practise when you are ready.",
    },
    "zh": {
        "intro_named": "你好！我是{name}。我们来看看：{title}。",
        "intro": "我们来看看：{title}。",
        "object": "这是{label}。",
        "outro": "一共{count}步。准备好了就可以开始练习。",
    },
}
PAUSE_MS = 900  # a breath after each line before the camera moves on
# Short lines ("This is the cup.") still need time for the camera to arrive and the guide
# to walk over and point; at 2.6 s they felt rushed in the browser.
MIN_SCENE_MS, MAX_SCENE_MS = 4000, 20000


def _reading_ms(text: str, language: str) -> int:
    """How long to hold a scene when there is no audio to time it by."""
    units = len(text) if language == "zh" else len(text.split())
    per_unit = 300 if language == "zh" else 430
    return max(MIN_SCENE_MS, min(MAX_SCENE_MS, units * per_unit + PAUSE_MS))


def _audio_ms(url: str) -> int | None:
    try:
        data, _mime = store.read_media(url)
        with wave.open(io.BytesIO(data)) as wav:
            return int(wav.getnframes() * 1000 / max(1, wav.getframerate()))
    except Exception:  # unreadable audio only costs exact timing, never the film
        return None


def _focus(targets: list[FilmTarget]) -> list[float] | None:
    """One box around everything this scene is about, or None for the whole photo."""
    boxes = [t.bbox for t in targets if t.bbox]
    if not boxes:
        return None
    left = min(b[0] for b in boxes)
    top = min(b[1] for b in boxes)
    right = max(b[0] + b[2] for b in boxes)
    bottom = max(b[1] + b[3] for b in boxes)
    return [round(left, 4), round(top, 4), round(right - left, 4), round(bottom - top, 4)]


def build_film(lesson_id: str, character_id: str | None) -> Film:
    lesson: Lesson = parent.load_lesson(lesson_id)
    character: Character | None = service.approved_character(character_id) if character_id else None
    scan = parent.load_scan(lesson.scan_id)
    objects: dict[str, HomeObject] = {obj.id: obj for obj in scan.objects}
    language = lesson.settings.language
    lines = LINES[language]
    first_photo = lesson.steps[0]

    def targets_for(object_ids: list[str], photo_id: str) -> list[FilmTarget]:
        found = [objects[i] for i in object_ids if i in objects]
        return [
            FilmTarget(object_id=obj.id, label=obj.label, bbox=obj.bbox if obj.photo_id == photo_id else None)
            for obj in found
        ]

    plan: list[dict] = []
    intro = lines["intro_named" if character else "intro"].format(
        name=character.name if character else "", title=lesson.title
    )
    plan.append(
        dict(id="intro", kind="intro", photo_id=first_photo.photo_id, photo_url=first_photo.photo_url, targets=[], caption=lesson.title, narration=intro)
    )

    # The tour: each object the lesson uses, once, in the order the steps need it.
    toured: set[str] = set()
    for step in lesson.steps:
        for object_id in step.object_ids:
            obj = objects.get(object_id)
            if obj is None or object_id in toured:
                continue
            toured.add(object_id)
            photo = next((p for p in scan.photos if p.id == obj.photo_id), None)
            if photo is None:
                continue
            plan.append(
                dict(
                    id=f"object-{obj.id}", kind="object", photo_id=photo.id, photo_url=photo.url,
                    targets=[FilmTarget(object_id=obj.id, label=obj.label, bbox=obj.bbox)],
                    caption=obj.label, narration=lines["object"].format(label=obj.label),
                )
            )

    for number, step in enumerate(lesson.steps, start=1):
        plan.append(
            dict(
                id=f"step-{step.id}", kind="step", photo_id=step.photo_id, photo_url=step.photo_url,
                targets=targets_for(step.object_ids, step.photo_id), caption=step.instruction, narration=step.narration,
                step_id=step.id, step_number=number, adult_required=step.adult_required,
            )
        )

    last = lesson.steps[-1]
    plan.append(
        dict(
            id="outro", kind="outro", photo_id=last.photo_id, photo_url=last.photo_url, targets=[],
            caption=lesson.title, narration=lines["outro"].format(count=len(lesson.steps)),
        )
    )

    # Google speech only for a published lesson with a guide: drafts change with every
    # edit, and paying to voice text the parent has not approved yet would be waste.
    settings = get_settings()
    if not lesson.settings.audio_enabled:
        audio = "off"
    elif settings.demo_mode or character is None or lesson.status != "published":
        audio = "browser"
    else:
        audio = "gemini_tts"

    def voice(scene: dict) -> tuple[str | None, int | None]:
        if audio != "gemini_tts":
            return None, None
        # A step scene shares its audio with the Play button in practice (same key).
        scope = [lesson.id, scene["step_id"], "instruction"] if scene["kind"] == "step" else ["film", scene["kind"]]
        url = service.speech_url(character, language, scope, scene["narration"])
        return url, _audio_ms(url) if url else None

    voiced = store.parallel(voice, plan)
    scenes: list[FilmScene] = []
    for scene, (url, spoken_ms) in zip(plan, voiced):
        duration = spoken_ms + PAUSE_MS if spoken_ms else _reading_ms(scene["narration"], language)
        scenes.append(
            FilmScene(
                focus=_focus(scene["targets"]),
                audio_url=url,
                duration_ms=max(MIN_SCENE_MS, min(MAX_SCENE_MS, duration)),
                **scene,
            )
        )
    if audio == "gemini_tts" and not any(scene.audio_url for scene in scenes):
        audio = "browser"  # speech was unavailable for every line: say so rather than pretend

    return Film(
        lesson_id=lesson.id,
        character_id=character.id if character else None,
        title=lesson.title,
        language=language,
        audio=audio,
        scenes=scenes,
        total_ms=sum(scene.duration_ms for scene in scenes),
    )
