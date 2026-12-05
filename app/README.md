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
only `app/`, `static/` and `requirements.txt`. The step-by-step cloud guide is
[`DEPLOYMENT.md`](../DEPLOYMENT.md) in the repo root.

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

## How it stays fast

Every storage call on Cloud Run is a network round trip, so the design avoids them:

- **Things that never change are kept in memory**: published lessons, guides, and
  recently served photos and audio (`MEDIA_CACHE_MB`, default 48). Drafts and sessions
  are always read fresh.
- **Lists** (`/api/lessons`, `/api/sessions`, `/api/characters`) cost one listing call;
  only records that changed since the last list are downloaded.
- **Session actions** are one read and one conditional write. A concurrent change is
  still refused with 409, never overwritten.
- **Independent work runs side by side**: photo clean-up and uploads within a scan, and
  the two model calls that make a guide.
- **Speech is generated once per step and voice.** Two taps at the same moment share
  one model call; repeats are answered without touching storage.
- **Cold start**: the app is compiled into the image, and on Cloud Run the storage and
  AI connections are opened in the background at start.

All of this assumes one instance (`--max-instances 1`), which the deployment guide
already requires. After deleting bucket data by hand, deploy a new revision.

`TEXT_THINKING_BUDGET` / `TEXT_THINKING_LEVEL` can cut the wait for detection and
drafting. They are off by default and must be tried against the real model first.

## Notes for the frontend

- `/media/*` responses are cacheable for a day (`private, immutable`) and support byte
  ranges, so audio can seek and replays cost nothing. A media URL never changes content.
- `/static/*` is gzip-compressed for browsers that accept it, and browsers re-check each
  file on load (a 304 when unchanged), so a redeploy shows the new frontend at once
  without cache-busting file names. Nothing to do on your side.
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
- Optional routes (`guide-scenes`, `animate`, `jobs`) are not implemented. The guide in
  the scene and the lesson film below cover that ground without a video model.

## Scene guide and lesson film (additive to contract v2.0)

Nothing existing changed shape; these are extra fields and routes, tried live against
Google AI on 5 Dec 2026.

- **Object locations.** Detection asks for Gemini's native `box_2d` and converts it to the
  contract's `[x, y, w, h]`. Before this, every box was dropped ("No highlight").
  `POST /api/home/scans/{scan_id}/locate {label, photo_id}` returns
  `{bbox | null, source: "live" | "manual" | "unavailable"}` for an object the parent
  added by hand. It only proposes: nothing is saved until the parent confirms the scan.
- **A guide that moves.** `Character.rig` (null for sample and older guides) is
  `{width, height, sprite_url, body_url, parts[]}`. The avatar is generated in an
  arms-out pose, cut out of its background, and each limb that can be separated becomes
  its own transparent layer on the same canvas, with a normalized `pivot` (the hinge)
  and `tip` (the hand or foot). The browser turns a layer about its pivot. `parts` may
  hold fewer than four limbs, or none; then the sprite moves as one piece.
- **Lesson film.** `POST /api/lessons/{lesson_id}/film {character_id | null}` returns a
  storyboard: an intro, one scene per object the lesson uses ("This is the cup."), one per
  step, and an outro. Each scene has the photo, a `focus` box for the camera, `targets`,
  a `caption`, the `narration`, an `audio_url` and a `duration_ms`. `audio` is
  `gemini_tts` only for a published lesson with a guide (step scenes reuse the practice
  narration, so nothing is paid for twice); otherwise `browser`, or `off` when the lesson
  has audio turned off. Drafts can be previewed. Every line is parent-reviewed step text
  or a fixed sentence around a confirmed object name.
- **Kitchens.** Confirmed objects whose names touch an excluded category (stove, kettle,
  cutting board) stay in the scan with their location, but are not offered to the
  drafting model, so they are never lesson material or a landmark in a hint.

The browser side is `static/guide.js` (the puppet and its place in the photo),
`static/film.js` (the player) and `static/locate.js`; the practice and parent pages call
them from a few marked lines.

## Review, gestures, talk and child photos (additive to contract v2.0)

Again nothing existing changed shape. Tried live against Google AI on 5 Dec 2026 with the
materials in `Design/demomaterials/`.

- **Adult passcode.** Six digits, `000000` until an adult changes it. Only a salted hash
  is stored (record `admin/settings`). `POST /api/admin/unlock {passcode}` sets a signed,
  http-only `hs_admin` cookie for two hours; a wrong passcode is 401, the seventh try in
  a minute is 429. `GET /api/admin/status` → `{unlocked, default_passcode}`;
  `POST /api/admin/lock`; `POST /api/admin/passcode {current, new}`;
  `GET|PATCH /api/admin/settings {talk_enabled}`. `GET /api/app/settings` is the same
  setting, readable by the child pages.
- **What the passcode protects on the server:** approving or declining a guide, the
  settings, and everything about a photo a child sent in (`/api/admin/*` is 403 without
  the cookie). The existing parent routes (`/api/home/scans`, `/api/lessons`) are
  unchanged and are gated in the UI only, so the teammate's pages and the contract keep
  working as they were. It is a child lock for a shared tablet, not account security.
- **Every guide is reviewed.** A new `Character` has `review: "pending"`. Until an adult
  approves it, `GET /api/characters[/id]` gives the child only the name, their own
  drawing and the status (no generated picture, voice or story), and starting a session,
  a film, narration or talk with it is 409. `GET /api/admin/characters` shows everything;
  `POST /api/admin/characters/{id}/approve {motion?}` and `.../decline` decide. The
  bundled sample guide counts as approved. Lessons were already reviewed: nothing reaches
  the child before `POST /api/lessons/{id}/publish`.
- **Gesture pictures.** `Character.poses` holds up to seven cut-out pictures of the same
  cartoon (`idle, wave, point_left, point_right, think, cheer, talk`), each
  `{url, width, height, scale, foot_x}` so the browser can stack them at one size on one
  spot and swap between them. They are generated in parallel from the approved-style
  idle picture; one that fails is `null` and the browser falls back (a mirrored point, or
  idle). `Character.motion` says which way the guide moves: `"poses"` (default when the
  pictures exist), `"rig"` (the moving arms and legs from before, offered to the adult
  only when all four limbs separated cleanly) or `"still"`.
- **Talk.** `POST /api/talk` (multipart: `character_id`, optional `lesson_id`, `step_id`,
  `text`, `history`, or a short WAV as `audio`) → `{heard, reply, gesture, target,
  audio_url, source}`. One turn, not a live audio stream: the reply passes the same
  safety screen as lesson steps before it is shown or spoken, and an unsafe one is
  replaced with "A grown-up can help you with that." `target` is only ever a confirmed,
  lesson-safe object on the lesson's photos. What the child says is not stored; the
  spoken reply is cached under the guide like any other line. 403 when an adult has
  turned talking off; sample mode answers with a fixed line and never claims to have
  understood speech.
- **A child's photo.** `POST /api/requests` (multipart `photo`, optional `note`) runs the
  same scan as the parent flow and returns only `{id, photo_url, note, status}`: nothing
  Google AI found goes back to the child. `GET /api/requests` lists the child's photos.
  The adult sees them at `GET /api/admin/requests` with `scan_id`, `objects_found`,
  `scan_status` and `draft_lesson_id`, confirms the objects in the normal scan page, and
  drafts with `POST /api/lessons {scan_id, goal, kind: "tour"}`: one "find the …" step per
  safe object, by Gemini with a template fallback. The request turns `approved` (and
  carries `lesson_id`, `lesson_title`) when that lesson is published;
  `POST /api/admin/requests/{id}/decline` drops it. At most 12 photos wait at once.

Browser side, all new files: `static/adult.js` (dropdown, passcode screen, review inbox,
both settings pages), `static/talk.js`, `static/ask.js`, `static/extra-api.js` (the same
endpoints emulated for `?mock=1`, without any AI).
