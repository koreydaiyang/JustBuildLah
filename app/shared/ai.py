"""Server-only Google AI adapter.

This is the single place the project talks to an AI provider, and the provider is
Google only: the official `google-genai` SDK against the Gemini API. Model IDs come
from the environment (TEXT_MODEL, IMAGE_MODEL, TTS_MODEL); none is hardcoded.

Every call is bounded: one request timeout, at most one retry for a transient or
malformed result, no retry for permission/quota/billing errors, and a per-instance
call ceiling. Callers pass plain parts (str, or (bytes, mime_type)) so feature code
stays independent of SDK types.
"""

from __future__ import annotations

import io
import logging
import re
import threading
import time
import wave
from typing import Any, Sequence, TypeVar

from pydantic import BaseModel, ValidationError

from app.config import get_settings
from app.shared import images

log = logging.getLogger("homesteps.ai")

Part = str | tuple[bytes, str]
T = TypeVar("T", bound=BaseModel)

RETRY_PAUSE_SECONDS = 0.4

_client: Any = None
_lock = threading.Lock()
_calls = 0


class AIUnavailable(Exception):
    """Google AI could not produce a usable result (HTTP 503 or a labelled fallback)."""


class _BadOutput(Exception):
    """The model answered, but not with something we can use. Worth one retry."""


def reset_client(client: Any = None) -> None:
    """Drop (or inject, for tests) the cached client and reset the call counter."""
    global _client, _calls
    with _lock:
        _client = client
        _calls = 0


def get_client() -> Any:
    """Lazy singleton. Needs no key until the first live call."""
    global _client
    settings = get_settings()
    if settings.demo_mode:
        raise AIUnavailable("Sample mode is on, so live Google AI calls are disabled.")
    if _client is None:
        with _lock:
            if _client is None:
                if not settings.gemini_api_key:
                    raise AIUnavailable("GEMINI_API_KEY is not configured on the server.")
                from google import genai
                from google.genai import types

                _client = genai.Client(
                    api_key=settings.gemini_api_key,
                    vertexai=False,
                    http_options=types.HttpOptions(timeout=settings.ai_timeout_seconds * 1000),
                )
    return _client


def calls_made() -> int:
    return _calls


def _spend_one() -> None:
    global _calls
    limit = get_settings().max_paid_calls
    with _lock:
        if _calls >= limit:
            raise AIUnavailable("This demo instance has reached its Google AI call limit.")
        _calls += 1


def _contents(parts: Sequence[Part]) -> list[Any]:
    from google.genai import types

    out: list[Any] = []
    for part in parts:
        if isinstance(part, str):
            out.append(part)
        else:
            data, mime = part
            out.append(types.Part.from_bytes(data=data, mime_type=mime))
    return out


def _strip_additional_properties(node: Any) -> Any:
    if isinstance(node, dict):
        return {k: _strip_additional_properties(v) for k, v in node.items() if k != "additionalProperties"}
    if isinstance(node, list):
        return [_strip_additional_properties(v) for v in node]
    return node


def _thinking_config() -> Any:
    """Opt-in only. Reasoning before answering is often the largest part of a text
    call's latency, and these small extraction and drafting tasks rarely need much of
    it. Which knob a model accepts differs by model family, so nothing is sent unless
    the operator sets TEXT_THINKING_BUDGET or TEXT_THINKING_LEVEL after trying it."""
    from google.genai import types

    settings = get_settings()
    if settings.text_thinking_level:
        return types.ThinkingConfig(thinking_level=settings.text_thinking_level)
    if settings.text_thinking_budget is not None:
        return types.ThinkingConfig(thinking_budget=settings.text_thinking_budget)
    return None


def _run(what: str, model: str, attempt_fn) -> Any:
    """Call `attempt_fn` up to twice. Retries only transient transport/server errors and
    unusable output; a 4xx (bad key, no entitlement, quota, billing) fails at once."""
    import httpx
    from google.genai import errors

    get_client()  # raises AIUnavailable in sample mode or without a key
    last = "no response"
    for attempt in (1, 2):
        _spend_one()
        try:
            return attempt_fn()
        except errors.ClientError as exc:
            log.warning("%s: Google AI rejected the request (model=%s code=%s status=%s)", what, model, exc.code, exc.status)
            if exc.code == 429:
                raise AIUnavailable("Google AI quota or rate limit reached. Wait a moment and try again.") from None
            if exc.code in (401, 403):
                raise AIUnavailable("The Google AI key is not permitted to use this model.") from None
            if exc.code == 404:
                raise AIUnavailable("The configured Google AI model was not found. Check the model ID.") from None
            raise AIUnavailable("Google AI could not process this request.") from None
        except (errors.APIError, httpx.HTTPError) as exc:
            last = f"{type(exc).__name__} {getattr(exc, 'code', '')}".strip()
            if attempt == 1:
                time.sleep(RETRY_PAUSE_SECONDS)  # an overloaded or flaky backend rarely recovers instantly
        except _BadOutput as exc:
            last = str(exc)
        log.warning("%s: attempt %d failed (model=%s): %s", what, attempt, model, last)
    raise AIUnavailable("Google AI did not return a usable result. Please try again.")


def generate_json(parts: Sequence[Part], schema: type[T], system_instruction: str) -> T:
    """Structured output from the text/vision model, validated strictly with Pydantic."""
    from google.genai import types

    model = get_settings().text_model
    if not get_settings().demo_mode and not model:
        raise AIUnavailable("TEXT_MODEL is not configured on the server.")
    # The wire schema drops additionalProperties (not accepted everywhere); strictness is
    # enforced locally by validating against the Pydantic class, which forbids extras.
    wire_schema = _strip_additional_properties(schema.model_json_schema())
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        response_mime_type="application/json",
        response_schema=wire_schema,
        temperature=0.2,
        thinking_config=_thinking_config(),
    )
    contents = _contents(parts)  # built once and reused if the call is retried

    def attempt() -> T:
        response = get_client().models.generate_content(model=model, contents=contents, config=config)
        text = (response.text or "").strip()
        if not text:
            raise _BadOutput("empty response")
        try:
            return schema.model_validate_json(text)
        except ValidationError as exc:
            raise _BadOutput(f"schema mismatch ({exc.error_count()} errors)") from None

    return _run("generate_json", model, attempt)


def _inline_blobs(response: Any) -> list[tuple[bytes, str]]:
    blobs = []
    for candidate in response.candidates or []:
        content = getattr(candidate, "content", None)
        for part in (getattr(content, "parts", None) or []):
            blob = getattr(part, "inline_data", None)
            if blob is not None and blob.data:
                blobs.append((blob.data, blob.mime_type or ""))
    return blobs


def generate_image(parts: Sequence[Part]) -> bytes:
    """One image from the image model, decoded to prove it is an image. Returns PNG bytes."""
    from google.genai import types

    model = get_settings().image_model
    if not get_settings().demo_mode and not model:
        raise AIUnavailable("IMAGE_MODEL is not configured on the server.")

    def attempt() -> bytes:
        response = get_client().models.generate_content(
            model=model,
            contents=_contents(parts),
            config=types.GenerateContentConfig(response_modalities=["TEXT", "IMAGE"]),
        )
        for data, mime in _inline_blobs(response):
            if mime.startswith("image/"):
                try:
                    return images.normalize_generated(data)
                except images.ImageError as exc:
                    raise _BadOutput(str(exc)) from None
        raise _BadOutput("no image in response")

    return _run("generate_image", model, attempt)


def pcm_to_wav(pcm: bytes, sample_rate: int = 24000, channels: int = 1, sample_width: int = 2) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(sample_width)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm)
    return out.getvalue()


def _audio_to_wav(data: bytes, mime: str) -> bytes:
    """Gemini TTS returns raw 16-bit PCM described by its MIME type, e.g.
    'audio/L16;codec=pcm;rate=24000'. Wrap it in a real WAV header using those values."""
    lowered = mime.lower()
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return data
    if "l16" in lowered or "pcm" in lowered:
        rate = re.search(r"rate=(\d+)", lowered)
        channels = re.search(r"channels=(\d+)", lowered)
        usable = len(data) - (len(data) % 2)
        if usable <= 0:
            raise _BadOutput("empty audio")
        return pcm_to_wav(
            data[:usable],
            sample_rate=int(rate.group(1)) if rate else 24000,
            channels=int(channels.group(1)) if channels else 1,
        )
    raise _BadOutput(f"unsupported audio type {mime!r}")


def generate_speech(text: str, voice_name: str) -> bytes:
    """Speak exactly `text` with a prebuilt Gemini voice. Returns WAV bytes."""
    from google.genai import types

    settings = get_settings()
    model = settings.tts_model
    if not settings.demo_mode and not model:
        raise AIUnavailable("TTS_MODEL is not configured on the server.")
    # This one call names its API version: speech is not offered on the SDK's default.
    version = types.HttpOptions(api_version=settings.tts_api_version) if settings.tts_api_version else None

    def attempt() -> bytes:
        response = get_client().models.generate_content(
            model=model,
            # Only the words to be spoken. Current speech models read everything they are
            # given aloud, including a style request, and do not accept a system instruction
            # (both checked live), so nothing but the approved text may be sent.
            contents=text,
            config=types.GenerateContentConfig(
                http_options=version,
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                    )
                ),
            ),
        )
        for data, mime in _inline_blobs(response):
            if mime.lower().startswith("audio/"):
                return _audio_to_wav(data, mime)
        raise _BadOutput("no audio in response")

    return _run("generate_speech", model, attempt)
