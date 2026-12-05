"""Child endpoints (contract section 4). Optional media routes (guide-scenes, animate,
jobs) are intentionally absent until the merged core works; the UI hides them."""

from __future__ import annotations

from fastapi import APIRouter, File, Form, UploadFile

from app.child import service
from app.shared import images
from app.shared.models import (
    Character,
    NarrationRequest,
    NarrationResponse,
    Session,
    SessionAction,
    SessionCreate,
)

router = APIRouter(prefix="/api", tags=["child"])


@router.post("/characters", response_model=Character, status_code=201)
def create_character(doodle: UploadFile = File(...), name: str | None = Form(None)) -> Character:
    return service.create_character(images.read_upload(doodle), name)


@router.get("/characters", response_model=list[Character])
def list_characters() -> list[Character]:
    return service.list_characters()


@router.get("/characters/{character_id}", response_model=Character)
def get_character(character_id: str) -> Character:
    return service.load_character(character_id)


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


@router.post("/narration", response_model=NarrationResponse)
def narration(body: NarrationRequest) -> NarrationResponse:
    return service.narrate(body)
