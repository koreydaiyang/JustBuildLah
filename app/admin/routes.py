"""Admin endpoints. Everything except status, unlock and lock needs the admin cookie."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response

from app.admin import alerts, service
from app.child import requests as child_requests
from app.child import service as child
from app.shared.models import (
    AdminRequest,
    AdminStatus,
    Alert,
    AppSettings,
    ApproveBody,
    Character,
    PasscodeBody,
    PasscodeChange,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])
inside = [Depends(service.require_admin)]


def _is_https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").split(",")[0].strip() == "https"


@router.get("/status", response_model=AdminStatus)
def status(request: Request) -> AdminStatus:
    unlocked = service.is_unlocked(request)
    if not unlocked:
        return AdminStatus(unlocked=False)
    return AdminStatus(unlocked=True, default_passcode=service.uses_default_passcode(), alerts=alerts.unread())


@router.post("/unlock", response_model=AdminStatus)
def unlock(body: PasscodeBody, request: Request, response: Response) -> AdminStatus:
    record = service.check_passcode(body.passcode.strip())
    response.set_cookie(
        service.COOKIE,
        service.issue_token(record),
        max_age=service.SESSION_SECONDS,
        httponly=True,
        samesite="lax",
        secure=_is_https(request),
        path="/",
    )
    return AdminStatus(unlocked=True, default_passcode=service.uses_default_passcode(), alerts=alerts.unread())


@router.post("/lock", response_model=AdminStatus)
def lock(response: Response) -> AdminStatus:
    response.delete_cookie(service.COOKIE, path="/")
    return AdminStatus(unlocked=False)


@router.post("/passcode", dependencies=inside)
def change_passcode(body: PasscodeChange) -> dict:
    service.change_passcode(body.current.strip(), body.new.strip())
    return {"ok": True}


@router.get("/settings", response_model=AppSettings, dependencies=inside)
def get_settings() -> AppSettings:
    return service.app_settings()


@router.patch("/settings", response_model=AppSettings, dependencies=inside)
def patch_settings(body: AppSettings) -> AppSettings:
    return service.update_settings(body)


@router.get("/characters", response_model=list[Character], dependencies=inside)
def characters() -> list[Character]:
    return child.all_characters()


@router.post("/characters/{character_id}/approve", response_model=Character, dependencies=inside)
def approve_character(character_id: str, body: ApproveBody) -> Character:
    return child.review_character(character_id, "approved", body.motion)


@router.post("/characters/{character_id}/decline", response_model=Character, dependencies=inside)
def decline_character(character_id: str) -> Character:
    return child.review_character(character_id, "declined")


@router.get("/alerts", response_model=list[Alert], dependencies=inside)
def list_alerts() -> list[Alert]:
    return alerts.list_alerts()


@router.post("/alerts/{alert_id}/seen", response_model=Alert, dependencies=inside)
def alert_seen(alert_id: str) -> Alert:
    return alerts.mark_seen(alert_id)


@router.get("/requests", response_model=list[AdminRequest], dependencies=inside)
def requests() -> list[AdminRequest]:
    return child_requests.list_for_admin()


@router.post("/requests/{request_id}/decline", response_model=AdminRequest, dependencies=inside)
def decline_request(request_id: str) -> AdminRequest:
    return child_requests.decline(request_id)
