# HomeSteps

**Their home. Their guide. Their journey towards independence.**

HomeSteps is a web app that helps autistic children practise everyday life skills in
their own home, with a cartoon guide they drew themselves. A grown-up takes a photo of a
real place in the house, says what they want their child to learn there, and reviews the
lesson that is drafted from it. The child then practises on a tablet or phone, at their
own pace, with their guide standing inside the photo, pointing at the real things and
talking them through each step.

Built by team JustBuildLah (two developers) during a hackathon.

---

## Contents

- [Background](#background)
- [What HomeSteps does](#what-homesteps-does)
- [A walk through the app](#a-walk-through-the-app)
- [How it keeps children safe](#how-it-keeps-children-safe)
- [What is in the built-in demo](#what-is-in-the-built-in-demo)
- [What HomeSteps is not](#what-homesteps-is-not)
- [Technical details](#technical-details)

---

## Background

Many autistic children learn daily-living skills best with concrete, visual, predictable
support: one small step at a time, shown rather than only told, with no pressure to
hurry or to speak.

Most teaching material is generic. A worksheet that says "put the notebook into your
bag" shows somebody else's notebook, somebody else's bag and somebody else's room. For
a child who thinks literally, that gap matters: the skill learned on the worksheet does
not always carry over to the real desk at home.

Parents and carers already know how to close that gap. They point at the real object,
use the same short words every time, and repeat the routine patiently. That takes a lot
of time and energy, every day, for every skill.

HomeSteps is built around two ideas:

1. **Teach in the child's real environment.** Lessons are made from photos of the
   child's own home and name the actual things in them, exactly where they are.
2. **Let the child's own character do the teaching.** The child draws a guide. That
   drawing becomes a friendly cartoon that walks into the photo, points, waves and
   talks. It is the same guide in every lesson, so it becomes familiar.

The grown-up stays in charge throughout. Nothing a child sees is published without an
adult looking at it first.

The longer-term question behind the project is whether children can build the skills to
look after themselves as they grow up. Independence here includes using supports and
asking for help. It does not mean doing without them.

## What HomeSteps does

### For the child

- **A guide of their own.** Draw a character on paper or on screen. HomeSteps turns it
  into a clean cartoon with several gestures (waving, pointing, thinking, cheering,
  talking) and gives it a name and a voice.
- **Lessons set in their own home.** Each step shows the real photo with the real
  object highlighted. The guide stands in the picture and points at it.
- **Their own pace.** One short, literal instruction at a time. The child can listen
  again, ask for a hint, pause, or stop. There is no timer, no score and nothing plays
  by itself.
- **A short film of each lesson.** The guide tours the photo and names each thing
  before the practice begins.
- **Talking with the guide.** During practice the child can tap a question, type one or
  say one. The guide answers in one or two short sentences and can walk over and point
  at what it is talking about.
- **"What is in my photo?"** The child can take a photo of a place at home and send it
  in. After a grown-up has checked it, it comes back as a new lesson that introduces
  the things in that place.
- **Comfort settings.** The child can make the guide calmer or completely still, and
  turn spoken answers off.

### For the grown-up

- **Scan a place.** Upload a photo of one area of the home. HomeSteps lists what it
  can see and marks where each thing is. The grown-up corrects the names, removes
  mistakes and adds anything that was missed.
- **Say what the child should learn, in your own words.** For example "Pack my school
  bag", or "I want my child to know they should not walk near the stove and should not
  touch anything on it". The lesson is drafted from exactly that sentence, using only
  the things confirmed in the photo.
- **Two kinds of lesson.**
  - *A skill to practise*: a handful of small actions the child carries out.
  - *A keep-safe rule*: the child finds the thing in the photo and hears the rule
    about staying away from it. This is done on the screen, never at the real stove.
- **Told when the photos are not enough.** If the lesson is about something the photos
  do not show, HomeSteps says what is missing and asks for new photos (or lets the
  grown-up mark the thing by hand if it is there but was missed). What they wrote is kept.
- **Review everything.** Every step can be edited before publishing. Every new guide a
  child makes waits for approval, with a choice of how it should move. Every photo a
  child sends in goes to the grown-up first.
- **See how practice went.** A history of each session: which steps were done, where
  hints were used, and which steps an adult confirmed.
- **Be warned.** If a child says something worrying to their guide, the grown-up is
  told (see below).
- **Settings.** Change the grown-up passcode and turn talking with the guide on or off.

## A walk through the app

```mermaid
flowchart LR
  subgraph Grown-up
    A[Photo of a place at home] --> B[Confirm what is in it]
    B --> C[Say what the child should learn]
    C --> D[Review and publish the lesson]
  end
  subgraph Child
    E[Draw a guide] --> F[Cartoon guide with gestures and a voice]
    G[Send a photo and ask what is in it]
  end
  F --> R[Grown-up approves the guide]
  G --> B
  D --> P[Practice: guide inside the real photo]
  R --> P
  P --> H[Practice history for the grown-up]
```

1. **The app opens in the child's space.** The child sees their guide and the lessons
   that are ready for them.
2. **The grown-up goes to Admin** from the menu in the top-right corner and enters a
   six-digit passcode. It starts as `000000` and can be changed in Settings. Leaving
   the grown-up pages locks them again.
3. **Scan.** The grown-up uploads a photo, for example of the kitchen. The app proposes
   "wooden table, refrigerator, kitchen sink, stove…" with a box around each. The
   grown-up fixes the list and confirms it.
4. **Plan.** The grown-up answers "What do you want your child to learn here?" and
   picks reading level, language (English or Chinese), how much support to give and
   whether the guide speaks.
5. **Review.** A draft of three to six short steps appears, each tied to a real object
   in the photo. The grown-up edits anything and publishes.
6. **The child makes a guide** by drawing one. The grown-up sees the drawing next to
   the cartoon, previews how it moves, and approves it.
7. **Practice.** The child opens the lesson. The guide walks into the photo, points at
   the object for this step and says the instruction. The child taps when ready and
   moves on. Steps marked as needing a grown-up wait for one.
8. **Afterwards** the grown-up can look at the session in History.

## How it keeps children safe

- **A grown-up approves everything first.** Lessons, guides and anything made from a
  child's photo are invisible to the child until an adult has reviewed them.
- **Only what is really in the photo.** A lesson can refer only to objects the
  grown-up has confirmed. The app does not guess at things that are hidden or out of
  frame.
- **No risky tasks.** HomeSteps does not build lessons in which a child uses heat or
  cooking equipment, sharp tools, electricity, medicine, chemicals, climbs, or goes out
  alone. A request like "teach my child to fry an egg" is refused with a suggestion.
- **Keep-safe rules are the one exception, and a narrow one.** A lesson may name a
  stove or a kettle only to point it out or to say "stay away" and "do not touch". Any
  sentence that would have the child use it is rejected, including in the grown-up's
  own edits.
- **The guide stays on topic.** Its answers are short, literal and checked before they
  are shown or spoken. Anything about a risky topic is answered with "A grown-up can
  help with that."
- **Worrying words reach a grown-up.** If what a child types or says suggests they may
  hurt themselves, hurt someone, are being hurt, or are in danger, the guide gives one
  fixed, calm answer ("Please tell a grown-up you trust now") and leaves a note for
  the adults. The child's menu shows a small dot, and the grown-up is taken to the note
  as soon as they enter the passcode. Marking it as read erases the child's words.
- **Little is kept.** What a child says to the guide is not stored, except for a note
  like the one above. Speech is always optional.
- **Calm by design.** Nothing plays on its own, there are no timers or scores, motion
  can be reduced or turned off, and the app never demands speech or eye contact.

## What is in the built-in demo

A new installation does not start empty. It opens with material made in the app itself
from one drawing and one photo of a kitchen (no people in it):

- **Benni**, a guide made from a child-style drawing, with gesture pictures and a voice.
- **"Get to know the kitchen"**, an introduction to the table, refrigerator, trash can
  and counter, made from a photo "sent in by the child".
- **"Stay safe near the stove"**, a keep-safe lesson drafted from one sentence written
  by a grown-up.
- A short narrated film for each lesson.

To see the grown-up side, open the menu in the top-right corner, choose Admin and enter
`000000`.

## What HomeSteps is not

- **Not a medical or therapeutic product.** It makes no diagnosis, treatment or
  outcome claims, and it has not been evaluated with families or professionals. The
  teaching ideas it borrows (small steps, visual supports, adult-guided practice) are
  inspiration, not evidence that this app works.
- **Not a safety system.** The checks on lesson text and on what a child says are word
  lists plus an AI model's judgement. They can miss things and can flag harmless ones.
  The warning to grown-ups appears inside the app only; it does not send a message to a
  phone and cannot contact anyone.
- **Not a multi-family service.** There are no accounts. One installation is one
  shared home, and the passcode is a child lock for a shared tablet, not account
  security. Do not put real family photos on a public demo address.
- **A hackathon prototype.** It was built in a few hours and is meant to show the idea.

---

## Technical details

### Architecture

One Python service does everything: it serves the web app, the JSON API and the stored
media.

| Part | What it is |
|---|---|
| Backend | FastAPI on Python 3.12, one process, synchronous routes |
| Frontend | Plain HTML, CSS and JavaScript modules in `static/`. No framework and no build step |
| AI | Google AI only, through the official `google-genai` SDK |
| Storage | A local folder in development; a private Google Cloud Storage bucket when deployed |
| Hosting | One Google Cloud Run service (container built from the `Dockerfile`) |

Paths: `/` and `/static/*` for the app, `/api/*` for the API, `/media/*` for stored
photos, pictures and audio, `/healthz` and `/api/health` for health checks.

### How Google AI is used

Model IDs are never hard-coded; they come from the environment. Three kinds of model
are needed:

| Setting | Used for |
|---|---|
| `TEXT_MODEL` (text and vision) | Listing and locating objects in a photo, drafting lessons, describing a drawing, answering the child, hearing a short recording |
| `IMAGE_MODEL` | Turning a drawing into a cartoon and drawing its gesture pictures |
| `TTS_MODEL` | The guide's voice for narration, films and answers |

The app was tried with `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite-image` and
`gemini-3.8-flash-lite-tts` (voice `Kore`). Model line-ups change, so confirm the IDs
your key can use before relying on them.

Things worth knowing:

- Talking with the guide is turn by turn, not a live audio stream, so that every answer
  can be checked before the child hears it.
- Spoken lines are generated once and reused.
- If a model is unavailable the app degrades in a labelled way: the grown-up adds
  objects by hand, the child's own drawing is used as the guide, the browser's speech
  or plain text replaces the voice.
- Each running instance stops calling Google AI after `MAX_PAID_CALLS` calls (300 by
  default).

### Run it locally

Sample mode needs no API key and makes no network calls.

```bash
git clone <repo-url> homesteps && cd homesteps
python3.12 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # defaults to DEMO_MODE=1 (sample mode)
python -m uvicorn app.main:app --host 0.0.0.0 --port 8080
```

Open <http://localhost:8080/>. Local data is written to `data/`; delete that folder to
start again.

To use live Google AI, edit `.env`:

```ini
DEMO_MODE=0
GEMINI_API_KEY=<your key>
TEXT_MODEL=<text and vision model id>
IMAGE_MODEL=<image generation model id>
TTS_MODEL=<speech model id>
```

Keep the key in `.env` or in a secret manager only. It must never be committed, put in
a URL or sent to the browser.

The frontend can also run against a built-in mock with no backend logic by adding
`?mock=1` to the address on localhost.

### Tests

```bash
python -m pytest -q tests/backend
```

The suite is fully offline: temporary storage, a fake Google AI layer and no paid
calls. A manual browser checklist is in `tests/frontend/SMOKE.md`.

### Configuration

The most used settings (the full list is in `DEPLOYMENT.md`, Part 13):

| Variable | Default | Meaning |
|---|---|---|
| `DEMO_MODE` | `1` | `1` sample mode without AI, `0` live Google AI |
| `GEMINI_API_KEY` | blank | Gemini API key, server side only |
| `TEXT_MODEL`, `IMAGE_MODEL`, `TTS_MODEL` | blank | Model IDs |
| `TTS_VOICE` | `Kore` | Voice name |
| `STORAGE_BACKEND` | `local` | `local` or `gcs` |
| `GCS_BUCKET`, `GCS_PREFIX` | blank, `homesteps-demo` | Bucket and folder when using `gcs` |
| `MAX_PAID_CALLS` | `300` | Ceiling on AI calls per running instance |
| `SEED_DEMO` | `1` | Put the built-in demo into storage on first start |
| `DEMO_ACCESS_CODE` | blank | Optional. If set, the whole app asks for this code first |
| `PORT` | `8080` | Port the server listens on |

### Deploying

`DEPLOYMENT.md` is a step-by-step guide from a fresh clone to a checked HTTPS address
on Cloud Run: project setup, the storage bucket, the API key secret, a sample-mode
smoke deploy, the live deploy, verification, troubleshooting and clean-up.

Points to keep in mind for a public address:

- The app is open to anyone who has the link, and so are the features that cost money.
  Keep `--max-instances 1` and consider a lower `MAX_PAID_CALLS`.
- Any visitor can change the grown-up passcode. The guide explains how to reset it.
- A deployed service without a bucket runs read-only on purpose, so nothing is ever
  written to the container's disk.

### Project layout

```
app/
  main.py            application, error handling, media delivery, startup
  config.py          settings read from the environment
  parent/            scans, object confirmation, lesson drafting, review, publishing
  child/             guides, practice sessions, narration, films, talk, photo requests
  admin/             passcode, settings, reviews, alerts for grown-ups
  shared/            AI adapter, storage, image handling, safety screens, data models
  demo/              the built-in demo (records, pictures, audio)
  README.md          backend notes for developers, including every API addition
static/
  index.html, styles.css, app.js, components.js, api.js, mock.js
  pages/             home, parent, child and practice pages
  guide.js           the guide inside the photo and how it moves
  film.js            the lesson film player
  talk.js            talking with the guide
  adult.js           menu, passcode screen, reviews, settings
  aim.js             "what do you want your child to learn" and missing-photo prompts
  ask.js             "what is in my photo?" for the child
tests/
  backend/           offline test suite
  frontend/SMOKE.md  manual browser checklist
Docs/                product overview and the shared integration contract
DEPLOYMENT.md        setup and deployment guide
Dockerfile           container for Cloud Run
```

### API at a glance

All responses are JSON, and errors are always `{"detail": "..."}`. The shared contract
is in `Docs/`; additions made after it are described in `app/README.md`.

| Area | Routes |
|---|---|
| Scans | `POST /api/home/scans`, `GET` and `PATCH /api/home/scans/{id}`, `POST /api/home/scans/{id}/locate` |
| Lessons | `POST /api/lessons`, `GET /api/lessons`, `GET` and `PATCH /api/lessons/{id}`, `POST /api/lessons/{id}/publish`, `POST /api/lessons/{id}/film` |
| Guides | `POST /api/characters`, `GET /api/characters`, `GET /api/characters/{id}` |
| Practice | `POST /api/sessions`, `GET /api/sessions`, `GET /api/sessions/{id}`, `POST /api/sessions/{id}/action`, `POST /api/narration` |
| Talk | `POST /api/talk`, `GET /api/app/settings` |
| Child photos | `POST /api/requests`, `GET /api/requests` |
| Grown-up | `GET /api/admin/status`, `POST /api/admin/unlock`, `POST /api/admin/lock`, `POST /api/admin/passcode`, `GET` and `PATCH /api/admin/settings`, `GET /api/admin/characters`, `POST /api/admin/characters/{id}/approve` and `/decline`, `GET /api/admin/requests`, `POST /api/admin/requests/{id}/decline`, `GET /api/admin/alerts`, `POST /api/admin/alerts/{id}/seen` |

### Privacy and data

- Photos, drawings, generated pictures and audio are stored only in the configured
  storage (a local folder or a private bucket) and served through the app.
- No analytics and no third-party services other than Google AI and Google Cloud.
- Use staged photos without people for any public demonstration.
