# HomeSteps Frontend Smoke Test Checklist

## Local Mock Preview
From repository root (`homesteps/`):
```bash
python3 -m http.server 8080
```
Open: `http://localhost:8080/static/?mock=1`

## Real Backend Preview (with Developer B FastAPI server)
Stop any static server on port 8080, then start FastAPI:
```bash
DEMO_MODE=1 python3.12 -m uvicorn app.main:app --host 0.0.0.0 --port 8080
```
Open: `http://localhost:8080/`

## End-to-End Verification Steps
1. **Landing (`#/`)**: Verify warm cream Organic design system, HomeSteps brand mark, tagline, Parent Space & Child Space cards, non-clinical disclaimer, and explicit Local Mock Mode banner (only when `?mock=1` on localhost).
2. **Parent Lesson Library (`#/parent`)**: Verify seeded sample lesson (`Pack my school bag`) appears with `Published` badge and action buttons.
3. **Parent Scan (`#/parent/scan`)**:
   - Enter zone name, load sample desk photo (or upload staged JPEG/PNG/WebP), tick consent checkbox, click **Find objects**.
   - Verify URL updates to `#/parent/scan?scan_id=...`, bounding boxes align cleanly over `object-fit: contain` photo, rename/add/delete/tick objects, confirm objects.
   - Verify 0 confirmed objects keeps **Confirm** button disabled.
4. **Parent Plan (`#/parent/skill?scan_id=...`)**:
   - Test unsafe goal rejection (e.g. "Heat soup in microwave" -> 422 error message, no draft created).
   - Select safe preset (`Pack my school bag`), adjust settings (`support_level`, `sensory_mode`, `audio_enabled`, `language`), click **Draft the lesson**.
5. **Parent Review & Publish (`#/parent/review?lesson_id=...`)**:
   - Verify 3–6 steps with real `photo_url`, object highlights, editable fields, and adult-required toggle.
   - Edit a step, click **Save draft**, tick safety confirmation checkbox, click **Publish lesson**.
   - Verify lesson becomes read-only and click **Start child practice** (`#/child?lesson_id=...`).
6. **Child Space (`#/child?lesson_id=...`)**:
   - Verify newly published lesson is selected and drafts are never shown.
   - Verify saved guides (`Pip`) appear with honest `asset_status` tags.
7. **Character Maker (`#/child/character?lesson_id=...`)**:
   - Draw on canvas with pen swatches, test **Eraser**, **Undo**, and **Clear**; draw again, enter guide name, click **Make my guide**.
   - Verify original doodle displays beside avatar with honest `asset_status` tag, then start practice.
8. **Training Player (`#/train?lesson_id=...&character_id=...`)**:
   - Verify no autoplay audio on load.
   - Click **I'm ready** -> verify `session_id` appears in hash and reload resumes the same step.
   - Click **Play / Repeat** (explicit voice trigger with fallback label), **Help** (reveals hint without autoplay), **Pause** -> **Keep going**, complete ordinary steps, verify adult-required step blocks completion until **Grown-up checked this step** is ticked and hides **Skip**.
   - Finish lesson -> verify neutral completion summary.
9. **Parent History (`#/parent/history?lesson_id=...`)**:
   - Verify the completed session appears with accurate step outcomes, `Child self-report` / `Grown-up confirmed` sources, and hint counts.
10. **Narrow viewport & keyboard focus**: Check 375px mobile width stacks cleanly and Tab focus outlines are visible.
