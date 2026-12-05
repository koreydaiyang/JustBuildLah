# HomeSteps
## A personalised home-based life-skills trainer for autistic children

**Integrated product overview | Google AI hackathon | 2 developers | 4–5 hours | S$50 shared AI credits**

> Turn the child's real home into a life-skills classroom, guided by a character they create and love.

## 1. The problem and the long-term mission

Many families of autistic children are concerned not only with communication or academic learning, but also with their children's future ability to manage everyday life when caregivers cannot always be present. Individual needs and abilities vary; independence can include continued access to support and assistive tools. The goal is greater agency, practical capability and participation, not making children appear non-autistic or promising a cure.

Generic tutorials often show an unfamiliar kitchen, an unfamiliar bag, or unfamiliar objects. Some autistic children benefit from concrete, visually supported instructions and practice in familiar settings, and may need support transferring a learned skill to another environment. Creating individualized visual materials and guiding repeated practice can also take considerable caregiver time.

HomeSteps combines two inputs: the parent's real home environment and the child's own creative interests. The parent supplies reality; the child supplies a guide; AI connects the two into an adult-reviewed practice experience. The product is inspired by the independent-living goal discussed in relation to the Ziheng family, but does not rely on their personal media or imply that one family's experience establishes clinical efficacy.

## 2. The two features are one product

| Developer A — Parent & Home | Developer B — Child & DoodleTutor |
|---|---|
| Photograph one home region and its actual objects | Draw, upload or choose a personal guide character |
| Recognize visible items; parent corrects them | Gemini describes the doodle; Nano Banana creates a recognizable avatar |
| Set a practical skill, support level and sensory settings | Reuse the same guide, voice and optional animation across lessons |
| Create a short, grounded and editable lesson | Read the exact approved lesson; present its actual home photos with the avatar |
| Review steps, safety, and publish | Play narration, provide hints, allow child-controlled real-world practice |
| Review session records and adjust future support | Save step completion, hint requests and pauses without clinical scoring |

Neither module is standalone in the final product. There is one lesson record, one shared server, one interface, one practice session history. A does not build a second character feature; B does not create a second generic lesson generator.

```mermaid
flowchart TD
  A[Parent: photos of a home area] --> B[Gemini: visible object inventory]
  B --> C[Parent corrects and confirms objects]
  C --> D[Goal and support settings]
  D --> E[Gemini: grounded lesson draft]
  E --> F[Adult reviews and publishes lesson]
  G[Child: drawing or chosen guide] --> H[Gemini vision and Nano Banana]
  H --> I[Reusable character and voice]
  F --> J[One guided practice session]
  I --> J
  J --> K[Real home photos + guide + narration]
  K --> L[Child acts in the real world]
  L --> M[Child or adult confirms / asks for help / pauses]
  M --> N[Session history]
  N --> O[Parent reviews and chooses next support level]
  O --> D
```

## 3. What a complete user journey looks like

### Parent: setup a familiar learning space

1. Take a wide photo and, if needed, up to four close-ups of an area, e.g. a school-bag station. Upload photos without people, private documents or sensitive details.
2. Gemini identifies visible everyday objects; the parent confirms or corrects labels and their photo references. The system does not infer hidden cupboards, precise room geometry or unseen device controls.
3. Select a daily living goal and support settings. In the demo, “Pack my school bag.” Set reading level, language, calm mode, audio and support level.
4. AI proposes 3–6 small steps, each tied to real objects and a real source photo. Each step has a short action, narration, hint, completion criterion and adult-help requirement.
5. Parent reviews and edits the steps, checks safety and publishes. The lesson is now ready for the child's guide.

### Child: create a familiar guide

1. Draw a dinosaur, a robot, a train character, or another original design using a simple canvas, or upload a paper drawing. The child may also choose a previously created character.
2. Gemini understands the drawing; Nano Banana turns it into a clean character while preserving its recognizable features. The child can keep their original drawing if they prefer or generation is unavailable.
3. Select the parent-approved lesson. The guide becomes a recurring visual and spoken companion for that lesson, not an independent chatbot or therapist.

### Both: practice the real skill

The lesson player shows the **actual home photo**, with a target highlight where reliable, and the child's guide beside it. The guide speaks the approved instruction. The child performs the physical task, not merely clicks through slides. The child or caregiver confirms each step, requests a hint, or pauses. The system records whether the outcome is self-reported or adult-confirmed. It never assumes an action happened merely because an animation completed.

For example, a child creates Pip, a green dinosaur. Parent photos include a blue bag, yellow notebook and green water bottle.

| Screen | Actual instruction | Visual experience |
|---|---|---|
| Ready | “Let's pack your bag.” | Pip next to the photo of the child's own desk |
| Step 1 | “Open your blue bag.” | Real bag highlighted; Pip points or narrates |
| Step 2 | “Put your yellow notebook in the bag.” | Actual notebook and bag; replay / help available |
| Step 3 | “Put your green bottle in the bag.” | Real bottle highlighted; adult can confirm |
| Finished | “We practised together.” | Calm acknowledgment; pause or return to parent |

The same task in another household will use different photos, confirmed objects, and potentially different instructions. A different child in the same household may choose a different guide and assistance level. This is two-dimensional personalization: **environment-grounded content × child-chosen presentation**.

## 4. How it should look on screen

```text
 PARENT MODE                                    CHILD MODE
 ┌───────────────────────────────────┐         ┌───────────────────────────────────┐
 │ HomeSteps     Scan → Plan → Ready │         │ HomeSteps    Draw your guide      │
 │                                   │         │ ┌─────────────┐ ┌───────────────┐ │
 │ [Actual home photo]   Objects     │         │ │ Child doodle│ │ Generated Pip │ │
 │  [blue bag]           ☑ blue bag  │         │ │   (canvas)  │ │   (avatar)    │ │
 │  [notebook]           ☑ notebook  │         │ └─────────────┘ └───────────────┘ │
 │  [bottle]             ☑ bottle    │         │ [Use this guide]                 │
 │                                   │         └───────────────────────────────────┘
 │ Goal: Pack my school bag          │                         ↓
 │ Support: Full  Audio: On          │         ┌───────────────────────────────────┐
 │ [Generate lesson]                 │         │ Ready → Practice (2/3) → Finished │
 │ Review 3 steps → [Publish]        │────────▶│ ┌─────────────────┐ ┌───────────┐ │
 │ [Start child practice]            │         │ │ REAL HOME PHOTO │ │ Pip       │ │
 └───────────────────────────────────┘         │ │ [yellow book]   │ │ your guide│ │
                                               │ └─────────────────┘ └───────────┘ │
                                               │ Put your yellow notebook in bag. │
                                               │ [Play] [Hint] [Pause] [I did it]   │
                                               └───────────────────────────────────┘
```

Visual design: warm ivory/soft sage, strong readable contrast, stable controls, large targets, minimal clutter. No autoplay sound, flashing, mandatory speech, time pressure, score or coercion. Child can repeat, ask for help and stop at any time. The guide is not required; an original drawing or static image can remain the preferred mode.

## 5. Why it is specifically relevant to autistic children

| Support need (not universal) | Design response |
|---|---|
| Difficulty transferring instructions to unfamiliar contexts | Begin with authentic home photographs and confirmed objects; future practice can use new real settings gradually |
| Need for concrete visual support | One observable action, actual reference photo, clear object highlight, short literal language |
| Different interests and engagement preferences | Child-selected, reusable guide character; no assumption that everyone likes cartoons |
| Sensory sensitivity or preference for predictability | Calm mode, fixed controls, child-paced steps, optional sound and motion |
| Different communication abilities | Tappable controls; speech not required; request help and pause remain accessible |
| Need for repeated individual practice | Save lessons and session records; caregiver can adjust future support; repetition does not need new generation |

Task analysis, visual supports, prompting, prompt fading and skill generalization are existing approaches, not inventions of this project. Our proposed innovation is the combination of a confirmed real-home model and a child-created visual guide for adult-supervised daily living practice. It is a learning aid, not clinical therapy, and its impact would need co-design and evaluation with autistic people, caregivers and relevant professionals.

## 6. How Google AI creates the experience

| Capability | Role | Priority |
|---|---|---|
| Gemini multimodal vision + structured output | Identify real objects; generate the grounded step JSON; understand the child's drawing | Core |
| Nano Banana image generation/editing | Convert the drawing into a recognizable, reusable guide | Core |
| Gemini TTS | Read approved instructions in a calm, consistent voice; cached replay | Core target; browser speech/text fallback |
| Image composition and simple animation | Layer guide on actual home photo and highlight confirmed items | Core (ordinary frontend code, no extra token cost) |
| Nano Banana contextual image edit | One illustrated scene of the guide inside the real home | Stretch; label as illustration; adult reviews |
| Google image-to-video model (if enabled) | One short optional guide demonstration or reusable avatar loop | Stretch; verify availability, latency and quota |
| Gemini Live, Lyria, reward movies | Potential later additions for appropriate users | Deferred |

**Important design choice:** the original DoodleTutor plan uses HTML slides with reusable video loops rather than generating a complete video lecture. We retain that economical approach but replace generic teaching slides with approved home-specific steps. The MVP is an interactive audiovisual lesson (photo, guide, speech, optional motion), not a fully generated video of every physical task. If time and model access permit, we add a single generated demonstration or reusable short clip as the wow feature. AI-generated visuals must never be treated as proof of the true home layout, appliance controls or the safe execution of a task.

## 7. One technical system and split of work

Use the shared project scaffold: Python 3.11+, FastAPI, Pydantic v2, `google-genai` on backend; static HTML/CSS and vanilla ES modules; local disk records and media; single origin and single process for the demo. A owns shell, contracts, persistence and parent features. B owns child features, avatar assets, player and sessions. Both use the same JSON shapes (`Scan`, `Lesson`, `Character`, `Session`), route names and fixture. The detailed developer files each contain the identical normative **Shared Integration Contract v1.0** with exact fields, request/response shapes, repository layout and acceptance criteria.

The critical handoff is a `lesson_id`, not a copy of a lesson prompt. B fetches the published `Lesson` by ID; A later fetches B's session records using that same ID. Use two branches off the same first commit. Merge by 2h30, not at the deadline. Development and tests use a shared synthetic fixture with no AI key; live mode calls actual configured models and clearly labels failures or fallbacks. API keys stay on server.

## 8. Scope, schedule and credits

Core deliverable: one photographed zone, one safe lesson, one custom guide, real spoken or clearly labeled fallback narration, step-by-step physical practice, saved outcomes, and parent review. No 3D room scan, diagnosis, automated clinical score, full video for every step, free-form child chat, automatic vision-based advancement or production-grade accounts. Stretch is one generated guide-in-home scene or short video if time remains. Cooking with heat (including steaming buns), electrical appliances, knives and other high-risk tasks are explicitly not included in the hackathon executable lesson; they are future professionally reviewed, supervised examples.

| Elapsed | Shared checkpoint |
|---|---|
| 0:00–0:15 | A creates shared scaffold/fixture; B branches; both test necessary model access |
| 0:15–2:15 | A builds parent pipeline; B builds character/player/session pipeline against same fixture |
| 2:15–2:30 | Merge; check exact API schemas and start single server |
| 2:30–3:15 | Live new home lesson → custom guide → spoken practice → parent history |
| 3:15–4:00 | Fix reliability; only then optional video/illustration |
| 4:00–4:30 | Feature freeze, verify credits, privacy, safety and offline fallback |
| 4:30–5:00 | Demo rehearsal and backup recording; if 4h deadline, freeze by 3:30 |

Budget envelopes: A up to S$10, B up to S$25, S$15 reserved for integration/demo. These are team planning caps, not verified API pricing. Check current AI Studio model IDs, access, quotas and costs immediately. Do not use unverified model IDs from the original plan. Keep one image per character initially, cache text, images and audio, avoid redundant generation, use offline test fixtures; no video batch before checking cost and latency.

## 9. Three-minute judge demonstration

1. **0:00–0:25 | Problem.** “For many parents, a key question is whether their child will be able to manage daily life as independently as possible when the parent can no longer provide the same support.” Show how generic tutorials use unfamiliar objects.
2. **0:25–1:05 | Parent input.** Photograph the actual desk, identify bag and supplies with Gemini, confirm the items, create and publish a safe lesson. If latency is high, use a clearly labelled pre-generated real lesson while the live scan runs.
3. **1:05–1:45 | Child input.** Invite a judge to draw a simple original character. Turn it into a guide with Nano Banana. Use a cached character transparently if live generation is slow; do not say cached assets were generated in front of judges.
4. **1:45–2:35 | The wow moment.** The character appears beside the actual photograph, speaks the exact object-specific instruction, then the judge physically moves the real notebook into the bag. Tap Hint, then Done. Show the next step and adult-view session record. If a generated contextual scene/clip exists, show it as a labeled illustration, not a verified instructional scene.
5. **2:35–3:00 | Impact.** “We don't teach children in a generic world. We teach them in the world they actually live in. The goal is not more screen time, but more opportunities to practise real-life skills.” Close with the two-input personalization and safeguards.

## 10. Future vision after hackathon

- Build a library of adult-approved independent-living goals across several home regions, with photos reused over time.
- Co-design supported practice, prompt fading and skill transfer with autistic people, caregivers and occupational/speech therapists or special educators.
- Develop carefully reviewed, supervised multimedia lessons for more complex daily routines and test transfer to new contexts rather than merely app completion.
- Improve access control, consent, retention, deletion, caregiver accounts and provider data handling before using real family data. No real child faces/voice in the hackathon prototype; use fictional examples and object-only photos.
- Evaluate usability and real-world outcomes; avoid claiming clinical benefit until supported by evidence.

## 11. Source and intentional changes

This design combines the parent's home-grounded training concept from the discussion with the teammate's `DoodleTutor_Implementation_Plan.md` (drawing, avatar, cached media, voice, predictable slide player). The original generic academic lessons, free-form voice chat, PowerPoint export, and reward-movie-first priorities are deferred to protect the integrated independent-living product and short timeline. The full generative-video version is a stretch, not a promise. The proposed division and technical contract are design decisions; no application code has been implemented or tested by this brief. Both developers must pass the integration acceptance gates in their task files.
