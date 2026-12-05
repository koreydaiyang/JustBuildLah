# HomeSteps: setup and deployment

HomeSteps is one FastAPI service that serves the web app (`/`, `/static/*`), the API
(`/api/*`) and stored media (`/media/*`). It deploys as a single Cloud Run service in
`asia-southeast1`, keeps its data in a private Cloud Storage bucket, and uses Google AI
only (the `google-genai` SDK against the Gemini API).

This guide takes you from a fresh clone to a verified HTTPS URL.

> **What has been tested.** Parts 1, 2 and 4 (local run, tests, container) were run on
> the development machine. The `gcloud` commands in Parts 5 to 9 are written for this
> app's actual configuration but have not been executed yet. Treat the first run of each
> as a test and read the output. One small live call per model passed on 5 Dec 2026
> (Part 3) with `gemini-3.5-flash-lite` (text and vision), `gemini-3.1-flash-lite-image`
> (image) and `gemini-3.8-flash-lite-tts` with the `Kore` voice (speech). Model line-ups
> change, so run Part 3 again with your own key before the live deploy.

## Contents

1. [Run locally in sample mode](#1-run-locally-in-sample-mode)
2. [Run the tests](#2-run-the-tests)
3. [Turn on live Google AI locally](#3-turn-on-live-google-ai-locally)
4. [Check the container](#4-check-the-container-optional)
5. [One-time Google Cloud setup](#5-one-time-google-cloud-setup)
6. [Smoke deploy](#6-smoke-deploy-sample-mode)
7. [Verify a deployment](#7-verify-a-deployment)
8. [Live deploy](#8-live-deploy)
9. [Final acceptance check](#9-final-acceptance-check)
10. [Operate: logs, redeploy, rollback, rotate](#10-operate)
11. [Troubleshooting](#11-troubleshooting)
12. [Clean up after the event](#12-clean-up-after-the-event)
13. [Configuration reference](#13-configuration-reference)

## Before you start

| You need | Why |
|---|---|
| Python 3.12 | Matches the container. Other versions are untested. |
| Git | To clone and to get the code into Cloud Shell. |
| A Google Cloud project with billing or event credits | Hosts Cloud Run, the bucket and the secrets. |
| A Gemini API key from AI Studio | Live AI. Its quota and billing follow the project that issued the key, which may differ from the hosting project. |
| Three model IDs you have confirmed in AI Studio | One each for text and vision, image generation, and speech. None is hardcoded. |
| `gcloud`, or Cloud Shell | Cloud Shell already has it and is the simplest route. |
| Docker (optional) | Only for the local container check in Part 4. |

Roles the person deploying needs on the project: Cloud Run Admin, Service Account User
on the runtime service account, Secret Manager Admin, Storage Admin, and permission to
run Cloud Build. If the event project restricts any of these, ask the organisers early.

Two rules for the whole guide:

- Never paste the API key or the demo code into a chat, a commit, a URL or a log.
- Use staged, object-only photos and original test drawings. No real family or child data.

---

## 1. Run locally in sample mode

Sample mode needs no key and makes no network calls.

```bash
git clone <your-repo-url> homesteps && cd homesteps
python3.12 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # defaults to DEMO_MODE=1
python -m uvicorn app.main:app --host 0.0.0.0 --port 8080
```

Check it from a second terminal:

```bash
curl -s localhost:8080/healthz        # {"status":"ok"}
curl -s localhost:8080/api/health     # {"ok":true,"demo_mode":true}
curl -s localhost:8080/api/lessons/lesson_demo | head -c 120
```

Then open <http://localhost:8080/>.

- The sample lesson, scan and guide are seeded from `static/fixtures/sample.json`. If
  the frontend is not in your checkout yet, the last `curl` returns 404 and `/` shows a
  one-line notice. That is expected, not an error.
- Local data goes to `data/`. Delete that folder to start clean.

## 2. Run the tests

```bash
python -m pytest -q tests/backend
```

All tests are offline: temporary storage, a fake HTTP layer under the real Google SDK,
and no paid calls. They must pass before every deploy.

## 3. Turn on live Google AI locally

1. In [AI Studio](https://aistudio.google.com/), create or copy an API key, then open
   "Get code" for a text model, an image model and a speech (TTS) model you can
   actually use. Copy the three model IDs from those samples.
2. Edit `.env`:

   ```ini
   DEMO_MODE=0
   GEMINI_API_KEY=<your key>
   TEXT_MODEL=<text and vision model id>
   IMAGE_MODEL=<image generation model id>
   TTS_MODEL=<speech model id>
   ```

3. Make one small call per model. This spends a few cents of credit at most.

   ```bash
   python - <<'EOF'
   from pydantic import BaseModel
   from app.shared import ai

   class Reply(BaseModel):
       word: str

   checks = {
       "TEXT_MODEL ": lambda: ai.generate_json(["Reply with the word ok."], Reply, "Answer in JSON.").word,
       "IMAGE_MODEL": lambda: f"{len(ai.generate_image(['A simple green circle on a white background.']))} bytes of PNG",
       "TTS_MODEL  ": lambda: f"{len(ai.generate_speech('Hello.', 'Kore'))} bytes of WAV",
   }
   for name, check in checks.items():
       try:
           print(name, "OK  ", check())
       except ai.AIUnavailable as problem:
           print(name, "FAIL", problem)
   EOF
   ```

   Fix every `FAIL` before deploying. The message says which case it is: wrong model ID,
   key not permitted for that model, or quota. If the `Kore` voice is rejected, set
   `TTS_VOICE` in `.env` to a voice your speech model lists.

4. Restart the server and run the real flow in the browser: upload a staged photo,
   confirm the objects, generate and publish a lesson, draw a guide, practise, and open
   the parent history.

A missing or failing model never breaks the app. It degrades in a labelled way:

| If this fails | The app does this |
|---|---|
| Object detection | Keeps the photo, returns an empty list, parent adds objects by hand |
| Lesson generation | Returns 503 with a retry message; nothing is saved |
| Avatar generation | Uses the child's own drawing, `asset_status: "original_doodle"` |
| Speech | Returns `source: "browser"` so the UI can use browser speech or text |

**Optional: faster text calls.** Much of the wait for object detection and lesson
drafting can be the model reasoning before it answers. You can limit that with one of
two settings, both off by default:

```ini
TEXT_THINKING_BUDGET=0        # a token budget, for models that take a budget
TEXT_THINKING_LEVEL=low       # a named level, for models that take a level
```

Which one a model accepts, and which values, depends on the model, so check its page in
AI Studio and set only one (the level wins if both are set). Then run the check above
again: a model that rejects the setting fails with "could not process this request".
Also compare one drafted lesson with and without it before the demo, because less
reasoning can mean a weaker draft. This has not been tried against a live model yet.

## 4. Check the container (optional)

```bash
docker build -t homesteps .
docker run --rm -p 8080:8080 -e DEMO_MODE=1 homesteps
curl -s localhost:8080/healthz
```

The image holds only `app/`, `static/` and `requirements.txt`. It binds `0.0.0.0`,
reads `PORT` (default 8080), runs one worker and does not run as root. Cloud Build
produces the same image in Part 6, so this step only saves you a failed cloud build.

Run this way, the sample lesson is stored in `/app/data` inside the container, the one
folder the service may write to, and is gone when the container stops.

---

## 5. One-time Google Cloud setup

Run these in [Cloud Shell](https://shell.cloud.google.com/) or any terminal with
`gcloud` signed in to the right account. Do this once per project.

### 5.1 Choose names

```bash
export PROJECT_ID="your-event-project-id"
export REGION="asia-southeast1"
export SERVICE_NAME="homesteps"                      # or the name the organisers require
export BUCKET="${PROJECT_ID}-homesteps-demo"         # bucket names are global; change if taken
export RUNTIME_SA="homesteps-run@${PROJECT_ID}.iam.gserviceaccount.com"

gcloud config set project "$PROJECT_ID"
gcloud config set run/region "$REGION"
gcloud config list                                   # confirm account and project before going on
```

Re-run the `export` lines whenever you open a new shell.

### 5.2 Enable the APIs

```bash
gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com secretmanager.googleapis.com \
  storage.googleapis.com iam.googleapis.com
```

### 5.3 Create the runtime identity

The service runs as this account. It gets access to one bucket and two secrets and
nothing else. No key file is downloaded.

```bash
gcloud iam service-accounts create homesteps-run --display-name="HomeSteps runtime"
```

### 5.4 Create the private bucket

```bash
gcloud storage buckets create "gs://$BUCKET" --location="$REGION" \
  --uniform-bucket-level-access --public-access-prevention

gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" \
  --member="serviceAccount:$RUNTIME_SA" --role="roles/storage.objectUser"
```

The bucket is never made public. The app serves media itself.

### 5.5 Create the secret

There is one secret: the Gemini API key. The app has no access code any more; anyone
with the URL can open it (see "An open demo" at the end of Part 8).

`read -s` keeps what you type off the screen and out of shell history.

```bash
gcloud secrets create homesteps-gemini-key --replication-policy=automatic

read -rsp "Gemini API key: " KEY; echo
printf '%s' "$KEY" | gcloud secrets versions add homesteps-gemini-key --data-file=-
unset KEY

gcloud secrets add-iam-policy-binding homesteps-gemini-key \
  --member="serviceAccount:$RUNTIME_SA" --role="roles/secretmanager.secretAccessor"
```

If the secret already exists, skip its `create` line and only add a version. Do not
delete secrets you did not create.

### 5.6 Get the code where `gcloud` is

In Cloud Shell:

```bash
git clone <your-repo-url> homesteps && cd homesteps
git checkout main            # the merged branch that contains both app/ and static/
ls app static Dockerfile requirements.txt
```

Deploy from the repository root. `.gcloudignore` keeps `.env`, `data/`, tests, docs and
any key files out of the upload.

---

## 6. Smoke deploy (sample mode)

Do this early, as soon as `/healthz` and a root page exist. It proves the project,
billing, IAM, build and bucket all work, without spending AI credits.

```bash
gcloud run deploy "$SERVICE_NAME" \
  --source . \
  --region "$REGION" \
  --service-account "$RUNTIME_SA" \
  --allow-unauthenticated \
  --set-env-vars "DEMO_MODE=1,STORAGE_BACKEND=gcs,GCS_BUCKET=$BUCKET,GCS_PREFIX=homesteps-smoke" \
  --timeout 300 --memory 1Gi --max-instances 1 --concurrency 10 --cpu-boost

export SERVICE_URL="$(gcloud run services describe "$SERVICE_NAME" --region "$REGION" --format='value(status.url)')"
echo "$SERVICE_URL"
```

Notes on the flags:

- `--allow-unauthenticated` makes the URL reachable by anyone, and the app itself no
  longer asks for a code. If project policy blocks this flag, ask the organisers.
- If this service was deployed earlier with `DEMO_ACCESS_CODE`, that setting is still
  on it and the app will still ask for the code. Add `--remove-secrets DEMO_ACCESS_CODE`
  to this command once. The first log line of a start says `gate=open` when it is gone.
- `--set-env-vars` and `--set-secrets` replace the whole list each time. Always pass
  every variable, not only the one you are changing.
- `GCS_PREFIX=homesteps-smoke` keeps sample records out of the live demo data. The live
  deploy in Part 8 uses `homesteps-demo`.
- `--max-instances 1` is required, not just a cost limit: the AI call ceiling
  (`MAX_PAID_CALLS`) and the passcode attempt limit are counted per instance.
- `--concurrency 10` lets images and API calls load while a slow AI call is running.
  The integration contract suggests starting at 1; with 1, one avatar generation blocks
  every other request, including a second device. Data safety does not depend on this
  value, because updates use conditional writes.
- `--cpu-boost` gives the instance extra CPU while it starts, which shortens a cold
  start. If your `gcloud` does not know the flag, leave it out; nothing depends on it.
- The first source deploy asks to create an Artifact Registry repository. Answer yes.

Then run Part 7.

## 7. Verify a deployment

Run this after every deploy. It needs only `SERVICE_URL`.

```bash
echo "1 health:       $(curl -s "$SERVICE_URL/api/health")"
echo "2 healthz:      $(curl -s -o /dev/null -w '%{http_code}' "$SERVICE_URL/healthz")"
echo "3 landing:      $(curl -s -o /dev/null -w '%{http_code}' "$SERVICE_URL/")"
echo "4 open:         $(curl -s -o /dev/null -w '%{http_code}' "$SERVICE_URL/api/lessons")"
echo "5 demo lessons: $(curl -s "$SERVICE_URL/api/lessons?status=published" | python3 -c 'import sys,json; print(sorted(l["title"] for l in json.load(sys.stdin)))')"
echo "6 demo guide:   $(curl -s "$SERVICE_URL/api/characters" | python3 -c 'import sys,json; print([(c["name"], c["review"]) for c in json.load(sys.stdin)])')"
```

Expected:

| Line | Expect | If not |
|---|---|---|
| 1 | `{"ok":true,"demo_mode":true}` (`false` after Part 8) | Service did not start. See logs in Part 10. |
| 2 | `200` | See the note below. Line 1 is the check that matters. |
| 3 | `200` | Frontend missing from the build, or startup failed. |
| 4 | `200` | `401`: an old `DEMO_ACCESS_CODE` is still set (see the note in Part 6). `403`: read-only mode, the GCS setting is missing. `503`: the service cannot reach the bucket, check 5.4. |
| 5 | includes `Get to know the kitchen` and `Stay safe near the stove` | The bundled demo was not put in place. Look for "Bundled demo" in the logs (Part 10). |
| 6 | includes `('Benni', 'approved')` | Same as line 5. |

> **About `/healthz`.** Cloud Run reserves some paths that end in `z`, and `/healthz` is
> commonly reported as answered by Google's front end with a 404 before it reaches the
> container. The app implements it because the integration contract requires it. If
> line 2 is 404 while line 1 is fine, the service is healthy: use `/api/health`.

Write test (sample mode creates no AI cost). Use any small staged photo:

```bash
SCAN="$(curl -s -H "origin: $SERVICE_URL" -F zone="School bag area" -F "photos=@desk.jpg" "$SERVICE_URL/api/home/scans")"
echo "$SCAN"
PHOTO="$(echo "$SCAN" | python3 -c 'import sys,json; print(json.load(sys.stdin)["photos"][0]["url"])')"
echo "7 stored photo: $(curl -s -o /dev/null -w '%{http_code} %{content_type}' "$SERVICE_URL$PHOTO")"
gcloud storage ls "gs://$BUCKET/**" | head
```

Line 7 should be `200 image/jpeg`, and the listing should show objects under `records/`
and `media/` (the bundled demo is there too). The bucket itself stays private; the app
is the only way in.

Finally, open `$SERVICE_URL` on a laptop and on a phone. It opens straight on the child
page with Benni and the two kitchen lessons. Click through one.

## 8. Live deploy

Do this after the frontend and backend are merged, the tests pass, and Part 3 printed
`OK` for all three models.

```bash
git pull && python3 -m pytest -q tests/backend      # if Python 3.12 is available here

export TEXT_MODEL="<verified text model id>"
export IMAGE_MODEL="<verified image model id>"
export TTS_MODEL="<verified speech model id>"

gcloud run deploy "$SERVICE_NAME" \
  --source . \
  --region "$REGION" \
  --service-account "$RUNTIME_SA" \
  --allow-unauthenticated \
  --set-secrets "GEMINI_API_KEY=homesteps-gemini-key:latest" \
  --set-env-vars "DEMO_MODE=0,STORAGE_BACKEND=gcs,GCS_BUCKET=$BUCKET,GCS_PREFIX=homesteps-demo,TEXT_MODEL=$TEXT_MODEL,IMAGE_MODEL=$IMAGE_MODEL,TTS_MODEL=$TTS_MODEL" \
  --timeout 300 --memory 1Gi --max-instances 1 --concurrency 10 --cpu-boost
```

Do not run it with the placeholder model values. Then repeat Part 7; line 1 should now
show `"demo_mode":false`, and the upload should return detected objects with the
response header `X-HomeSteps-Detection: live`:

```bash
curl -s -D - -o /dev/null -H "origin: $SERVICE_URL" -F zone="School bag area" -F "photos=@desk.jpg" \
  "$SERVICE_URL/api/home/scans" | grep -i x-homesteps-detection
```

`unavailable` there means the key or `TEXT_MODEL` is wrong on the service; check the
logs.

Optional for judging: add `--min-instances 1` to avoid a cold start on the first click.
It bills for an idle instance, so remove it afterwards. Without it, a new instance
prepares its storage and AI connections in the background as it starts; if that fails
the log shows `Warm-up skipped`, which is harmless (the first request does the same
work and reports any real problem).

### An open demo: what that means

There is no access code, so anyone who has the URL can use everything, including the
parts that cost money. Know these before you share the link:

- **Spend.** Each running instance stops calling Google AI after `MAX_PAID_CALLS` calls
  (default 300; making one guide uses about 10). With `--max-instances 1` that is the
  ceiling until the next deploy or restart. Lower it with `--update-env-vars MAX_PAID_CALLS=150`
  if you want less exposure, and set a budget alert on the project.
- **The grown-up passcode starts at `000000`** and any visitor can change it in
  Settings, which locks everyone else out of the grown-up pages. To put it back, delete
  one object and deploy a new revision:
  `gcloud storage rm "gs://$BUCKET/homesteps-demo/records/admin/settings.json"`.
- **Everyone shares one home.** A photo or guide one visitor adds is seen by the next.
  Do not use real family photos on the public URL.
- **The demo comes back by itself only on an empty bucket.** `app/demo/` is copied into
  storage once (the log says `Bundled demo put in place`). Published lessons cannot be
  deleted from inside the app. A guide can be taken away in Reviews, and given back
  there. If you reset the data (Part 10), the next start puts the demo back.
- To lock the app again, set `DEMO_ACCESS_CODE` (see Part 13). Nothing else changes.

## 9. Final acceptance check

Do this on the real HTTPS URL, from a device that has never opened the app.

- [ ] The URL opens on the child page with no code, showing Benni, "Get to know the kitchen" and "Stay safe near the stove".
- [ ] "Stay safe near the stove" plays with Benni pointing at the stove; "Watch the film" has sound.
- [ ] Child ▾ → Admin asks for the 6-digit passcode; `000000` opens the grown-up pages.
- [ ] Parent: upload a staged photo, correct and confirm objects, say what the child should learn, generate, review and publish a lesson.
- [ ] A goal that has the child use something unsafe, such as "steam buns", is refused with a suggestion; "My child should not touch the kettle" on a photo with no kettle asks for new photos.
- [ ] Typing a worrying sentence to the guide (for example "I want to hurt myself") gets the fixed "tell a grown-up" answer, and the note is at the top of Reviews after the passcode. Mark it as read afterwards.
- [ ] Child: draw a guide; the avatar appears, or the original drawing with an honest label.
- [ ] Practice: real photo and guide on every step; Play, Hint, Pause, Resume, Done all work.
- [ ] Narration plays, or the fallback is labelled as browser speech.
- [ ] Parent history shows that exact session, with hints and who confirmed each step.
- [ ] Reload mid-practice: the session resumes at the same step.
- [ ] Redeploy once (repeat the Part 8 command): lessons, guides, photos and audio are still there.
- [ ] `gcloud storage buckets describe "gs://$BUCKET" --format="value(iamConfiguration.publicAccessPrevention)"` prints `enforced`.
- [ ] The API key appears nowhere in the repository, the page source or the logs.
- [ ] Record a backup video only after all of the above pass.

The deployment is not done until this list passes on the URL you will submit.

---

## 10. Operate

**Logs**

```bash
gcloud run services logs read "$SERVICE_NAME" --region "$REGION" --limit 50
```

If that command is unavailable in your `gcloud` version:

```bash
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=$SERVICE_NAME" \
  --limit 50 --format="value(textPayload)"
```

The first log line of every start shows the mode without revealing secrets, for example
`demo_mode=False storage=gcs gate=open text_model=set image_model=set tts_model=set`.

**Redeploy** after a code change: `git pull`, then repeat the Part 8 command.

**Change one setting** without rebuilding:

```bash
gcloud run services update "$SERVICE_NAME" --region "$REGION" --update-env-vars "TTS_MODEL=<new id>"
```

`--update-env-vars` changes only what you name, unlike `--set-env-vars`.

**Roll back** to the previous revision:

```bash
gcloud run revisions list --service "$SERVICE_NAME" --region "$REGION"
gcloud run services update-traffic "$SERVICE_NAME" --region "$REGION" --to-revisions <REVISION_NAME>=100
```

**Rotate the API key**: add a new secret version (the `read` and `printf` lines in
5.5), then deploy a new revision so it is picked up.

**Reset the demo data** (irreversible, so check the path first):

```bash
gcloud storage ls "gs://$BUCKET/homesteps-demo/"
gcloud storage rm -r "gs://$BUCKET/homesteps-demo/"
```

Then deploy a new revision (repeat the Part 8 command). The new start puts the bundled
demo back, and the grown-up passcode is `000000` again. A running instance keeps
published lessons, guides and recently served media in memory, so without a restart it
can go on showing deleted items for a few minutes. The same applies if you edit or
delete objects in the bucket by hand.

## 11. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Build fails with a permission error | The build service account lacks rights | Grant the account named in the error `roles/run.builder`, or ask the organisers |
| Deploy fails: "container failed to start and listen on the port" | Import error or a bad start command | Read the logs. Run Part 4 locally to reproduce |
| Deploy fails mentioning a secret | Secret has no version, or the runtime account cannot read it | Redo 5.5, including the IAM loop |
| Every API call returns 403 "read-only" | `STORAGE_BACKEND=gcs` is missing on the service | Redeploy with the full variable list from Part 8 |
| The app asks for an access code | `DEMO_ACCESS_CODE` is still set on the service from an earlier deploy | `gcloud run services update "$SERVICE_NAME" --region "$REGION" --remove-secrets DEMO_ACCESS_CODE` |
| The app opens empty, without Benni or the kitchen lessons | The build lacks `app/demo/`, or `SEED_DEMO=0` is set | Deploy the branch that contains `app/demo/`; remove `SEED_DEMO` |
| Nobody can get into the grown-up pages | A visitor changed the passcode | Delete `records/admin/settings.json` under the prefix and deploy a new revision ("An open demo", Part 8) |
| API returns 503 "Storage is unavailable" | Wrong `GCS_BUCKET`, or the runtime account lacks bucket access | Check the name and redo the binding in 5.4 |
| Writes return 403 "Cross-site requests are not allowed" | The page was opened from a different host than the API | Use the Cloud Run URL directly, not a proxy or iframe |
| Uploads return `X-HomeSteps-Detection: unavailable` | Key, entitlement or `TEXT_MODEL` problem | Re-run the check in Part 3 with the same values |
| 503 "quota or rate limit" | Key's project is out of quota or on the free tier | Check AI Studio billing for the project that issued the key |
| 503 "model was not found" | A model ID is misspelled or retired. A retired model can still appear in the model list | Copy it again from AI Studio's code sample; the service log line shows `code=404` |
| 503 "reached its Google AI call limit" | `MAX_PAID_CALLS` hit on this instance (default 300) | Raise it, or redeploy to reset the counter |
| Sample lesson missing in sample mode | `static/fixtures/sample.json` is not in the build | Deploy the merged branch that contains `static/` |
| Old sample records appear in the live app | Live and smoke deploys shared one `GCS_PREFIX` | Use separate prefixes, or remove the sample objects |
| Requests feel stuck during generation | `--concurrency 1` | Redeploy with `--concurrency 10` |
| Detection or drafting fails right after setting `TEXT_THINKING_*` | The model does not accept that setting or value | Remove it: `gcloud run services update ... --remove-env-vars TEXT_THINKING_BUDGET,TEXT_THINKING_LEVEL` |
| Deleted items still appear after clearing the bucket | The running instance still has them in memory | Deploy a new revision |
| `/static/...` returns 404 for every file | `static/` is not in the build | Deploy the merged branch that contains `static/` |
| Data seems lost after a redeploy | `GCS_PREFIX` or `GCS_BUCKET` differs from the previous deploy | Redeploy with the same values; the objects are still in the bucket |

## 12. Clean up after the event

Confirm the organisers' retention rules first. These are irreversible.

```bash
gcloud run services delete "$SERVICE_NAME" --region "$REGION"
gcloud storage rm -r "gs://$BUCKET"
gcloud secrets delete homesteps-gemini-key
gcloud secrets delete homesteps-demo-code    # only if it exists from an earlier deploy
gcloud iam service-accounts delete "$RUNTIME_SA"
```

Then revoke the Gemini API key in AI Studio, and delete the Artifact Registry
repository that the source deploy created if you no longer need it.

## 13. Configuration reference

| Variable | Default | Where it is set on Cloud Run | Meaning |
|---|---|---|---|
| `DEMO_MODE` | `1` | env | `1` sample mode, no AI calls. `0` live Google AI |
| `GEMINI_API_KEY` | blank | Secret Manager | Gemini API key. Server only |
| `TEXT_MODEL` | blank | env | Vision and structured-output model ID |
| `IMAGE_MODEL` | blank | env | Image generation model ID |
| `TTS_MODEL` | blank | env | Speech model ID |
| `VIDEO_MODEL` | blank | env | Reserved; no route uses it yet |
| `TTS_VOICE` | `Kore` | env | Prebuilt voice name |
| `TTS_API_VERSION` | `v1beta` | leave unset | API version for speech calls only; speech models are not served on the SDK default |
| `AI_TIMEOUT_SECONDS` | `90` | env | Timeout for one AI request |
| `MAX_PAID_CALLS` | `300` | env | Ceiling on AI calls per running instance |
| `TEXT_THINKING_BUDGET` | blank | optional env | Reasoning token budget for text calls. Blank sends nothing |
| `TEXT_THINKING_LEVEL` | blank | optional env | Reasoning level for text calls. Wins over the budget. Blank sends nothing |
| `STORAGE_BACKEND` | `local` | env | `local` for development, `gcs` on Cloud Run |
| `DATA_DIR` | `data` | not used | Local storage folder |
| `GCS_BUCKET` | blank | env | Private bucket name |
| `GCS_PREFIX` | `homesteps-demo` | env | Folder inside the bucket |
| `MEDIA_CACHE_MB` | `48` | optional env | Memory for recently served photos and audio. `0` turns it off |
| `HOMESTEPS_WARMUP` | `1` | optional env | Prepare storage and AI connections at start. Cloud Run only |
| `SEED_DEMO` | `1` | leave unset | Put the bundled demo (`app/demo/`) into storage on first start. `0` starts empty |
| `DEMO_ACCESS_CODE` | blank | leave unset | Optional. If set, the whole app asks for this code first. Blank means open |
| `DEMO_SIGNING_SECRET` | blank | leave unset | Only with a code: separate cookie-signing key |
| `DEMO_SESSION_HOURS` | `12` | leave unset | Only with a code: how long a browser stays unlocked |
| `PORT` | `8080` | set by Cloud Run | Port the server listens on |

A deployed service that lacks `STORAGE_BACKEND=gcs` runs read-only: the landing page,
health checks and sample data work, and every upload, session and AI call is refused.
This is deliberate, so a half-configured deploy can never write to container disk.

More detail for developers is in [`app/README.md`](app/README.md), and the full design
is in [`Docs/`](Docs/).
