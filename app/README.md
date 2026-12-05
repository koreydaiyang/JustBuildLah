# HomeSteps backend (Developer B)

One FastAPI service that serves `/`, `/static/*`, `/api/*` and `/media/*`. It implements
the Shared Integration Contract v2.0 in `Docs/`. Google is the only AI provider: every
model call goes through `app/shared/ai.py`, which uses the official `google-genai` SDK.

## Run locally

Use Python 3.12 (the container version).

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # stays in sample mode until you edit it
python -m uvicorn app.main:app --host 0.0.0.0 --port 8080
```

- `DEMO_MODE=1` (default): no key, no network. Seeds `scan_demo`, `lesson_demo` and
  `char_demo` from `static/fixtures/sample.json` if that file exists.
- `DEMO_MODE=0`: live Google AI. Set `GEMINI_API_KEY`, `TEXT_MODEL`, `IMAGE_MODEL` and
  `TTS_MODEL` in `.env`, using model IDs you have confirmed in AI Studio. No model ID is
  hardcoded; a missing one gives a readable 503 for that feature only.

## Test

```bash
python -m pytest -q tests/backend
```

Offline: temp storage, a fake HTTP transport under the real SDK, no paid calls.

## Container

```bash
docker build -t homesteps .
docker run --rm -p 8080:8080 -e DEMO_MODE=1 homesteps
```

Binds `0.0.0.0`, reads `PORT` (default 8080), one worker, non-root. The image contains
only `app/`, `static/` and `requirements.txt`.

## Cloud Run settings the operator must supply

| Variable | Source | Notes |
|---|---|---|
| `GEMINI_API_KEY` | Secret Manager | never in env files, URLs or logs |
| `DEMO_ACCESS_CODE` | Secret Manager | required, or the service is read-only |
| `DEMO_MODE` | env | `1` sample, `0` live |
| `TEXT_MODEL`, `IMAGE_MODEL`, `TTS_MODEL` | env | verified AI Studio IDs |
| `STORAGE_BACKEND=gcs`, `GCS_BUCKET`, `GCS_PREFIX` | env | required, or the service is read-only |

The runtime service account needs object read/write on the bucket (ADC, no key file).
A deployed service missing the code or GCS refuses every write and paid call with 403
and writes nothing to container disk; `/healthz`, `/` and the sample GETs still work,
which is enough for the early smoke deploy.

## Notes for the frontend

- Errors are always `{"detail": "<one readable string>"}`, including 422s.
- Creates return 201; everything else 200.
- 401 means "show the access-code screen", then `POST /api/demo/unlock {code}`.
  The cookie lasts `DEMO_SESSION_HOURS` (default 12).
- `POST /api/home/scans` adds a response header `X-HomeSteps-Detection`:
  `live` (Google AI found the objects), `manual` (sample mode, nothing was recognised)
  or `unavailable` (the model could not be reached; add objects by hand).
- `asset_status` on a character is `generated` only when Google AI made the avatar;
  otherwise the child's own drawing is the avatar and the status is `original_doodle`.
- `POST /api/narration` returns `source: "browser"` with `audio_url: null` in sample mode
  or when TTS fails; it returns 409 if the lesson has audio turned off.
- Completing an `adult_required` step without `adult_confirmed: true` is 422; a stale or
  repeated step action is 409 (refetch the session).
- Removed object ids are never reused within a scan.
- Optional routes (`guide-scenes`, `animate`, `jobs`) are not implemented.
