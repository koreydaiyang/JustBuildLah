"""Exercises app/shared/ai.py through the real google-genai SDK, with the HTTP layer
replaced by an in-process fake. No network, no key, no cost."""

import base64
import io
import json
import wave

import httpx
import pytest
from google import genai
from google.genai import types
from PIL import Image

from app import config
from app.shared import ai
from app.shared.models import CharacterDescription, DetectionResult

LIVE_ENV = {
    "HOMESTEPS_SKIP_DOTENV": "1", "DEMO_MODE": "0", "GEMINI_API_KEY": "unit-test-key",
    "TEXT_MODEL": "text-model-under-test", "IMAGE_MODEL": "image-model-under-test",
    "TTS_MODEL": "tts-model-under-test", "MAX_PAID_CALLS": "300", "AI_TIMEOUT_SECONDS": "5",
}


def _body(request) -> dict:
    """Request JSON with keys folded to one spelling: the SDK mixes camelCase and
    snake_case, and the Gemini API accepts both."""

    def fold(node):
        if isinstance(node, dict):
            return {key.replace("_", "").lower(): fold(value) for key, value in node.items()}
        if isinstance(node, list):
            return [fold(value) for value in node]
        return node

    return fold(json.loads(request.content))


def _text_reply(text):
    return {"candidates": [{"content": {"role": "model", "parts": [{"text": text}]}, "finishReason": "STOP"}]}


def _blob_reply(data: bytes, mime: str):
    part = {"inlineData": {"mimeType": mime, "data": base64.b64encode(data).decode()}}
    return {"candidates": [{"content": {"role": "model", "parts": [part]}, "finishReason": "STOP"}]}


@pytest.fixture
def google(monkeypatch):
    """Returns (requests, replies): queue replies, inspect what the SDK tried to send."""
    for key, value in LIVE_ENV.items():
        monkeypatch.setenv(key, value)
    config.reset_settings()
    requests, replies = [], []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        status, body = replies.pop(0)
        return httpx.Response(status, json=body)

    transport = httpx.Client(transport=httpx.MockTransport(handler))
    ai.reset_client(genai.Client(api_key="unit-test-key", http_options=types.HttpOptions(timeout=5000, httpx_client=transport)))
    yield requests, replies
    ai.reset_client()
    config.reset_settings()


def test_structured_output_request_and_strict_validation(google):
    requests, replies = google
    replies.append((200, _text_reply('{"objects":[{"label":"bag","photo_index":0,"box_2d":null}]}')))
    result = ai.generate_json(["PHOTO 0", (b"jpeg-bytes", "image/jpeg")], DetectionResult, "system text")
    assert isinstance(result, DetectionResult) and result.objects[0].label == "bag"

    request = requests[0]
    assert request.url.host == "generativelanguage.googleapis.com"  # Google's Gemini API, nothing else
    assert "/models/text-model-under-test:generateContent" in request.url.path
    assert request.headers["x-goog-api-key"] == "unit-test-key"
    assert "unit-test-key" not in str(request.url)  # the key is never placed in a URL
    body = _body(request)
    assert body["systeminstruction"]["parts"][0]["text"] == "system text"
    assert body["generationconfig"]["responsemimetype"] == "application/json"
    assert "additionalproperties" not in json.dumps(body)
    assert body["generationconfig"]["responseschema"]["properties"]["objects"]["type"].lower() == "array"
    parts = body["contents"][0]["parts"]
    assert parts[0]["text"] == "PHOTO 0" and parts[1]["inlinedata"]["mimetype"] == "image/jpeg"


def test_schema_mismatch_gets_one_retry_then_fails(google):
    requests, replies = google
    replies += [(200, _text_reply('{"objects":"not a list"}')), (200, _text_reply('{"objects":[]}'))]
    assert ai.generate_json(["x"], DetectionResult, "s").objects == []
    assert len(requests) == 2

    replies += [(200, _text_reply("not json")), (200, _text_reply('{"objects":[],"extra_field":1}'))]
    with pytest.raises(ai.AIUnavailable):
        ai.generate_json(["x"], DetectionResult, "s")  # unknown fields are forbidden locally
    assert len(requests) == 4  # bounded: never a third attempt


def test_server_errors_retry_once_but_client_errors_do_not(google):
    requests, replies = google
    replies += [(503, {"error": {"code": 503, "message": "overloaded", "status": "UNAVAILABLE"}}), (200, _text_reply('{"objects":[]}'))]
    assert ai.generate_json(["x"], DetectionResult, "s").objects == []
    assert len(requests) == 2

    for status, name, fragment in (
        (429, "RESOURCE_EXHAUSTED", "quota"),
        (403, "PERMISSION_DENIED", "not permitted"),
        (404, "NOT_FOUND", "model was not found"),
        (400, "INVALID_ARGUMENT", "could not process"),
    ):
        before = len(requests)
        replies.append((status, {"error": {"code": status, "message": "secret-internal-detail", "status": name}}))
        with pytest.raises(ai.AIUnavailable) as caught:
            ai.generate_json(["x"], DetectionResult, "s")
        assert fragment in str(caught.value) and "secret-internal-detail" not in str(caught.value)
        assert len(requests) == before + 1  # quota, permission and billing errors are never retried


def test_image_generation_is_decoded_and_normalised(google):
    requests, replies = google
    source = io.BytesIO()
    Image.new("RGB", (2048, 1024), (10, 200, 90)).save(source, format="JPEG")
    replies.append((200, _blob_reply(source.getvalue(), "image/jpeg")))
    png = ai.generate_image(["make a guide", (b"doodle", "image/png")])
    image = Image.open(io.BytesIO(png))
    assert image.format == "PNG" and max(image.size) == 1024
    body = _body(requests[0])
    assert "image-model-under-test" in requests[0].url.path
    assert set(body["generationconfig"]["responsemodalities"]) == {"TEXT", "IMAGE"}
    assert body["contents"][0]["parts"][1]["inlinedata"]["mimetype"] == "image/png"

    replies += [(200, _text_reply("I cannot draw that.")), (200, _blob_reply(b"not an image", "image/png"))]
    with pytest.raises(ai.AIUnavailable):
        ai.generate_image(["make a guide"])


def test_speech_pcm_is_wrapped_as_a_real_wav(google):
    requests, replies = google
    pcm = b"\x10\x00\x20\x00" * 1200
    replies.append((200, _blob_reply(pcm, "audio/L16;codec=pcm;rate=24000")))
    wav_bytes = ai.generate_speech("Open your blue bag.", "Kore")
    with wave.open(io.BytesIO(wav_bytes)) as wav:
        assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (24000, 1, 2)
        assert wav.readframes(wav.getnframes()) == pcm
    body = _body(requests[0])
    assert "tts-model-under-test" in requests[0].url.path
    # Speech is only served on v1beta; the same client still carries the key in a header.
    assert requests[0].url.path.startswith("/v1beta/models/")
    assert requests[0].headers["x-goog-api-key"] == "unit-test-key" and "unit-test-key" not in str(requests[0].url)
    assert body["generationconfig"]["responsemodalities"] == ["AUDIO"]
    assert body["generationconfig"]["speechconfig"]["voiceconfig"]["prebuiltvoiceconfig"]["voicename"] == "Kore"
    # Exactly the approved words and nothing else: the speech model reads aloud whatever
    # it is sent (a style request was spoken to the child in a live test), and it rejects
    # system instructions.
    assert [part["text"] for part in body["contents"][0]["parts"]] == ["Open your blue bag."]
    assert len(body["contents"]) == 1 and "systeminstruction" not in body

    replies.append((200, _blob_reply(b"\x01\x00" * 100, "audio/L16;rate=16000")))
    with wave.open(io.BytesIO(ai.generate_speech("Hi.", "Kore"))) as wav:
        assert wav.getframerate() == 16000  # the rate comes from the response, not an assumption

    replies += [(200, _blob_reply(b"ID3mp3", "audio/mpeg")), (200, _text_reply("no audio"))]
    with pytest.raises(ai.AIUnavailable):
        ai.generate_speech("Hi.", "Kore")


def test_call_ceiling_stops_spending(google, monkeypatch):
    requests, replies = google
    monkeypatch.setenv("MAX_PAID_CALLS", "2")
    config.reset_settings()
    replies += [(200, _text_reply('{"objects":[]}'))] * 3
    ai.generate_json(["x"], DetectionResult, "s")
    ai.generate_json(["x"], DetectionResult, "s")
    with pytest.raises(ai.AIUnavailable) as caught:
        ai.generate_json(["x"], DetectionResult, "s")
    assert "call limit" in str(caught.value) and len(requests) == 2 and ai.calls_made() == 2


def test_no_call_without_key_model_or_in_sample_mode(monkeypatch):
    def configure(**env):
        for key, value in {**LIVE_ENV, **env}.items():
            monkeypatch.setenv(key, value)
        config.reset_settings()
        ai.reset_client()

    configure(DEMO_MODE="1")
    with pytest.raises(ai.AIUnavailable, match="Sample mode"):
        ai.generate_json(["x"], CharacterDescription, "s")
    configure(GEMINI_API_KEY="")
    with pytest.raises(ai.AIUnavailable, match="GEMINI_API_KEY"):
        ai.generate_speech("Hi.", "Kore")
    for function, args, variable in (
        (ai.generate_json, (["x"], CharacterDescription, "s"), "TEXT_MODEL"),
        (ai.generate_image, (["x"],), "IMAGE_MODEL"),
        (ai.generate_speech, ("Hi.", "Kore"), "TTS_MODEL"),
    ):
        configure(**{variable: ""})
        with pytest.raises(ai.AIUnavailable, match=variable):
            function(*args)
    config.reset_settings()
    ai.reset_client()
