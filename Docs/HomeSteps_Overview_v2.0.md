# HomeSteps — Product Overview & Team Execution Plan (v2.0)

**JustBuildLah | two developers | 4–5 hour build | S$50 shared API credits | one Cloud Run web application**

**Supersedes all v1.x task divisions and original DoodleTutor implementation assignments.** Use this overview with the new Developer A and B briefs. Their identical Shared Integration Contract v2.0 is the source of truth for routes, schemas, ownership, and cloud readiness. Do not feed old briefs as active instructions. Keep old plans only as historical context. This is a design and execution specification, not implemented or tested code.

## 1. Product vision

**HomeSteps — Their home. Their guide. Their journey towards independence.**

A personalised, adult-supported daily-living-skills practice application for autistic children who benefit from concrete visual supports, predictable routines, and individualised instruction. The motivating long-term question is whether children can gain useful skills to care for themselves as they grow, including when parents are not always present. Some autistic children may require ongoing supports; independence includes using chosen aids and asking for help, not necessarily living without support.

Generic instructions such as “put the notebook into your bag” may not transfer easily into a child's actual environment. The parent captures the real location and familiar objects. AI helps convert that material into an adult-reviewed, step-by-step practice activity. The child creates or chooses a favourite guide from a drawing or interest. The guide appears with the actual household photos and speaks the approved steps. This combines environmental personalisation (what and where) with child-led motivational personalisation (who and how). Both are necessary to the distinctive product, not separate apps.

The app uses principles such as task analysis, visual supports, adult-mediated practice, optional communication aids and adult-controlled prompt fading. These are design inspirations, not proof of HomeSteps efficacy. No diagnosis, treatment or cure claim. Formal use requires co-design and evaluation with autistic people, families and qualified professionals. No real child/family data in public hackathon demo.

## 2. One product, two entrances

The landing page offers Parent Space and Child Space with one logo, shared navigation, calm visual language and component library. The adult creates a lesson once; the guide is created once and reused; practice uses both records. Neither parent nor child feature is a separate site. They can use the same device in this demo. No family login system or multi-user production accounts. Public landing with a demo gate protects paid API and stored content.

```mermaid
flowchart TD
  H[HomeSteps: one landing and shared UI] --> P[Parent Space]
  H --> C[Child Space]
  P --> S[Scan familiar area and confirm objects]
  S --> G[Choose life skill and support settings]
  G --> R[Generate grounded lesson and adult review]
  R --> L[Published Lesson]
  C --> D[Draw or upload a favourite guide]
  D --> A[Reusable Character and voice]
  L --> T[Practice player: real home photo + guide + narration]
  A --> T
  T --> X[Child-paced practice and help]
  X --> Y[Session record]
  Y --> P
```

### Parent experience

1. Upload one wide photo and optional close-ups of a safe home area, e.g. school bag on desk. The app identifies visible objects; parent corrects and confirms them. Photos, not 3D scan. No invented hidden objects.
2. Choose a daily living goal and support preferences. AI generates 3–6 short, literal steps using only verified objects and actual source photos. Every step has a hint and completion criterion; adult-assistance needs explicit. Parent reviews, edits and publishes.
3. Hand off that exact lesson to Child Space. Later review actual session results, hints and adult/self-report sources. Adult can create a new lesson or adjust support for later practice; no automated clinical score or auto-fading.

### Child experience

1. Select the published lesson and a guide. Draw a character or upload a paper doodle, optionally name it; Gemini interprets drawing, image generation cleans it up while preserving recognizable features. The guide can be reused for other skills, or child can use original drawing.
2. In player, see the real home photo and the favourite character side by side/overlaid, one instruction at a time. Tap Play/Repeat for gentle narration, request help/hint, choose pause, skip a safe step or complete. No mandatory speech, autoplay, timer or pressure. Adult confirms steps that require it. No automated safety/completion detection in MVP.
3. Finish or pause with a record of observed/self-reported practice, not evidence of clinical improvement. Same parent sees that record. Over time family can practise in familiar settings, then use different objects/settings with adult input to support generalisation.

## 3. Screen map & consistent design

| Route | Screen |
|---|---|
| `#/` | HomeSteps landing, Parent/Child entry |
| `#/parent` | Parent lesson library |
| `#/parent/scan` | Photo upload and confirmed objects |
| `#/parent/skill?scan_id=...` | Goal and support settings |
| `#/parent/review?lesson_id=...` | Draft review/publish/handoff |
| `#/parent/history?lesson_id=...` | Practice records |
| `#/child?lesson_id=...` | Published lesson / guide selection |
| `#/child/character?lesson_id=...` | Drawing or upload, guide preview |
| `#/train?lesson_id=...&character_id=...` | Shared training player; optional session_id for resume |

Warm cream and soft sage, dark readable text, consistent cards/buttons, one logo, generous spacing and predictable layouts. Same design system across all routes; parent screens denser, child screens larger tap targets and fewer actions. Calm default, reduced motion, no surprise audio or effects, child chooses pace. Use one actual household photo as main visual; avatar is a separate layer that does not cover essential objects. Generated illustrative previews optional and labelled, never substitute for real reference/safety. Full design tokens and accessibility behavior in both briefs.

## 4. NEW division — by technical layer, not by user type

| Work | Developer A (you) | Developer B (teammate) |
|---|---|---|
| Product design, all UI, shared shell/components | Own | Consume contract |
| Parent screens, upload/confirm/review/publish/history | Own frontend | Own APIs and validation |
| Child screens, drawing canvas, guide picker/player | Own frontend | Own APIs and validation |
| Vision, lesson generation, character image, TTS | Display/consume | Own AI adapter and model calls |
| Session actions | UI and controls | Authoritative transitions/storage |
| Mock API / synthetic fixture assets | Own | Seed/use fixture and contract tests |
| Local/GCS storage, secrets gate, server | Use APIs and unlock UI | Implement backend |
| Dockerfile, requirements, runtime env, health endpoint | Use/test | Implement |
| Shared repo/docs/initial commit and final integration | Coordinate | Participate |
| Cloud account, IAM, bucket/secrets, deploy commands | Operate | Supply config and debug runtime |
| Test deployed full flow and demo | Both | Both |

A owns all `static/` and root coordination files; B owns all `app/`, `tests/backend/`, Docker and runtime config. Both use same repo and start from same initial commit. A works against mock immediately; B against canonical JSON + API tests. This is parallel, not sequential. No need to wait for B to finish the backend or for A to finish the UI. No independent design changes. Agree contract changes first. A is recommended cloud operator, not required to write Python; swap human assignments only if both agree, preserving one UI owner and one backend owner.

```mermaid
flowchart LR
  A[Developer A: ALL frontend + mock] --> I[Shared API contract v2.0]
  B[Developer B: ALL backend + AI] --> I
  I --> M[Merge one Git repo]
  M --> C[One FastAPI service / Cloud Run]
  C --> G[Gemini API / verified models]
  C --> S[Private Cloud Storage]
  K[Secret Manager] --> C
```

## 5. Technical decisions

One FastAPI app, Python 3.12, vanilla HTML/CSS/ES modules, Pydantic schemas, official google-genai SDK. No Node bundler or separate frontend server in final deployment. Frontend mock local only, backend demo mode separate and explicit. One source of truth for `Scan`, `Lesson`, `Character`, `Session`. Only backend generates lesson steps, parent explicitly publishes; player reads exact published lesson and does not generate a separate lesson. Backend persists JSON and binary assets behind local/GCS storage interface; frontend sees only relative media/API URLs. Private bucket, runtime service account and Secret Manager; no secrets in browser. Child progress uses self-report/adult confirmation, not AI certainty. Mandatory no-key health and offline tests. See shared contract for exact endpoints and fixture.

### Google AI capabilities

| Capability | Role |
|---|---|
| Gemini vision & structured output | Understand staged home photos and grounded lesson draft; interpret doodle |
| Nano Banana image generation/edit | Create reusable personal guide from drawing |
| Gemini TTS | Speak approved steps with consistent voice (cache) |
| Optional image/video generation | One labelled adult-preview scene or reusable talking loop, after core works |

Model IDs must be verified from actual AI Studio entitlement/API examples, not copied from old drafts. Image fallback original doodle, speech fallback browser/text, no video dependency. S$50 shared: planning caps S$10 text/vision, S$20 guide/TTS, S$5 optional video, S$15 final reserve. Actual costs and hosting coverage unverified; test one small call per essential model, avoid unbounded retry. No paid calls in tests. No real family material uploaded.

## 6. MVP and judging demo

Use school-bag packing as primary safe live task: staged photo with blue bag, notebook, water bottle. Parent uploads and confirms inventory → generates/reviews/publishes three steps → judge draws original simple dinosaur/robot → generates guide → player uses same newly published lesson, real photo, guide and narration → user completes or requests help → parent history shows corresponding session. Real end-to-end handoff is the wow moment. Keep actual photo authoritative; optional illustration/video can be a bonus preview only if time and model access. Do not use microwave/stove/steam, knives, medicines or unsafe tasks in MVP. The kitchen/steaming buns story is a future vision requiring adult supervision and specialist review. No open-ended chatbot, generic slides, PPT export, video-only dependence, rewards/streaks, diagnosis or therapy claims.

Pitch: “Independence is not learned in a generic world. It is learned in the home a child actually lives in. HomeSteps turns that familiar home into a personalised practice space, guided by a character the child chooses.” End with “Our goal is not to make children rely on an AI. It is to give them tools they can use in everyday life.” Be transparent: prototype, no clinical validation, generated visuals not reliable appliance instructions, some children need ongoing support.

## 7. Timeline and cloud checkpoints

| Time | Required outcome |
|---|---|
| 0:00–0:15 | A creates shared repo, root rules, docs and fixture; both branch. Verify event project, billing/credits, actual AI model permissions. |
| 0:15–0:45 | A builds mock-powered UI; B pushes runnable FastAPI shell, `/healthz`, Dockerfile and env/config. |
| 0:45–1:30 | A performs early Cloud Run scaffold smoke deploy in separate checkout when B pushes; both continue independent work. Resolve IAM/billing/storage blockers now. |
| 1:30–2:15 | A complete mock UI; B complete backend endpoints/storage/core AI. |
| 2:15–2:30 | Merge branches, switch mock off, test real API in no-key demo mode, then live models. |
| 2:30–3:15 | Deploy one combined Cloud Run service, verify new lesson+guide+training+history with staged live inputs. |
| Final 45–60 min | Freeze features, test on actual HTTPS URL, rehearse, backup video, submit link. |

If deadline is 4 hours, merge by ~2:00 and live deployment by ~3:00; skip video/optional features. Do not spend the first hour overengineering scaffold; do not delay first cloud deployment to last 30 min. Time allocations are targets, not guarantees.

### Cloud Run: what must happen now vs later

From start: code compatible with workshop rules (`0.0.0.0`, `PORT` default 8080, `/healthz`, clean Dockerfile/requirements, server-side env secrets, stateless container). Both use relative URLs and no reliance on container local disk. B builds local and GCS adapters; A confirms actual event-sponsored project/IAM/billing and model credits now. A writes root GEMINI.md (and optionally CLAUDE.md/AGENTS.md) from shared contract section 9; replace previous v1.1 guardrails. A checks event's actual public URL/submission/access-code rules. API key quotas follow issuing project, not hosting project; confirm S$50 coverage and no personal spend unless approved.

During parallel work: A provisions/uses intended Cloud Run project, private bucket, runtime identity, Secret Manager. B supplies exact `.env.example`, Dockerfile and health endpoint. Early smoke can use read-only sample or fixture mode, no unrestricted paid endpoints. Ask organisers early if IAM or billing blocks. Use workshop's Cloud Shell/Cloud Build/Artifact Registry flow, or source deploy with Dockerfile. A can refer to old deployment checklist for shell commands ONLY; v2.0 ownership and rules override it. Do not delete other resources or reuse unverified service names.

After merge: deploy from repo root with actual settings, e.g. the following **template**, not a ready-to-run command (all shell variables and secret versions must first be verified/defined; use actual event resources and runtime identity):

```bash
gcloud run deploy "$SERVICE_NAME" \
  --source . --project "$PROJECT_ID" --region asia-southeast1 \
  --service-account "$RUNTIME_SA" --allow-unauthenticated \
  --set-secrets="GEMINI_API_KEY=homesteps-gemini-key:1,DEMO_ACCESS_CODE=homesteps-demo-code:1" \
  --set-env-vars="DEMO_MODE=0,STORAGE_BACKEND=gcs,GCS_BUCKET=$BUCKET,GCS_PREFIX=homesteps-demo,TEXT_MODEL=$TEXT_MODEL,IMAGE_MODEL=$IMAGE_MODEL,TTS_MODEL=$TTS_MODEL" \
  --timeout=300 --memory=1Gi --max-instances=1 --concurrency=1
```

Verify secret names/versions, event service name, bucket, model IDs, billing and IAM before using command. Public HTTPS landing and health, gate protected API/media; check organiser accepts access code; if not, public read-only sample and protected paid endpoints. Never make bucket public. `gcloud run services describe ... --format='value(status.url)'` retrieves URL. Test `/healthz`, actual frontend, no-key fixture and live flow as appropriate, fresh browser/other device, reload and durable media after restart/redeploy, access gate, no leaked key. B supports log debugging; A submits final URL and privately shares code if allowed. Keep service for judging per rules, clean resources/keys/data afterward when permitted. Workshop guide is not complete submission rulebook. No cloud resources have been provisioned by this document.

## 8. How to give these briefs to coding agents

Copy this overview and both developer briefs into `docs/` in one repo, root guardrails from section 9 of either brief. A first creates initial commit; each agent gets overview + assigned brief (both can read contract). Ask it to implement only its layer, follow exact contract, avoid editing other layer, run tests, report actual files and blockers. A develops using local mock, B uses backend fixture and tests; neither generates a second app. Use explicit repo/branch and inspect `git status` before commits. No `.env` or data committed. After merging, ask both agents to audit the combined app against contract acceptance gates and workshop deployment readiness, with A fixing UI and B fixing backend. Deploy only with human approval.

## 9. Definition of done

A newly uploaded staged home photo is used in a new adult-reviewed lesson; a new drawing becomes the guide or honest original fallback; the player renders actual photo plus chosen guide, narration or labelled fallback, correct session transitions and recorded history visible in parent view. One visual design, one real backend, one HTTPS URL, private persistent storage, no key leak, no fake AI/clinical claims. Both developers test same deployed flow. Core is more important than optional video. This plan is not an implementation, API entitlement check or clinical validation.
