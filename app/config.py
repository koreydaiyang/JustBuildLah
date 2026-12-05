"""Runtime configuration, read from the environment only.

No model ID or key is hardcoded here. Model IDs must come from verified AI Studio
access (TEXT_MODEL / IMAGE_MODEL / TTS_MODEL); the key comes from GEMINI_API_KEY,
which Cloud Run injects from Secret Manager.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MIB = 1024 * 1024


def _flag(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    try:
        return int(raw) if raw else default
    except ValueError:
        return default


def _text(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _path(name: str, default: Path) -> Path:
    raw = _text(name)
    path = Path(raw) if raw else default
    return path if path.is_absolute() else ROOT / path


@dataclass(frozen=True)
class Settings:
    demo_mode: bool
    # Google AI (the only AI provider this project uses)
    gemini_api_key: str
    text_model: str
    image_model: str
    tts_model: str
    video_model: str
    tts_voice: str
    tts_api_version: str
    ai_timeout_seconds: int
    max_paid_calls: int
    text_thinking_budget: int | None
    text_thinking_level: str
    # Storage
    storage_backend: str
    data_dir: Path
    gcs_bucket: str
    gcs_prefix: str
    media_cache_bytes: int
    # Bundled demo material (a guide, a kitchen, two lessons), put in place once
    seed_demo: bool
    # Optional access gate; off unless DEMO_ACCESS_CODE is set
    demo_access_code: str
    demo_signing_secret: str
    demo_session_hours: int
    deployed: bool
    warm_up: bool
    # Files
    static_dir: Path
    fixture_path: Path
    # Upload limits
    max_photos: int
    max_upload_bytes: int
    max_total_upload_bytes: int
    max_image_edge: int
    max_image_pixels: int

    @property
    def gate_mode(self) -> str:
        """"open": no gate; anyone with the address can use the app. This is the normal
        state, deployed or local. MAX_PAID_CALLS still caps what an instance may spend.
        "code": only when DEMO_ACCESS_CODE is set on purpose; a cookie is then required.
        "readonly": a deployed service without durable storage, so nothing paid or
        writable is reachable and nothing lands on container disk. The bundled sample
        can still be read in sample mode."""
        if self.deployed and self.storage_backend != "gcs":
            return "readonly"
        return "code" if self.demo_access_code else "open"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    if not _flag("HOMESTEPS_SKIP_DOTENV", False):
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env", override=False)

    deployed = bool(_text("K_SERVICE"))  # Cloud Run sets K_SERVICE in every container
    storage_backend = (_text("STORAGE_BACKEND", "local") or "local").lower()
    data_dir = _path("DATA_DIR", ROOT / "data")
    if deployed and storage_backend == "local":
        # Read-only smoke deploy: the sample fixture is re-seeded into scratch space on
        # every start. Nothing durable is ever written to the container.
        data_dir = Path(_text("HOMESTEPS_SCRATCH_DIR") or tempfile.gettempdir()) / "homesteps-sample"

    return Settings(
        # Defaults to the no-key sample mode so a bare checkout can never spend credits.
        demo_mode=_flag("DEMO_MODE", True),
        gemini_api_key=_text("GEMINI_API_KEY"),
        text_model=_text("TEXT_MODEL"),
        image_model=_text("IMAGE_MODEL"),
        tts_model=_text("TTS_MODEL"),
        video_model=_text("VIDEO_MODEL"),
        tts_voice=_text("TTS_VOICE", "Kore") or "Kore",
        # Speech models and the speech settings are served on the v1beta API only; the
        # SDK's default version rejects them. Checked live against the Gemini API.
        tts_api_version=_text("TTS_API_VERSION", "v1beta"),
        ai_timeout_seconds=max(5, _int("AI_TIMEOUT_SECONDS", 90)),
        max_paid_calls=max(0, _int("MAX_PAID_CALLS", 300)),
        # Optional latency levers for the text model. Unset means "model default".
        text_thinking_budget=_int("TEXT_THINKING_BUDGET", -1) if _text("TEXT_THINKING_BUDGET") else None,
        text_thinking_level=_text("TEXT_THINKING_LEVEL"),
        storage_backend=storage_backend,
        data_dir=data_dir,
        gcs_bucket=_text("GCS_BUCKET"),
        gcs_prefix=_text("GCS_PREFIX", "homesteps-demo").strip("/"),
        media_cache_bytes=max(0, _int("MEDIA_CACHE_MB", 48)) * MIB,
        seed_demo=_flag("SEED_DEMO", True),
        demo_access_code=_text("DEMO_ACCESS_CODE"),
        demo_signing_secret=_text("DEMO_SIGNING_SECRET"),
        demo_session_hours=min(72, max(1, _int("DEMO_SESSION_HOURS", 12))),
        deployed=deployed,
        # Only a real Cloud Run instance pre-loads its clients; local runs and tests do not.
        warm_up=deployed and _flag("HOMESTEPS_WARMUP", True),
        static_dir=_path("STATIC_DIR", ROOT / "static"),
        fixture_path=_path("FIXTURE_PATH", ROOT / "static" / "fixtures" / "sample.json"),
        max_photos=5,
        max_upload_bytes=4 * MIB,
        max_total_upload_bytes=12 * MIB,
        max_image_edge=1280,
        max_image_pixels=40_000_000,
    )


def reset_settings() -> None:
    get_settings.cache_clear()
