# HomeSteps — Cloud Run quick deployment checklist

Based on JustBuildLah Cloud Run Workshop, pages 1–5 and 14–19. This is a suggested HomeSteps-specific runbook, not executed commands. Use the actual event-sponsored project and verified API key. Do not assume the S$50 AI credits cover hosting. A owns deployment; B works locally. The developer v1.1 contract takes precedence for application internals.

## Now (before feature development)

1. Both use the same repository/scaffold, v1.1 brief and GEMINI.md. A creates the shared storage adapter interface, Dockerfile, health route, and fixture. B branches and never accesses local data files directly.
2. Sign into AI Studio and Cloud Console with the intended personal Gmail account. Confirm the event Cloud project ID, billing/credit access, IAM permissions and model availability. API key quota follows its issuing project, not the hosting project. An unbilled free-tier key may work for some models but may not support image/audio/video generation. Do not link your own card without intending to pay.
3. Open Cloud Shell. Confirm project before commands below. Do not delete existing secrets or overwrite existing services unless you own them.

```bash
export PROJECT_ID='YOUR_EVENT_PROJECT_ID'
export REGION=asia-southeast1
export SERVICE_NAME=justbuildlah-app  # use agreed event name; confirm no unrelated service uses it
export BUCKET="${PROJECT_ID}-homesteps-demo" # bucket names are globally unique; choose another if necessary
export RUNTIME_SA="homesteps-run@${PROJECT_ID}.iam.gserviceaccount.com"
gcloud config set project "$PROJECT_ID"
gcloud config set run/region "$REGION"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com secretmanager.googleapis.com storage.googleapis.com iam.googleapis.com
```

4. Provision once (requires event IAM permissions; ask organiser for help if blocked). Reuse existing intended resources instead of recreating them. The following uses a dedicated runtime identity, private bucket and two dedicated secrets. Keep the bucket private, use no downloaded service account key. Do not echo secrets or paste into coding agent chat.

```bash
gcloud iam service-accounts create homesteps-run --display-name='HomeSteps runtime'
gcloud storage buckets create "gs://$BUCKET" --location="$REGION" --uniform-bucket-level-access --public-access-prevention
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" --member="serviceAccount:$RUNTIME_SA" --role=roles/storage.objectUser
gcloud secrets create homesteps-gemini-key --replication-policy=automatic
gcloud secrets create homesteps-demo-code --replication-policy=automatic
read -rsp 'Gemini API key: ' KEY; echo
printf '%s' "$KEY" | gcloud secrets versions add homesteps-gemini-key --data-file=-
unset KEY
read -rsp 'Strong shared judge demo code: ' CODE; echo
printf '%s' "$CODE" | gcloud secrets versions add homesteps-demo-code --data-file=-
unset CODE
for SECRET in homesteps-gemini-key homesteps-demo-code; do
  gcloud secrets add-iam-policy-binding "$SECRET" --member="serviceAccount:$RUNTIME_SA" --role=roles/secretmanager.secretAccessor
done
```

The deployer needs permission to use the runtime service account and deploy/build; build identity needs appropriate Cloud Build/Artifact Registry permissions. Event project policy may block creating service accounts or public access. Ask organisers early, don't grant broad admin permissions just to fix a build. If secret exists, add a version and use its actual version in deployment; do not delete secret as the workshop sample does. Share demo code privately with judges. If event requires entirely unauthenticated use, confirm with organisers and provide a public read-only synthetic demo while protecting uploads and paid APIs.

## Early smoke deploy (first hour or midpoint)

After A has initial scaffold, health route and runnable root page, push source to a private agreed Git repo and clone/pull in Cloud Shell, or use a local gcloud CLI authenticated to the same project. Do not upload .env/data/.git/keys. Run local tests and check `/healthz` before deploying. An early smoke deployment may use `DEMO_MODE=1` and bundled synthetic fixtures; if it supports writes, GCS remains required. Do not leave an unrestricted paid endpoint public. Set service name according to organisers. Source deployment below uses the Dockerfile and Cloud Build. The guide's explicit container build route is also valid.

```bash
# Run from repo root containing Dockerfile and requirements.txt.
# Confirm current secret version numbers; example assumes first versions are 1.
gcloud run deploy "$SERVICE_NAME" \
  --source . --project "$PROJECT_ID" --region "$REGION" \
  --service-account "$RUNTIME_SA" --allow-unauthenticated \
  --set-secrets="GEMINI_API_KEY=homesteps-gemini-key:1,DEMO_ACCESS_CODE=homesteps-demo-code:1" \
  --set-env-vars="DEMO_MODE=1,STORAGE_BACKEND=gcs,GCS_BUCKET=$BUCKET,GCS_PREFIX=homesteps-demo" \
  --timeout=300 --memory=1Gi --max-instances=1 --concurrency=1
export SERVICE_URL=$(gcloud run services describe "$SERVICE_NAME" --region "$REGION" --format='value(status.url)')
curl -i "$SERVICE_URL/healthz"
```

Expect HTTP 200 and `{"status":"ok"}`. Test root page on laptop/mobile. This validates infrastructure, not live AI features. Use current region/service values. Max instances and concurrency are demo limits, not a total budget cap.

## After merge (target by 3h15; earlier if 4h deadline)

- Pull merged commit, run pytest and local full flow. Verify no code or URLs assume localhost; no data files in Docker image; fresh local fixture still works.
- Verify model IDs from actual AI Studio API samples. Set environment variables matching `app/config.py` (TEXT_MODEL, IMAGE_MODEL, TTS_MODEL; video optional). Run same deploy command with `DEMO_MODE=0` and add actual model env values to `--set-env-vars`; preserve all existing storage config and secrets. E.g. define model IDs in shell first, then pass `--set-env-vars="DEMO_MODE=0,STORAGE_BACKEND=gcs,GCS_BUCKET=$BUCKET,GCS_PREFIX=homesteps-demo,TEXT_MODEL=$TEXT_MODEL,IMAGE_MODEL=$IMAGE_MODEL,TTS_MODEL=$TTS_MODEL"`. Never copy guessed model IDs. Do not run sample commands with placeholder values.
- If source deployment is not permitted or organisers require explicit Artifact Registry build, follow PDF pp. 15–16: create intended regional Docker repository, `gcloud builds submit --tag ...`, then `gcloud run deploy ... --image ...` with the same secret, identity and runtime flags instead of `--source .`.
- Verify HTTPS root and `/healthz` from another device. Unlock demo. Upload staged object photo, detect/edit, generate/publish lesson, create doodle avatar, play lesson/voice, complete steps, read parent history. Reload, redeploy and verify same data and media load. Test no unauthorised access to API/media, invalid upload handling, browser audio and camera permission fallback. Confirm real paid calls succeed; a health check is not enough.
- If deployment fails: check `gcloud run services logs read "$SERVICE_NAME" --region "$REGION" --limit 50`; startup errors usually involve PORT/entrypoint/imports; 403 check IAM or public policy; 402/429 check issuing key project, quota, paid model entitlement; missing media check storage adapter and runtime bucket IAM. Never silently use container disk in cloud mode. Request timeout or image/video issue: skip optional video and keep stable actual-photo/avatar narration flow.
- Submit actual service URL (and private demo access code if allowed) following organisers' delivery instructions; this guide is a workshop, not the full judging/submission rulebook. Record backup demo. Keep service running for judging as required; after event, rotate/revoke key and remove staged data/service/storage when no longer needed; confirm retention needs first. No production claims.
