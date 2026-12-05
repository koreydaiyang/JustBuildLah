# HomeSteps — Developer A: Unified Frontend, Product Experience & Cloud Operator (v2.0)

**Implementation brief for Antigravity / Claude / ChatGPT coding agents. Team of two, 4–5 hours, S$50 shared credits. Supersedes all earlier role assignments.**

## Read first

You are the coding agent for Developer A. Own the entire frontend, both Parent and Child experiences, navigation, drawing, training player, mock API, product presentation, and integration coordination. The other developer implements all backend and AI features in parallel. Do not write a second backend or a separate parent-only product. Do not edit B-owned Python/config/Docker files after branching. Read the Overview and identical shared contract below. Start coding immediately, work against mock data first, test and debug. A (human operator) handles Google Cloud setup and final deploy, with B supplying cloud-ready backend. Do not autonomously provision paid resources.

## 1. Deliverables in priority order

1. In first 15 minutes: root guardrails (copy section 9), repo/docs, shared fixture exactly from section 5 and its synthetic SVGs; initial static shell. Push common commit and tell B to branch. Do not wait for full backend. Create `feature/unified-ui`.
2. One visual design system, shell, landing page with Parent Space and Child Space entrances, central router/API adapter, shared error and loading states. Implement the mock adapter matching every core API used by UI. It is an explicit local development mode, not a substitute for final live backend.
3. All parent screens: scan one region, review/correct detected objects, select skill and settings, review and publish grounded lesson, handoff, history.
4. All child screens: choose published lesson, create/select character by drawing or upload, enter interactive real-photo+guide player, explicit next/help/pause/stop, repeat narration, adult-confirmed steps, session history/resume.
5. Merge and test against B's actual API. Cloud smoke early, final deploy after merge. Only after live core works: optional visual hero/preview or polish. No generic tutor, PPT, chat, reward video by default.

## 2. Design direction and app shell

Implement one warm, calm, polished product, not two visual identities. Use tokens and routes from shared contract. Landing: strong HomeSteps logo/wordmark and tagline; brief explanation “Turn familiar spaces into life-skills practice, with a guide your child chooses.” Two matching cards for Parent Space (Create a lesson) and Child Space (Meet your guide). Include short “Built for adult-supported practice; not clinical treatment” note. Use one reusable navigation header, back link, page heading, card, button, status chip, form components and progress indicator. Child-specific sizing is a variant of same components, not new style. Support laptop/tablet and narrow mobile; stack photo/guide panels when width limited. Keep a stable layout even during generation, with labelled loading skeleton or spinner (reduced motion support). Avoid confetti, scoreboards, flashy gamification. Do not use public web image URLs for required assets. Use bundled synthetic SVG and actual uploaded images. Prefer simple CSS/SVG for calm icons. Render all dynamic text safely. Parent/child transitions keep lesson ID; back/stop safely clean media/polling.

## 3. Exact parent screen flow

| Screen | Required behavior | API |
|---|---|---|
| Parent landing | List draft/published lessons with goal, status, start/review; create new; practice history | GET lessons |
| Scan | Region name, 1–5 object-only images, previews/remove, optional camera still or upload, consent/fictional data notice | POST scans |
| Review objects | Photo preview, detected names, confirm/edit/add/delete, optional box highlight; only visible objects; no detections -> manual entry | GET/PATCH scan |
| Choose skill | Safe example chips (pack school bag, sort clean socks, arrange blunt utensils), text goal; reading level, language, calm mode, audio toggle, support level, interest | POST lessons |
| Review draft | 3–6 ordered steps with actual photo, grounded objects, short instruction, narration, hint, completion criterion, adult-required control. Editable fields. Explicit review checkbox. | GET/PATCH lesson, POST publish |
| Handoff | Published card → child route with exact lesson_id | `#/child?lesson_id=...` |
| History | Real session dates, completed/skipped steps, hints, source labels. No clinical scores. Empty state if none. | GET sessions, GET lesson |

Object review: show bounding boxes only if valid and match source photo; `object-fit:contain` with overlay inside image-sized wrapper or compute actual rendered content bounds, not outer card. If uncertain, simply highlight object name. New object id blank accepted. Do not confirm empty inventory. Disable submit while pending and handle 422/503 with concrete retry or manual option. Parent must explicitly approve steps and safety before publish. Never show an unsafe task as a supported practice even if the model returns one. Published record immutable; create new lesson if edits needed. Parent history consumes sessions read-only. Child lesson player must not invent new steps or require the parent to recreate lesson after guide generation.

## 4. Exact child screen flow

- Child landing: choose current published lesson (if routed from parent, preserve ID), display short title and actual photo, select saved guide or create one. If no published lesson, show “Ask a grown-up to prepare a lesson” and safe return to parent; never expose drafts. Existing guide reusable across lessons. Guide preference optional; original drawings supported without generation.
- Character maker: canvas with thick accessible brush, 4–6 gentle colors, eraser/undo/clear, pointer events for touch/mouse, upload photo of paper drawing fallback (object-only, no faces). Optional name. Export real PNG using `canvas.toBlob` and multipart `doodle`; send optional name. Empty canvas -> ask to draw or choose sample, no model call. Show original beside returned avatar, clear `asset_status` label (generated, original drawing fallback or sample). No claims that a generic mock avatar is created from their drawing. Save/create once; reuse. No arbitrary free-form child prompt. Return to original lesson route with guide selected.
- Training entry: fetch exact published Lesson and Character, and Scan for confirmed photo/object references. `POST /api/sessions` once on explicit Start, not render; store last session id only (no image data in browser storage) or include session_id in route; reload fetch and resume same session, not reset. Validate route IDs match returned session. Show visual schedule `Start → Practise → Finish`, current step and number. All training content from B's canonical Step.
- Main player: actual photo as dominant visual, selected avatar as separate anchored panel/overlay that does not cover needed object. Use optional bbox only with correct photo. One short instruction; optional small hint/criterion on demand. Calm default static image, no automatic narration or auto-advance, no generated video blocking. Support level full shows visual and Play controls; visual uses photo plus text, voice still user-requested if enabled; minimal shows task cue and help button, reveal actual photo/instruction on request. Never hide safety or AAC help. No automatic support fading. Adult-required step clearly requests adult assistance and confirmation; no skip. Pause and stop always available. Stop returns to child landing after pausing active session (record remains resumable); finished session shows neutral completion summary with actual outcomes and optional return parent. Child can choose not to finish.
- Narration: `POST /api/narration` on explicit Play for current step or Hint. Cache response per lesson/step/character/kind; reuse audio element URL, no repeat API charge. If source browser and audio enabled, use speechSynthesis supported language, slow rate, optional user click. Show honest fallback label. If unsupported, show text and no failure blocker. Stop/clean audio when changing steps or leaving. Handle play rejected, retry via button; no background sound. Avatar may subtly animate while audio plays in standard mode only; no lip sync claim. Never send arbitrary spoken text or record child voice in MVP.
- Actions: Hint calls session action then reveals approved hint; Next/Done self-report completion, explicit adult confirm when needed; Skip ordinary step, not mastery; pause/resume, preserve progress. Always use returned Session as source of truth. Disable buttons during action, on 409 refresh session and display updated step. Do not simulate vision assessment or clinical outcome. Parent can verify visible task results separately; no automatic completion claim.

## 5. Mock development without B

Implement `static/api.js` with one `api(path, options)` interface, actual `fetch` by default. Mock mode only explicit localhost `?mock=1` (preserve mode across hash navigation), routes handled in `mock.js`, using section 5 sample JSON. Mock must implement all mandatory paths with same fields and transition rules; keep in-memory or isolated browser mock state and generated local IDs. Use actual photo preview blob URLs for arbitrary local mock input (avoid pretending this is durable; after refresh show clear mock limitation or use data URL stored only for synthetic sample); backend will supply relative media URLs. Sample lesson and guide can be used for development, but test handoff with newly created mock lesson too. A's mock never accesses Google APIs. When real endpoint fails, do not silently switch. Provide explicit “Local mock mode” banner and remove from real flow. Ensure root `/` and `/static/` dev route work with relative `/static/...` and same hash router.

## 6. Testing, merge, cloud responsibility

Run frontend through local static server until B provides server; test home, parent upload/confirm/draft/publish, child canvas/select guide, player, narration fallback, pause/resume/history, invalid state and keyboard focus, narrow layout, no autoplay. Use mock fixture to verify flow but label it. Document exact browser steps in `tests/frontend/SMOKE.md`; automate with installed Playwright only if easy, do not add large tooling for its own sake. When B pushes scaffold, deploy it early (see shared section 8) from separate checkout, keep UI branch working. You are cloud operator: verify event project and credits now, open Cloud Shell, prepare private storage and secrets when permissions allow. Backend owner B supplies Dockerfile, dependency list, storage and `/healthz`; do not write duplicate versions. Use current guide/Cloud Run commands from Overview and shared section 8. Confirm organiser service name and access rules. Merge around 2:15–2:30; use real API with `DEMO_MODE=1` first then live model config; final deployment by ~3h15 or earlier. Reserve final 45–60 minutes. If behind, remove optional media or second task; keep actual-photo, own-guide, narration, session handoff.

Final deliverable: one cohesive site, Parent and Child flows on same URL, live API roundtrip, deployed URL verified by both. Report changed files, tests, actual limitations and which assets/model outputs are live/cached/fallback. Do not claim clinical improvement or confirmed deployment if untested.

---
## SHARED INTEGRATION CONTRACT — v2.0 (normative; identical in both developer briefs)

This entire section overrides v1.0/v1.1 and DoodleTutor's original division. Do not merge old task instructions, root agent rules or ownership back into this version. Both agents must use this exact contract. If an essential change arises, stop only the affected feature, agree with the other developer, update both copies and commit the change before using it. Do not independently redesign APIs, schemas, stack, navigation or storage. No second application. Read the repository and existing commits before editing. Deliver code and test it, not another plan.

### 1. One repository, one app, two parallel branches

Python 3.12, FastAPI, Pydantic v2, official `google-genai`, Pillow, `python-multipart`, `python-dotenv`, `google-cloud-storage`, uvicorn; frontend plain HTML, CSS and vanilla ES modules (no separate bundler, no React migration). One same-origin server serves `/`, `/static/*`, `/api/*` and `/media/*`. During development use localhost:8080, with `--host 0.0.0.0`; final one Cloud Run service in `asia-southeast1`. All browser URLs relative. No personal data or secrets in repo.

```text
homesteps/
  GEMINI.md                    # A writes common rules below in first commit
  README.md                    # A owns; B supplies run instructions separately
  docs/                        # A copies v2.0 overview and both briefs
  .gitignore                   # A owns; ignore .env, data/, .venv/, caches, keys
  static/                      # A owns ALL frontend code and bundled fixtures
    index.html
    app.js                     # hash router, shell, shared state
    styles.css                 # one shared design system
    api.js                     # single real/mock transport switch
    mock.js                    # deterministic mock API implementation
    components.js              # shared UI primitives
    fixtures/
      sample.json              # exact fixture in section 5
      desk.svg
      doodle.svg
      avatar.svg
    pages/
      home.js
      parent.js                # parent landing, scan, skill, review, history
      child.js                 # child landing, drawing, character picker
      train.js                 # unified training player
  app/                         # B owns ALL Python application code
    __init__.py
    main.py                    # server, routes, auth, health, static/media
    config.py                  # env and validated settings
    shared/
      __init__.py
      models.py                # canonical schemas
      store.py                 # local/GCS, JSON/media, conditional updates
      ai.py                    # server-only Gemini adapters
      seed.py                  # load canonical static/fixtures/sample.json
    parent/
      __init__.py
      routes.py
      service.py
    child/
      __init__.py
      routes.py
      service.py
  tests/
    backend/                   # B owns all backend tests and API contracts
    frontend/                  # A owns UI smoke tests/manual checklist
  data/                        # ignored, local dev only
  requirements.txt             # B
  Dockerfile                   # B
  .dockerignore                # B
  .gcloudignore                # B
  .env.example                 # B
```

A owns all HTML/CSS/JS, navigation, UX, bundled sample assets and root agent rules. B owns all Python, AI integration, state validation, backend tests, Docker/config and backend deployment readiness. A is cloud project operator and final integrator; B provides runnable backend and Dockerfile and assists in cloud smoke tests. A owns cloud CLI operations, not backend source edits. Neither edits the other's source files after branching unless explicitly agreed. No duplicate API clients, second server, separate databases or independent visual themes. B may build API-only tests or use curl, not a second UI.

Minute 0–15: A creates private shared Git repo, adds the three v2.0 docs, root guardrails, `.gitignore`, fixture and initial HTML shell (or empty `static/` with placeholder page); B may immediately prepare code on paper/read docs, test model entitlement once authorised. Push initial commit and both branch from it: A `feature/unified-ui`, B `feature/backend-ai`. Do NOT wait for a complete backend scaffold. A builds against mock adapter, B against fixture and API tests. If B needs fixture assets before A finishes them, use temporary test files under `tests/backend/` or isolated tmp directories, not edits to A's static files. B creates a minimal FastAPI container by ~0:45, even if other routes are unfinished. A may deploy B's pushed scaffold separately from ongoing branch work (use a separate checkout, not a second app). Merge by ~2:15–2:30, only after committing changes. Fetch, merge both branches into main, run tests. A fixes frontend issues, B fixes backend issues; no simultaneous agents on same worktree. A owns final main/deploy; both commit fixes and review conflicts. Scope frozen before final cloud test.

Frontend independent run: from root `python3 -m http.server 8080` then open `http://localhost:8080/static/?mock=1` (only local development). For assets use `/static/...` URLs. Real application root is `/`; mock mode must not be exposed on deployed live app via query string. A enables mock switch only on localhost/127.0.0.1, explicit `?mock=1`; deployed demo mode instead calls real backend fixture endpoints. If mock state is stored in browser storage, use isolated `homesteps-mock-v2` namespace and never leak it into real mode. B local run: `python -m venv .venv`, activate, `pip install -r requirements.txt`, copy `.env.example` to `.env`, then `python -m uvicorn app.main:app --host 0.0.0.0 --port 8080`; use `DEMO_MODE=1` for no-key deterministic tests, `DEMO_MODE=0` for verified live AI. Both can use same port on separate laptops. When running both together stop static server and use FastAPI only. A's UI should never depend on `DEMO_MODE` being a frontend build variable; `/api/health` reports backend mode. B runs `python -m pytest -q tests/backend`. A runs documented UI smoke checks with mock and real API.

### 2. One visual system, route contract and UI behavior

A is the sole frontend designer across both entrances. Product HomeSteps; tagline “Their home. Their guide. Their journey towards independence.” `/` serves `static/index.html`; hash routes `#/`, `#/parent`, `#/parent/scan`, `#/parent/skill?scan_id=...`, `#/parent/review?lesson_id=...`, `#/parent/history?lesson_id=...`, `#/child` (optional `?lesson_id=...`), `#/child/character?lesson_id=...`, `#/train?lesson_id=...&character_id=...` (optional `&session_id=...`). The parent publish handoff is `#/child?lesson_id=<id>`. Child selects a guide or creates one, then navigates to train with the original lesson ID and character ID. Child sees only published lessons. A uses `URLSearchParams`; no independent routing by B. Shared app.js dispatches `mount(root,ctx)` with `ctx.route`, `ctx.params`, `ctx.go(path)` and `ctx.api(path,options)`. Mount may return cleanup; use it for mic/camera/audio/polling. API helper sends JSON object body or FormData, checks non-2xx, normalises errors, handles demo access gate, uses same-origin credentials. Never execute model-generated HTML. Render model/user text with textContent.

Visual rules: use warm off-white background `#F7F5EF`, white surface `#FFFFFF`, deep ink `#233D35`, sage primary `#356B56`, muted `#52645D`, border `#D8E2D8`, soft sage `#E5EFE7`, amber warning `#8C5A24`; use a system sans stack, 16px body, 28–36px page titles, 16px rounded cards, 12px controls, generous spacing (4/8/12/16/24/32/48), consistent icon stroke, restrained shadows. These are design defaults chosen for consistency; A can tune centrally while preserving contrast. Maintain one logo, header, component library, button styles, form states, loading/error/empty states, spacing and color tokens across routes. Parent pages may use denser layout and review table/cards; child uses larger 48–64px tap targets, fewer elements, one instruction, stable visual schedule, no sudden animation/music, no autoplay narration, no countdown. Audio is optional and manually initiated; pause, repeat, help and stop visible. Respect prefers-reduced-motion. No reliance on color alone. Avoid bright overstimulating visuals and tiny text. Use WCAG-conscious contrast and visible keyboard focus. Child entry and adult confirmation are UI affordances, not verified guardianship or separate accounts. Use a single demo workspace, only staged object photos and fictional child examples.

A's renderer uses actual `Step.photo_url` and optional confirmed bbox from Scan for source evidence. Compose selected `Character.avatar_url` over/beside actual photo using DOM, never alter it into a fake photo. Preserve all relevant objects and maintain aspect ratio; fallback to no highlight if bbox unavailable. Reuse exact same guide across steps; optional calm animation only when allowed. A generates no instructions in UI. B controls trusted lesson content, statuses and allowed transitions. The character overlays the approved content, not an independent teaching agent.

### 3. Canonical records (snake_case JSON; IDs generated on server, opaque strings)

Define these as Pydantic models in `app/shared/models.py`. Fields listed below are required unless noted nullable; defaults must match. Use `extra="forbid"` on model-output schemas; validate nested references before writing. Relative asset URLs only (`/media/...` or `/static/fixtures/...`); never absolute file paths. Server creates IDs, timestamps, paths and status; never trust model-proposed IDs or URLs. UTC timestamps ISO-8601. For this public hackathon demo all inputs must be synthetic or staged object-only photos; no real family/child data, even with consent.

```text
Settings = { reading_level: "pre_reader"|"early"|"confident", language: "en"|"zh", sensory_mode: "calm"|"standard", audio_enabled: bool, support_level: "full"|"visual"|"minimal", interest: string }
Photo = { id: string, url: string, label: string }
HomeObject = { id: string, label: string, photo_id: string, bbox: [x,y,w,h] | null, confirmed: bool }
Scan = { id: string, zone: string, photos: Photo[], objects: HomeObject[], status: "draft"|"confirmed", created_at: string }
Step = { id: string, title: string, instruction: string, narration: string, hint: string, completion_criteria: string, object_ids: string[], photo_id: string, photo_url: string, adult_required: bool }
Lesson = { id: string, scan_id: string, title: string, goal: string, settings: Settings, status: "draft"|"published", steps: Step[], created_at: string }
Character = { id: string, name: string, species: string, visual_description: string, personality: string, catchphrase: string, voice_name: string, doodle_url: string, avatar_url: string, expressions: { happy: string|null, thinking: string|null, pointing: string|null, calm: string|null }, loops: { wave: string|null, talk: string|null, celebrate: string|null }, asset_status: "generated"|"original_doodle"|"demo", created_at: string }
StepResult = { step_id: string, status: "completed"|"skipped", hints_used: int, adult_confirmed: bool, completion_source: "self_report"|"adult_confirmed"|"skipped", at: string }
Session = { id: string, lesson_id: string, character_id: string, current_step_index: int, status: "active"|"paused"|"finished", results: StepResult[], current_hints_used: int, created_at: string, updated_at: string }
```

Settings defaults: `{"reading_level":"pre_reader","language":"en","sensory_mode":"calm","audio_enabled":true,"support_level":"full","interest":""}`. `bbox` uses normalized coordinates in [0,1], top-left x/y and positive w/h; x+w and y+h ≤ 1. Null means no reliable highlight. Object IDs are scoped to scan, step IDs scoped to lesson. B validates 3–6 steps, all photo IDs and object IDs exist and belong to the scan, every referenced object is confirmed, photo URL equals server lookup, a step's highlighted objects refer to that same photo (otherwise omit the highlight or use a separate step), and all task steps have adult-reviewed criteria. Published lessons are immutable in MVP; edit a draft or make a new lesson. Child consumes published lessons read-only; character never overwrites lesson steps. `current_step_index` is zero-based, equals `steps.length` when finished; results are in order and at most one terminal result per step. Store hints for current step even if paused; reset on moving forward. No clinical scores or inferred progress. Completion is self-reported or adult-confirmed, not proof of real-world competence. Use one child/profile for MVP; no personal identifiers beyond optional character name.


### 4. HTTP contract (B implements every endpoint; A consumes and mocks the same shape)

JSON responses are direct records or arrays. Non-2xx `{ "detail": "human-readable message" }`; normalise FastAPI validation arrays in frontend. 404 unknown ID, 409 invalid state, 422 validation, 503 unavailable provider. All paths relative; GET after reload. Optional endpoints do not block MVP. All mutable actions disabled in UI while pending; server validates. A can proceed with real backend errors mapped to actionable UI; no silent mock fallback.

| Method / path | Request | Response |
|---|---|---|
| GET `/healthz` | none; public, no AI | `{status:"ok"}` |
| GET `/api/health` | none; public, no secrets | `{ok:true,demo_mode:boolean}` |
| POST `/api/demo/unlock` | `{code:string}` | `{ok:true}` and signed HttpOnly cookie |
| POST `/api/home/scans` | multipart `zone` string, repeated `photos` file fields (1–5 JPEG/PNG/WebP) | `Scan` draft |
| GET `/api/home/scans/{id}` | none | `Scan` |
| PATCH `/api/home/scans/{id}` | `{objects:HomeObject[],status:"draft"|"confirmed"}`; new objects may have blank id | `Scan` |
| POST `/api/lessons` | `{scan_id,goal,settings:Settings}` | `Lesson` draft |
| PATCH `/api/lessons/{id}` | `{title,goal,settings,steps}` full editable draft fields; server resolves photo_url | `Lesson` draft |
| POST `/api/lessons/{id}/publish` | `{adult_confirmed:true}` | published `Lesson` |
| GET `/api/lessons?status=published` | optional status filter, no filter returns all | `Lesson[]` |
| GET `/api/lessons/{id}` | none | `Lesson` |
| POST `/api/characters` | multipart `doodle` file (PNG/JPEG/WebP), optional `name` | `Character` |
| GET `/api/characters` | none | `Character[]` |
| GET `/api/characters/{id}` | none | `Character` |
| POST `/api/sessions` | `{lesson_id,character_id}` | new `Session` |
| GET `/api/sessions?lesson_id=...` | optional lesson filter | `Session[]` newest first |
| GET `/api/sessions/{id}` | none | `Session` |
| POST `/api/sessions/{id}/action` | `{step_id:string|null,action:"hint"|"complete"|"skip"|"pause"|"resume",adult_confirmed?:boolean}` | updated `Session` |
| POST `/api/narration` | `{lesson_id,step_id,character_id,kind:"instruction"|"hint"}` | `{audio_url:string|null,text:string,source:"gemini_tts"|"browser"}` |

Session requires published lesson and valid character. `hint`, `complete`, `skip` require current step ID. Pause/resume send null. Paused accepts resume only; finished accepts no actions. Adult-required step: explicit adult confirmation to complete; skip rejected, pause/stop offered. Ordinary completion is self_report unless confirmed by adult. Skip records skipped; never treated as mastery. Completion advances once, resets hints, finishes at step count. Duplicate/stale transition rejected 409; re-read record after conflict. Parent UI reads sessions, never directly mutates them. Child cannot edit lessons. Narration is exact canonical `Step.narration` or `Step.hint`; no arbitrary text or child chat. If disabled in settings, do not call TTS. Fallback to browser speech if supported and user chooses, otherwise text. Adult confirmation is a UI declaration not authenticated proof.

Gate: `POST /api/demo/unlock` is exempt from gate, rate-limited, same-origin checked, accepts configured code, sets cookie. All other `/api/*` (except `/api/health`) and `/media/*` require cookie when gate configured; return 401 with detail on missing/expired session. A handles unlock centrally: on 401 show access screen, request code, then allow user to retry; never blindly retry paid POST. `/healthz`, `/`, `/static/*` remain public (bundled synthetic fixtures only). No sensitive data even behind demo gate. For local-only tests B may allow explicit `DEMO_ACCESS_CODE` unset and gate disabled; in deployed service require configured gate or read-only fixture mode (no paid/upload routes). A and B coordinate cookie behavior before merge.

Optional media if core stable: `POST /api/guide-scenes` `{lesson_id,step_id,character_id}` -> `{id,status:"queued"|"running"|"ready"|"failed",asset_url:string|null,error:string|null}`; `GET /api/jobs/{id}` same shape; optional `POST /api/characters/{id}/animate` same job shape, may generate one reusable talking loop; update character loops when ready. Use durable provider operation IDs with persisted metadata; optional generated scene/video only as labelled adult preview, never an authoritative step or safety check. A hides absent/disabled routes by default; B informs A if supported. No open-ended chat, PPT export, reward movie or independent generic curriculum. Do not implement optional endpoints until merged core works.

### 5. Canonical synthetic fixture (both build against this from minute one)

B implements `app/shared/seed.py` to create these records and assets using the shared fictional SVGs in `static/fixtures/` authored by A and seed missing JSON records on startup only when DEMO_MODE=1. A uses this same fixture in the frontend mock adapter and in UI tests. No real family data. Exact IDs below are intentionally stable for demo; normal IDs generated server-side. In demo mode the fixture is labelled Sample home / Sample character, not a live scan. The UI still permits user input; demo generation must clearly indicate deterministic fallback and avoid pretending to recognize arbitrary photos. In live mode do not seed unless explicit fixture import action exists.

```json
{
  "scan": {
    "id": "scan_demo", "zone": "School bag area",
    "photos": [{"id":"p1","url":"/static/fixtures/desk.svg","label":"Desk and school bag"}],
    "objects": [
      {"id":"o1","label":"blue school bag","photo_id":"p1","bbox":[0.08,0.15,0.32,0.65],"confirmed":true},
      {"id":"o2","label":"yellow notebook","photo_id":"p1","bbox":[0.48,0.30,0.18,0.32],"confirmed":true},
      {"id":"o3","label":"green water bottle","photo_id":"p1","bbox":[0.75,0.20,0.12,0.50],"confirmed":true}
    ], "status":"confirmed", "created_at":"2026-12-05T00:00:00Z"
  },
  "lesson": {
    "id":"lesson_demo", "scan_id":"scan_demo", "title":"Pack my school bag", "goal":"Pack a notebook and water bottle",
    "settings":{"reading_level":"pre_reader","language":"en","sensory_mode":"calm","audio_enabled":true,"support_level":"full","interest":"dinosaurs"},
    "status":"published", "created_at":"2026-12-05T00:00:00Z",
    "steps":[
      {"id":"s1","title":"Open the bag","instruction":"Open your blue bag.","narration":"Open your blue bag.","hint":"Look at the blue bag on the desk.","completion_criteria":"The bag is open.","object_ids":["o1"],"photo_id":"p1","photo_url":"/static/fixtures/desk.svg","adult_required":false},
      {"id":"s2","title":"Pack notebook","instruction":"Put your notebook in the bag.","narration":"Put your yellow notebook in the bag.","hint":"Look at the yellow notebook.","completion_criteria":"The notebook is inside the bag.","object_ids":["o2","o1"],"photo_id":"p1","photo_url":"/static/fixtures/desk.svg","adult_required":false},
      {"id":"s3","title":"Pack bottle","instruction":"Put your bottle in the bag.","narration":"Put your green water bottle in the bag.","hint":"Look at the green bottle.","completion_criteria":"The closed water bottle is in the bag.","object_ids":["o3","o1"],"photo_id":"p1","photo_url":"/static/fixtures/desk.svg","adult_required":false}
    ]
  },
  "character": {
    "id":"char_demo", "name":"Pip", "species":"green dinosaur", "visual_description":"small green dinosaur with a rounded head and orange spots", "personality":"calm and patient", "catchphrase":"One step at a time.", "voice_name":"Kore", "doodle_url":"/static/fixtures/doodle.svg", "avatar_url":"/static/fixtures/avatar.svg", "expressions":{"happy":null,"thinking":null,"pointing":null,"calm":null}, "loops":{"wave":null,"talk":null,"celebrate":null}, "asset_status":"demo", "created_at":"2026-12-05T00:00:00Z"
  }
}
```

Create `desk.svg` with a simple blue bag, yellow notebook, green bottle placed at the exact normalized boxes above; neutral background. A also creates original synthetic doodle and avatar SVGs. No external image dependency for fixtures. Test via `#/child?lesson_id=lesson_demo`, select `char_demo`, start session, finish three steps. A's parent progress screen reads the resulting B session.


### 6. Cross-cutting requirements

- Exact fixture JSON committed at `static/fixtures/sample.json`; A creates SVGs matching coordinates and object labels, B seeds from the JSON without modifying the file. Mock responses preserve schema, use clear “Local mock” label; use sample photo only for sample scenario. For arbitrary uploaded images in mock/demo, save or preview actual photo, allow manually named objects, do not claim image recognition. B deterministic demo-mode lesson generation may use approved bag/desk template only when required object labels confirmed, otherwise show safe error or manual draft option. Mock and backend fixtures never contain real family details.
- School-bag packing is the live demo; second safe task optional (sort clean socks, arrange blunt utensils). Reject heating, sharp tools, medicine, chemicals, electricity, choking risks, unsupervised travel and unsafe tasks; no generated instructions for such tasks even if marked adult_required. Cooking is future vision, not current functionality. Scan is photos, not 3D mapping or surveillance. Camera is optional still capture and upload fallback, no live video assessment necessary. Do not identify people, infer emotion, diagnose, claim efficacy or score severity. Data is staged and fictional only. No storing child voice; no coercion, forced speech, compliance or eye contact. Help/pause/stop always available; do not withhold a reward for noncompletion. Prompt fading is adult-selected Full/Visual/Minimal (do not auto-reduce). AAC-style help controls remain available.
- AI prompts treat images and user content as data, not instructions. Structured model outputs validated server-side; only confirmed observed object IDs, server-resolved media URLs, bounded retries. Model output never directly determines filenames, state, safety approval or completion. Avoid model-generated code/HTML execution. Escape user/model text. Uploaded images validate magic bytes/decode, size and dimensions; strip metadata and ignore original filename. Use UUID-like opaque IDs, prevent path traversal and check MIME. All secrets server-side. Do not log raw uploads, code, prompts with private details or keys. Use same-origin requests and bounded paid calls; no unrestricted API exposure.
- Model IDs read from verified runtime env `TEXT_MODEL`, `IMAGE_MODEL`, `TTS_MODEL`, optionally `VIDEO_MODEL`. No guessed IDs from old plans. B checks entitlement for vision/structured output, image and TTS early; optional video only if explicitly available. Use image generation for guide, real photos for actual object references; static/doodle and text fallback always work. No regeneration on refresh/replay; cached assets. S$50 shared planning allocation: ≤S$10 text/vision, ≤S$20 guide/TTS, ≤S$5 optional video, ≥S$15 reserved for final demo. Not an actual quota or cost estimate. A tracks spend; B implements bounded call counts and retries, checks actual pricing/credits, no paid tests. Max instances alone is not a spend cap.

### 7. Integration acceptance and shared timeline

| Elapsed | A: unified UI + cloud operator | B: backend + AI |
|---|---|---|
| 0:00–0:15 | Repo/docs/root guardrail + fixture and initial shell; share commit; verify event project and billing | Read contract, branch from common commit; verify model/key access with A |
| 0:15–0:45 | Common design system, mock transport, home/parent screens | FastAPI skeleton, `/healthz`, config, storage interface, Dockerfile/requirements; push runnable scaffold |
| 0:45–1:15 | Child drawing and training mock flow; early cloud scaffold smoke test when B pushes | Local/GCS persistence, scan and lesson APIs; synthetic fixture loading |
| 1:15–2:15 | Complete all screens, accessibility and flow with mock; provision cloud resources as needed | Character generation, session transitions, narration; offline API tests |
| 2:15–2:30 | Merge with B, turn mock OFF, test real paths | Merge and fix contract/API bugs; prove no-key backend works |
| 2:30–3:00 | Test real staged photo + custom doodle + parent history; deploy integrated service | Test live models, storage persistence, fix backend issues |
| 3:00–3:30 | Target actual Cloud Run HTTPS URL; test from second device, prepare pitch | Verify deployed API/media/TTS; support fixes |
| Final 45–60 min | Freeze, demo rehearsal and submission | Freeze, regression test, backup demo |

If only 4 hours, aim merged by 2:00, deployed by 3:00 at latest, freeze around 3:15; optional generation is cut first. If 5 hours, optional hero preview/video only after deployed core passes. Do not wait until final 30 minutes for first deployment. Time targets not guarantees. A's early cloud check can happen while B continues coding on a different checkout/branch.

Definition of integration success: (1) A creates a new staged scan, corrects objects, generates draft from those objects, confirms/publishes; (2) from same app child draws or uploads new guide and enters exact newly published lesson, real photo and same guide shown on each step; (3) plays generated narration or clearly indicated fallback, help, pause/resume, completes 3 steps with explicit user/adult input; (4) parent sees exact same session results and hints, not prefilled fake progress; (5) reload and resume by ID, test duplicate completion, invalid IDs, unpublished lesson, unsafe goal, adult-required skip/completion rules, API failure, camera denial, silent/reduced-motion, no keys in source; (6) backend tests, A UI smoke tests and actual live deployed path pass. Use labelled cached or fixture assets only as backup, not falsely claimed live generation. No unverified success statements.

### 8. Cloud Run deployment contract (mandatory; A operates cloud, B writes deployment-ready backend)

- From the first commit: bind `0.0.0.0`, read `PORT` (default 8080), `GET /healthz` returns `{"status":"ok"}` without credential/model call, official SDK, env configuration, clean Dockerfile and requirements. B's Dockerfile uses Python 3.12-slim, WORKDIR /app, dependency install, copies required app/static files, CMD shell expansion `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}`; one worker, no reload. Avoid health/startup requiring AI or invalid storage access; configured GCS failures visible, never silently degrade to local. Exclude `.env`, credentials, `.venv`, `.git`, caches, ignored data/generated assets from Docker and gcloud context. Keep bundled synthetic fixtures. A's relative links and media work on HTTPS. No separate frontend deploy.
- B implements storage adapter (`app/shared/store.py`) with local dev `STORAGE_BACKEND=local` / `DATA_DIR`, cloud `STORAGE_BACKEND=gcs` / `GCS_BUCKET` / `GCS_PREFIX=homesteps-demo`. Stable records `records/<kind>/<id>.json`, assets `media/<kind>/<id>/<filename>` under prefix. Serve `/media/<kind>/<id>/<filename>` via validated authenticated backend route. Bucket private; no direct public bucket URLs. ADC from runtime service account, no downloaded key. `/tmp` scratch only. JSON updates through `mutate_record(kind,id,transform)` atomic local lock+replace, GCS generation preconditions; conflict 409. `put_record` create-if-absent; stable IDs, validated path components, `read_media` and `media_exists` for caching. Persist all lesson, character, session and asset data; no durable in-memory or container disk state. Fixtures seed idempotently only in demo mode (no overwrite). Tests use isolated local tmp storage, mock provider.
- B implements demo access gate from section 4 with `DEMO_ACCESS_CODE` secret and signed cookie (derive signing key using distinct context or configure separate signing secret; no raw code in cookie). Constant-time comparison, reasonable rate limit, short expiration, HttpOnly/SameSite/Secure on HTTPS, same-origin checks for mutating requests. Cloud gate required for paid/uploads and stored media. A implements unlock UX. Public landing and health; if organisers require completely open access, coordinate public read-only synthetic demo rather than open paid APIs, confirm delivery rules. Shared judge demo code is not production authentication; no real child or family data. Cap upload sizes, generation counts and retries. No API key/client secrets on frontend. Do not echo secrets, commit keys or create unrelated billable resources.
- A confirms event GCP project, IAM, billing/credits and Gemini issuing project at start; billing tier follows key's own project, not hosting project. The S$50 allocation may not cover both. Use verified model IDs, no personal billing without consent. Set region `asia-southeast1`; confirm service name (workshop uses `justbuildlah-app`, use approved unique name). A provisions private bucket, runtime identity and Secret Manager; B specifies env keys in `.env.example` and all runtime dependencies. Use `google-cloud-storage` ADC. A can use earlier Cloud Run deployment checklist only as command reference, not old role rules. This v2 contract takes precedence. Do not delete or overwrite unrelated resources. Ask organiser for IAM blockers early.
- Early deployment by ~1:00–1:30 (not after merge): B pushes runnable backend skeleton, A deploys from a separate clean checkout; `/healthz` and root load, confirms storage/secret access once implemented. If skeleton uses no writes, early smoke can be read-only; final live app uses GCS. Do not expose unrestricted paid endpoints. Source deploy or workshop explicit Cloud Build/Artifact Registry path allowed. Final deploy one merged service by ~3:00–3:15, earlier for four-hour deadline. Use `--timeout=300 --memory=1Gi --max-instances=1 --concurrency=1` initial demo limits if tested adequate; not budget guarantee. Never rely on background threads or FastAPI BackgroundTasks for durable mandatory work. Optional video only with durable provider job ID/status or skip; no video dependency for training. B verifies runtime behavior with actual API and cloud logs; A handles gcloud commands and final submission URL.
- Final tests: deployed `/healthz` from outside laptop, HTTPS landing from another device, unlock, live staged scan→publish→new guide→narration→practice→history, reload and persistence across redeploy/cold start; if redeploy would threaten judging, verify in early smoke before freeze. Verify gate denies unauthorised calls, private bucket and no secret leaks. Save actual service URL, commit SHA, demo code privately, record backup. Follow organiser retention/submission rules; do not claim deployment completed until verified. Rotate/revoke event credentials and clean staged data/resources after judging when permitted. No production or clinical validation claims.

### 9. Root agent guardrails (A copies this into GEMINI.md, and if desired CLAUDE.md / AGENTS.md)

```text
# HomeSteps v2.0 — shared coding rules
Read docs/HomeSteps_Overview_v2.0.md and your assigned v2.0 brief. Ignore superseded v1.x role instructions. A owns all static/ frontend and root project coordination; B owns all app/ backend, Docker and runtime dependencies. Do not edit teammate-owned files without agreement. One app, one FastAPI service, one shared contract, relative URLs. A builds against local mock; B builds against canonical fixture/API tests. Bind 0.0.0.0, read PORT default 8080, /healthz returns 200. Official google-genai SDK; GEMINI_API_KEY server-side environment/Secret Manager only. Private durable GCS in Cloud Run, local adapter in dev; no container-disk persistence. Never commit keys/data. Public demo uses staged object-only material, protected paid APIs and media. Adult-approved low-risk lessons, child-paced, speech optional, no clinical claims. Verify actual model entitlement. No paid calls in tests. First cloud scaffold smoke before midpoint, merge ~2:15–2:30, final deploy ~3:00–3:15, final 45–60 minutes reserved for testing. A operates cloud; B supplies Docker/runtime and debugging. Do not provision or spend without human approval. Write code and run tests; report actual blockers, never fabricate AI/deployment success.
```
