"""Child endpoints (contract section 4), plus the lesson film (see app/child/film.py).
The contract's optional media routes (guide-scenes, animate, jobs) are not implemented."""

from __future__ import annotations

from fastapi import APIRouter, File, Form, UploadFile

from app.admin import service as admin
from app.child import film, requests, service, talk
from app.shared import images
from app.shared.models import (
    ChildAppSettings,
    Character,
    ChildRequest,
    Film,
    FilmBody,
    NarrationRequest,
    NarrationResponse,
    Session,
    SessionAction,
    SessionCreate,
    TalkResponse,
)

router = APIRouter(prefix="/api", tags=["child"])


@router.post("/characters", response_model=Character, status_code=201)
def create_character(doodle: UploadFile = File(...), name: str | None = Form(None)) -> Character:
    # The child gets their own drawing back; what Google AI made of it waits for an adult.
    return service.child_view(service.create_character(images.read_upload(doodle), name))


@router.get("/characters", response_model=list[Character])
def list_characters() -> list[Character]:
    return service.list_characters()


@router.get("/characters/{character_id}", response_model=Character)
def get_character(character_id: str) -> Character:
    return service.get_character(character_id)


@router.post("/sessions", response_model=Session, status_code=201)
def create_session(body: SessionCreate) -> Session:
    return service.create_session(body)


@router.get("/sessions", response_model=list[Session])
def list_sessions(lesson_id: str | None = None) -> list[Session]:
    return service.list_sessions(lesson_id)


@router.get("/sessions/{session_id}", response_model=Session)
def get_session(session_id: str) -> Session:
    return service.load_session(session_id)


@router.post("/sessions/{session_id}/action", response_model=Session)
def session_action(session_id: str, body: SessionAction) -> Session:
    return service.apply_action(session_id, body)


@router.post("/lessons/{lesson_id}/film", response_model=Film)
def lesson_film(lesson_id: str, body: FilmBody) -> Film:
    return film.build_film(lesson_id, body.character_id)


@router.post("/narration", response_model=NarrationResponse)
def narration(body: NarrationRequest) -> NarrationResponse:
    return service.narrate(body)


@router.get("/app/settings", response_model=ChildAppSettings)
def app_settings() -> ChildAppSettings:
    return admin.child_settings()


@router.post("/talk", response_model=TalkResponse)
def talk_turn(
    character_id: str = Form(...),
    lesson_id: str | None = Form(None),
    step_id: str | None = Form(None),
    text: str | None = Form(None),
    history: str | None = Form(None),
    audio: UploadFile | None = File(None),
) -> TalkResponse:
    recording = audio.file.read(talk.MAX_AUDIO_BYTES + 1) if audio is not None else None
    return talk.take_turn(character_id, lesson_id, step_id, text, recording, history)


@router.post("/requests", response_model=ChildRequest, status_code=201)
def create_request(photo: UploadFile = File(...), note: str | None = Form(None)) -> ChildRequest:
    return requests.create(images.read_upload(photo), note)


@router.get("/requests", response_model=list[ChildRequest])
def list_requests() -> list[ChildRequest]:
    return requests.list_for_child()
