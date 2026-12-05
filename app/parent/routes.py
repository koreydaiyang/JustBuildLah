"""Parent endpoints (contract section 4). Routes are plain `def` so FastAPI runs the
blocking Google AI and storage calls in its thread pool."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile

from app.config import get_settings
from app.parent import service
from app.shared import images
from app.shared.models import (
    Lesson,
    LessonCreate,
    LessonPatch,
    LocateBody,
    LocateResponse,
    PublishBody,
    Scan,
    ScanPatch,
)

router = APIRouter(prefix="/api", tags=["parent"])


@router.post("/home/scans", response_model=Scan, status_code=201)
def create_scan(response: Response, zone: str = Form(...), photos: list[UploadFile] = File(...)) -> Scan:
    if len(photos) > get_settings().max_photos:
        raise HTTPException(status_code=422, detail=f"Upload between 1 and {get_settings().max_photos} photos.")
    scan, source = service.create_scan(zone, [images.read_upload(photo) for photo in photos])
    # Not part of the Scan record: tells the UI whether the inventory came from Google AI
    # ("live"), needs manual entry in sample mode ("manual") or the model was unreachable.
    response.headers["X-HomeSteps-Detection"] = source
    return scan


@router.post("/home/scans/{scan_id}/locate", response_model=LocateResponse)
def locate_object(scan_id: str, body: LocateBody) -> LocateResponse:
    return service.locate_object(scan_id, body)


@router.get("/home/scans/{scan_id}", response_model=Scan)
def get_scan(scan_id: str) -> Scan:
    return service.load_scan(scan_id)


@router.patch("/home/scans/{scan_id}", response_model=Scan)
def patch_scan(scan_id: str, body: ScanPatch) -> Scan:
    return service.update_scan(scan_id, body)


@router.post("/lessons", response_model=Lesson, status_code=201)
def create_lesson(body: LessonCreate) -> Lesson:
    return service.create_lesson(body)


@router.get("/lessons", response_model=list[Lesson])
def list_lessons(status: Literal["draft", "published"] | None = None) -> list[Lesson]:
    return service.list_lessons(status)


@router.get("/lessons/{lesson_id}", response_model=Lesson)
def get_lesson(lesson_id: str) -> Lesson:
    return service.load_lesson(lesson_id)


@router.patch("/lessons/{lesson_id}", response_model=Lesson)
def patch_lesson(lesson_id: str, body: LessonPatch) -> Lesson:
    return service.update_lesson(lesson_id, body)


@router.post("/lessons/{lesson_id}/publish", response_model=Lesson)
def publish_lesson(lesson_id: str, body: PublishBody) -> Lesson:
    if body.adult_confirmed is not True:
        raise HTTPException(status_code=422, detail="An adult must confirm the review before publishing.")
    return service.publish_lesson(lesson_id)
