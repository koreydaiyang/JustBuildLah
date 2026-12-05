"""HomeSteps: one FastAPI service for `/`, `/static/*`, `/api/*` and `/media/*`.

Cloud Run entry point: `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}`.
Importing this module and answering /healthz needs no credentials, no model and no
storage access.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from functools import lru_cache
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.admin.routes import router as admin_router
from app.child.routes import router as child_router
from app.config import get_settings
from app.parent import service as parent_service
from app.parent.routes import router as parent_router
from app.shared import ai, images, seed, store
from app.shared.models import UnlockBody

log = logging.getLogger("homesteps")

COOKIE = "hs_demo"
PUBLIC_API = {"/api/health", "/api/demo/unlock"}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
UNLOCK_WINDOW_SECONDS = 300
UNLOCK_MAX_PER_CLIENT = 8
UNLOCK_MAX_TOTAL = 60
READ_ONLY = (
    "This deployment is read-only. It needs STORAGE_BACKEND=gcs and a bucket "
    "before it accepts uploads, practice sessions or Google AI calls."
)


def _json(status: int, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": detail})


# ---- demo access gate --------------------------------------------------------------


@lru_cache(maxsize=4)
def _derive_key(code: str, secret: str) -> bytes:
    if secret:
        return hashlib.sha256(b"homesteps-cookie-v2|" + secret.encode()).digest()
    return hmac.new(code.encode(), b"homesteps-cookie-v2", hashlib.sha256).digest()


def _signing_key() -> bytes:
    """A key distinct from the access code itself, so the cookie never contains or
    directly depends on the raw code. Changing the code invalidates old cookies."""
    settings = get_settings()
    return _derive_key(settings.demo_access_code, settings.demo_signing_secret)


def _issue_token() -> str:
    expires = int(time.time()) + get_settings().demo_session_hours * 3600
    payload = f"{expires}.{secrets.token_urlsafe(9)}"
    signature = hmac.new(_signing_key(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def _token_valid(token: str | None) -> bool:
    if not token or token.count(".") != 2:
        return False
    payload, _, signature = token.rpartition(".")
    expected = hmac.new(_signing_key(), payload.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return False
    try:
        return int(payload.split(".", 1)[0]) > time.time()
    except ValueError:
        return False


def _is_https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").split(",")[0].strip() == "https"


def _same_origin(request: Request) -> bool:
    """Browsers send Origin on every cross-origin write. Compare its host with the Host
    header (not the scheme: TLS ends at Cloud Run's front end, so the app may see http).
    Requests with neither header come from non-browser clients such as curl or tests."""
    origin = request.headers.get("origin")
    if origin:
        return urlsplit(origin).netloc.lower() == request.headers.get("host", "").lower()
    site = request.headers.get("sec-fetch-site")
    return site in (None, "same-origin", "none")


class _RateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._per_client: dict[str, deque[float]] = defaultdict(deque)
        self._all: deque[float] = deque()

    def allow(self, client: str) -> bool:
        now = time.monotonic()
        with self._lock:
            mine = self._per_client[client]
            for bucket in (mine, self._all):
                while bucket and now - bucket[0] > UNLOCK_WINDOW_SECONDS:
                    bucket.popleft()
            if len(mine) >= UNLOCK_MAX_PER_CLIENT or len(self._all) >= UNLOCK_MAX_TOTAL:
                return False
            mine.append(now)
            self._all.append(now)
            if len(self._per_client) > 2000:  # bound memory under a spray of addresses
                self._per_client.clear()
            return True


# ---- media delivery ----------------------------------------------------------------

_RANGE = re.compile(r"bytes=(\d*)-(\d*)")
# Stored media never changes under the same URL, so a browser may keep it without asking again.
MEDIA_CACHE = "private, max-age=86400, immutable"


def _media_response(data: bytes, content_type: str, range_header: str | None) -> Response:
    """Whole file, or one byte range. Safari asks for ranges before it will play audio,
    and ranges let any browser seek without downloading the file again."""
    headers = {"Accept-Ranges": "bytes", "Cache-Control": MEDIA_CACHE}
    size = len(data)
    match = _RANGE.fullmatch(range_header.strip()) if range_header else None
    if match is None or match.group(1) == match.group(2) == "":
        return Response(content=data, media_type=content_type, headers=headers)
    first, last = match.groups()
    if first == "":  # "bytes=-N": the final N bytes
        start, end = max(0, size - int(last)), size - 1
        valid = int(last) > 0 and size > 0
    else:
        start = int(first)
        end = min(int(last), size - 1) if last else size - 1
        valid = start <= end and start < size
    if not valid:
        return Response(status_code=416, headers={**headers, "Content-Range": f"bytes */{size}"})
    headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    return Response(content=data[start : end + 1], status_code=206, media_type=content_type, headers=headers)


# ---- application -------------------------------------------------------------------


class _Static(StaticFiles):
    """Until the frontend folder is in the build, answer 404 rather than fail with 500."""

    async def check_config(self) -> None:
        if os.path.isdir(self.directory):
            await super().check_config()


def warm_up() -> None:
    """Best effort, off the request path. The Google SDKs are imported lazily so that
    startup and /healthz never depend on them; this pays that one-time cost (imports,
    credentials, first connection) before the first visitor does. Nothing relies on it
    finishing, and any failure is left for the real request to report."""
    settings = get_settings()
    try:
        if settings.storage_backend == "gcs":
            store.warm_up()
        if not settings.demo_mode and settings.gemini_api_key:
            ai.get_client()  # builds the client; sends nothing
    except Exception as exc:
        log.warning("Warm-up skipped (%s).", type(exc).__name__)


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = get_settings()
    log.info(
        "HomeSteps starting: demo_mode=%s storage=%s gate=%s text_model=%s image_model=%s tts_model=%s",
        settings.demo_mode,
        settings.storage_backend,
        settings.gate_mode,
        "set" if settings.text_model else "unset",
        "set" if settings.image_model else "unset",
        "set" if settings.tts_model else "unset",
    )
    if settings.gate_mode == "readonly":
        log.warning("Read-only deployment: set STORAGE_BACKEND=gcs and GCS_BUCKET to enable the full app.")
    if settings.seed_demo and settings.gate_mode != "readonly":
        try:
            created = seed.seed_demo()
            if created:
                log.info("Bundled demo put in place: %d records", len(created))
        except Exception:  # the app is still usable without its demo material
            log.exception("Could not put the bundled demo in place")
    if settings.demo_mode:
        try:
            created = seed.seed_fixture()
            if created:
                log.info("Seeded sample records: %s", ", ".join(created))
        except Exception:  # keep /healthz and the landing page up; API calls will report it
            log.exception("Could not seed the sample fixture")
    if settings.warm_up:
        threading.Thread(target=warm_up, name="hs-warm-up", daemon=True).start()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="HomeSteps", version="2.0", lifespan=_lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    limiter = _RateLimiter()

    @app.middleware("http")
    async def guard(request: Request, call_next):
        settings = get_settings()
        path = request.url.path
        method = request.method.upper()
        is_api = path.startswith("/api/")
        is_media = path.startswith("/media/")

        if is_api and method not in SAFE_METHODS:
            length = request.headers.get("content-length", "")
            if length.isdigit() and int(length) > settings.max_total_upload_bytes + 1024 * 1024:
                return _json(413, "That upload is too large.")
            if not _same_origin(request):
                return _json(403, "Cross-site requests are not allowed.")

        if (is_api and path not in PUBLIC_API) or is_media:
            mode = settings.gate_mode
            if mode == "code" and not _token_valid(request.cookies.get(COOKIE)):
                return _json(401, "Enter the demo access code to continue.")
            if mode == "readonly":
                # Deployed without durable storage: never expose paid, upload or
                # stored-media routes, and never write to container disk.
                readable = is_api and method in SAFE_METHODS and settings.demo_mode
                if not readable:
                    return _json(403, READ_ONLY)

        response = await call_next(request)
        if is_api or is_media:
            response.headers.setdefault("Cache-Control", "no-store" if is_api else "private, max-age=3600")
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
        elif path.startswith("/static/"):
            # Reuse the browser's copy only after a quick check (304), so a redeploy of the
            # frontend is seen at once instead of whenever the browser decides to look.
            response.headers.setdefault("Cache-Control", "no-cache")
        return response

    # -- errors: always {"detail": "<human-readable message>"} --

    @app.exception_handler(StarletteHTTPException)
    async def _http(_request: Request, exc: StarletteHTTPException):
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return _json(exc.status_code, detail)

    @app.exception_handler(RequestValidationError)
    async def _validation(_request: Request, exc: RequestValidationError):
        problems = []
        for error in exc.errors()[:3]:
            where = ".".join(str(part) for part in error.get("loc", ()) if part not in ("body", "query", "path"))
            message = str(error.get("msg", "invalid value"))
            problems.append(f"{where}: {message}" if where else message)
        return _json(422, "Invalid request. " + "; ".join(problems) if problems else "Invalid request.")

    @app.exception_handler(images.ImageError)
    async def _image(_request: Request, exc: images.ImageError):
        return _json(422, str(exc))

    @app.exception_handler(parent_service.MaterialsMissing)
    async def _materials(_request: Request, exc: parent_service.MaterialsMissing):
        # Still {"detail": "..."}; `missing` is extra, for a page that wants to ask for new photos.
        return JSONResponse(status_code=422, content={"detail": str(exc), "missing": exc.missing})

    @app.exception_handler(store.NotFound)
    async def _not_found(_request: Request, exc: store.NotFound):
        return _json(404, str(exc) or "Not found.")

    @app.exception_handler(store.Conflict)
    async def _conflict(_request: Request, exc: store.Conflict):
        return _json(409, str(exc) or "This record changed. Refresh and try again.")

    @app.exception_handler(store.StorageError)
    async def _storage(_request: Request, exc: store.StorageError):
        log.error("Storage error: %s", exc)
        return _json(503, "Storage is unavailable right now. Please try again.")

    @app.exception_handler(ai.AIUnavailable)
    async def _ai(_request: Request, exc: ai.AIUnavailable):
        return _json(503, f"{exc} You can retry in a moment.")

    @app.exception_handler(Exception)
    async def _unexpected(_request: Request, exc: Exception):
        log.exception("Unhandled error: %s", type(exc).__name__)
        return _json(500, "Something went wrong on the server.")

    # -- public routes --

    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok"}

    @app.get("/api/health")
    def api_health() -> dict:
        return {"ok": True, "demo_mode": get_settings().demo_mode}

    @app.post("/api/demo/unlock")
    def unlock(body: UnlockBody, request: Request, response: Response) -> dict:
        settings = get_settings()
        if settings.gate_mode == "open":
            return {"ok": True}  # no access code is set: nothing to unlock
        if settings.gate_mode == "readonly":
            raise HTTPException(status_code=403, detail=READ_ONLY)
        client = request.client.host if request.client else "unknown"
        if not limiter.allow(client):
            raise HTTPException(status_code=429, detail="Too many attempts. Wait a few minutes and try again.")
        if not hmac.compare_digest(body.code.strip().encode(), settings.demo_access_code.encode()):
            raise HTTPException(status_code=401, detail="That code is not correct.")
        response.set_cookie(
            COOKIE,
            _issue_token(),
            max_age=settings.demo_session_hours * 3600,
            httponly=True,
            samesite="lax",
            secure=_is_https(request),
            path="/",
        )
        return {"ok": True}

    app.include_router(parent_router)
    app.include_router(child_router)
    app.include_router(admin_router)

    @app.get("/media/{kind}/{record_id}/{filename}")
    def media(kind: str, record_id: str, filename: str, request: Request) -> Response:
        # Only validated <kind>/<id>/<file> names reach storage; records are never served here.
        data, content_type = store.read_media(f"/media/{kind}/{record_id}/{filename}")
        return _media_response(data, content_type, request.headers.get("range"))

    @app.get("/", include_in_schema=False)
    def index() -> Response:
        page = get_settings().static_dir / "index.html"
        if page.is_file():
            return FileResponse(page, headers={"Cache-Control": "no-cache"})
        return PlainTextResponse("HomeSteps backend is running. The frontend (static/index.html) is not in this build yet.")

    # The frontend's JS, CSS and SVG compress several-fold. Only this mount is wrapped:
    # API bodies are small and stored media is already compressed.
    static = _Static(directory=get_settings().static_dir, html=True, check_dir=False)
    app.mount("/static", GZipMiddleware(static, minimum_size=1024, compresslevel=5), name="static")
    return app


app = create_app()
