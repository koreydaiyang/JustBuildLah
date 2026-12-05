/* Parent Space screens:
   - #/parent                  Lesson library
   - #/parent/scan             Step 1 Upload photos + Step 2 Confirm objects (?scan_id=...)
   - #/parent/skill?scan_id=   Step 3 Choose skill & support settings
   - #/parent/review?lesson_id= Step 4 Review, edit & publish grounded lesson
   - #/parent/history          Practice history records */

import {
  clear,
  el,
  emptyState,
  errorState,
  formatDateTime,
  icon,
  loadingState,
  photoWithBoxes,
} from '../components.js';
import { openFilm } from '../film.js';
import { locateAdded } from '../locate.js';
import { TOUR_GOAL, lessonKindFor, tourNotice } from '../adult.js';

const GOAL_PRESETS = [
  'Pack my school bag',
  'Sort clean socks',
  'Arrange blunt utensils',
];

const SETTING_GROUPS = [
  { key: 'reading_level', label: 'Reading level', opts: [['pre_reader', 'Pre-reader'], ['early', 'Early'], ['confident', 'Confident']] },
  { key: 'support_level', label: 'Support', opts: [['full', 'Full'], ['visual', 'Visual'], ['minimal', 'Minimal']] },
  { key: 'sensory_mode', label: 'Sensory', opts: [['calm', 'Calm'], ['standard', 'Standard']] },
  { key: 'audio_enabled', label: 'Spoken guide', opts: [[true, 'On'], [false, 'Off']] },
  { key: 'language', label: 'Language', opts: [['en', 'English'], ['zh', '中文']] },
];

/* ── #/parent — Lesson Library ──────────────────────────────────────────── */

export function mountParentLibrary(root, ctx) {
  let disposed = false;

  const render = async () => {
    clear(root);
    const wrap = el('section', { className: 'hs-section' });
    wrap.appendChild(
      el('div', { className: 'hs-page-head' },
        el('div', { className: 'hs-page-head-copy' },
          el('div', { className: 'card-kicker' }, 'Parent Space'),
          el('h1', { style: { marginTop: '6px' } }, 'Lesson library'),
          el('p', { style: { margin: 0, fontSize: '16px' } },
            'Prepare low-risk daily-living lessons from your own home photos, review every step, and hand published lessons to Child Space.',
          ),
        ),
        el('div', { style: { display: 'flex', flexWrap: 'wrap', gap: 'var(--space-2)' } },
          el('button', {
            className: 'btn btn-secondary btn-body',
            type: 'button',
            onClick: () => ctx.go('/parent/history'),
          }, icon('clock', 17), 'Practice history'),
          el('button', {
            className: 'btn btn-primary btn-lg',
            type: 'button',
            onClick: () => ctx.go('/parent/scan'),
          }, icon('plus', 18), 'Create new lesson'),
        ),
      ),
    );

    const content = el('div', null, loadingState('Loading lessons…'));
    wrap.appendChild(content);
    root.appendChild(wrap);

    try {
      const lessons = await ctx.api('/api/lessons');
      if (disposed) return;
      clear(content);

      if (!Array.isArray(lessons) || lessons.length === 0) {
        content.appendChild(emptyState({
          title: 'No lessons yet',
          body: 'Start by photographing one safe area of your home — such as a desk with a school bag.',
          actionLabel: 'Scan your first area',
          onAction: () => ctx.go('/parent/scan'),
        }));
        return;
      }

      const grid = el('div', { className: 'hs-lesson-grid' });
      for (const lesson of lessons) {
        const isPub = lesson.status === 'published';
        const thumbUrl = lesson.steps && lesson.steps[0] ? lesson.steps[0].photo_url : null;

        grid.appendChild(
          el('article', { className: 'hs-lesson-card' },
            thumbUrl
              ? el('div', { className: 'hs-lesson-card-photo' },
                  el('img', { src: thumbUrl, alt: lesson.title }),
                )
              : null,
            el('div', { style: { display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' } },
              el('span', { className: isPub ? 'tag tag-accent-2' : 'tag tag-neutral' }, isPub ? 'Published' : 'Draft'),
              el('span', { className: 'tag tag-neutral' }, `${(lesson.steps || []).length} steps`),
              lesson.id === 'lesson_demo' ? el('span', { className: 'tag tag-accent' }, 'Sample lesson') : null,
            ),
            el('div', { className: 'card-title' }, lesson.title),
            el('p', { className: 'card-body' }, lesson.goal),
            el('div', { style: { display: 'flex', flexWrap: 'wrap', gap: 'var(--space-2)', marginTop: 'auto' } },
              isPub
                ? el('button', {
                    className: 'btn btn-primary btn-body',
                    type: 'button',
                    onClick: () => ctx.go(`/child?lesson_id=${encodeURIComponent(lesson.id)}`),
                  }, 'Open in Child Space', icon('arrowRight', 16))
                : el('button', {
                    className: 'btn btn-primary btn-body',
                    type: 'button',
                    onClick: () => ctx.go(`/parent/review?lesson_id=${encodeURIComponent(lesson.id)}`),
                  }, 'Review & publish', icon('arrowRight', 16)),
              isPub
                ? el('button', {
                    className: 'btn btn-secondary btn-body',
                    type: 'button',
                    onClick: () => ctx.go(`/parent/review?lesson_id=${encodeURIComponent(lesson.id)}`),
                  }, 'View steps')
                : null,
              isPub
                ? el('button', {
                    className: 'btn btn-ghost btn-body',
                    type: 'button',
                    onClick: () => ctx.go(`/parent/history?lesson_id=${encodeURIComponent(lesson.id)}`),
                  }, 'History')
                : null,
            ),
          ),
        );
      }
      content.appendChild(grid);
    } catch (err) {
      if (disposed) return;
      clear(content);
      content.appendChild(errorState(err.detail || 'Could not load lessons.', render));
    }
  };

  render();
  return () => { disposed = true; };
}

/* ── #/parent/scan — Step 1 Upload & Step 2 Confirm Objects ─────────────── */

export function mountParentScan(root, ctx) {
  const scanId = ctx.params.get('scan_id');
  if (scanId) {
    return mountScanConfirm(root, ctx, scanId);
  }
  return mountScanUpload(root, ctx);
}

function mountScanUpload(root, ctx) {
  let zone = 'School bag area';
  let consent = false;
  let busy = false;
  let errMsg = '';
  let files = []; // [{ file, url, name }]

  const revokeAll = () => {
    for (const item of files) {
      if (item.revoke) URL.revokeObjectURL(item.url);
    }
  };

  const addFiles = (fileList) => {
    errMsg = '';
    const allowed = ['image/jpeg', 'image/png', 'image/webp'];
    for (const f of Array.from(fileList || [])) {
      if (files.length >= 5) {
        errMsg = 'You can upload up to 5 photos per scan.';
        break;
      }
      if (!allowed.includes(f.type) && f.name !== 'sample-desk.svg') {
        errMsg = `Unsupported file "${f.name}". Please use JPEG, PNG, or WebP photos.`;
        continue;
      }
      files.push({ file: f, url: URL.createObjectURL(f), name: f.name, revoke: true });
    }
    render();
  };

  const loadSampleDesk = async () => {
    errMsg = '';
    try {
      const res = await fetch('/static/fixtures/desk.svg');
      const blob = await res.blob();
      const sampleFile = new File([blob], 'sample-desk.svg', { type: 'image/svg+xml' });
      revokeAll();
      files = [{ file: sampleFile, url: '/static/fixtures/desk.svg', name: 'sample-desk.svg', revoke: false }];
      if (!zone.trim()) zone = 'School bag area';
      render();
    } catch {
      errMsg = 'Could not load bundled sample desk image.';
      render();
    }
  };

  const submitScan = async () => {
    if (busy) return;
    if (!zone.trim()) {
      errMsg = 'Please name the home area (for example, "School bag area").';
      render();
      return;
    }
    if (files.length === 0) {
      errMsg = 'Please add at least one wide photo of the area.';
      render();
      return;
    }
    if (!consent) {
      errMsg = 'Please confirm the privacy & upload checkbox before scanning.';
      render();
      return;
    }

    busy = true;
    errMsg = '';
    render();
    try {
      const fd = new FormData();
      fd.append('zone', zone.trim());
      for (const item of files) {
        fd.append('photos', item.file, item.name);
      }
      const scan = await ctx.api('/api/home/scans', { method: 'POST', body: fd });
      ctx.state.lastScanId = scan.id;
      ctx.go(`/parent/scan?scan_id=${encodeURIComponent(scan.id)}`);
    } catch (err) {
      busy = false;
      errMsg = err.detail || 'Could not scan photos. Please check your files and try again.';
      render();
    }
  };

  const render = () => {
    clear(root);

    const primary = files[0] || null;
    const dropInput = el('input', {
      type: 'file',
      accept: 'image/jpeg,image/png,image/webp',
      multiple: true,
      'aria-label': 'Upload home space photos',
      onChange: (e) => { addFiles(e.target.files); e.target.value = ''; },
    });
    const cameraInput = el('input', {
      type: 'file',
      accept: 'image/jpeg,image/png,image/webp',
      capture: 'environment',
      className: 'sr-only',
      'aria-label': 'Take a still photo with camera',
      onChange: (e) => { addFiles(e.target.files); e.target.value = ''; },
    });

    const dropzone = el('label', {
      className: 'hs-dropzone',
      onDragover: (e) => { e.preventDefault(); dropzone.classList.add('is-dragover'); },
      onDragleave: () => dropzone.classList.remove('is-dragover'),
      onDrop: (e) => {
        e.preventDefault();
        dropzone.classList.remove('is-dragover');
        if (e.dataTransfer && e.dataTransfer.files) addFiles(e.dataTransfer.files);
      },
    },
      dropInput,
      el('span', { className: 'hs-drop-circle' }, icon('upload', 30)),
      el('span', { style: { fontFamily: 'var(--font-heading)', fontSize: '26px' } }, 'Drop or choose a wide photo'),
      el('span', { className: 'text-muted', style: { fontSize: '15px', maxWidth: '380px' } },
        'Add 1 wide photo plus up to 4 optional close-ups (JPEG, PNG, or WebP).',
      ),
    );

    const mediaCol = el('div', { className: 'hs-split-main' },
      primary
        ? el('div', { className: 'hs-photo-stage' },
            el('img', { className: 'hs-photo-img', src: primary.url, alt: `Wide photo of ${zone || 'home area'}` }),
            el('span', { className: 'hs-photo-badge' }, `Wide photo · ${files.length} / 5`),
          )
        : dropzone,
      el('div', { style: { display: 'flex', flexWrap: 'wrap', gap: 'var(--space-2)', alignItems: 'center' } },
        files.length > 0 && files.length < 5
          ? el('label', { className: 'btn btn-secondary btn-body', style: { position: 'relative' } },
              icon('plus', 16),
              `Add close-up (${files.length}/5)`,
              el('input', {
                type: 'file',
                accept: 'image/jpeg,image/png,image/webp',
                multiple: true,
                className: 'sr-only',
                onChange: (e) => { addFiles(e.target.files); e.target.value = ''; },
              }),
            )
          : null,
        el('label', { className: 'btn btn-secondary btn-body', style: { position: 'relative' } },
          icon('camera', 16),
          'Take photo',
          cameraInput,
        ),
        ctx.isMock
          ? el('button', {
              className: 'btn btn-sage btn-body',
              type: 'button',
              disabled: busy,
              onClick: loadSampleDesk,
            }, icon('sparkles', 16), 'Load sample desk photo')
          : null,
      ),
      files.length > 0
        ? el('div', { className: 'hs-thumb-grid' },
            files.map((item, idx) =>
              el('div', { className: `hs-thumb-tile${idx === 0 ? ' is-selected' : ''}` },
                el('img', { src: item.url, alt: item.name }),
                el('button', {
                  className: 'hs-thumb-remove',
                  type: 'button',
                  'aria-label': `Remove photo ${idx + 1}`,
                  disabled: busy,
                  onClick: () => {
                    if (item.revoke) URL.revokeObjectURL(item.url);
                    files.splice(idx, 1);
                    render();
                  },
                }, icon('x', 14)),
              ),
            ),
          )
        : null,
    );

    const sideCol = el('aside', { className: 'hs-split-side' },
      el('div', null,
        el('div', { className: 'card-kicker' }, 'Step 1 · Scan'),
        el('h1', { style: { marginTop: 'var(--space-2)' } }, 'Photograph one area of your home'),
        el('p', { style: { fontSize: '16px', margin: 0 } },
          'One wide photo, plus up to four close-ups. HomeSteps only lists objects it can actually see — you confirm every one.',
        ),
      ),
      el('div', { className: 'field' },
        el('label', { for: 'hs-zone-input' }, 'Area / zone name'),
        el('input', {
          id: 'hs-zone-input',
          className: 'input input-light',
          type: 'text',
          value: zone,
          placeholder: 'e.g. School bag area, Study desk, Dining mat',
          disabled: busy,
          onInput: (e) => { zone = e.target.value; },
        }),
      ),
      el('div', { className: 'hs-callout hs-callout-sage' },
        el('div', { className: 'hs-callout-title' }, icon('shield', 18), 'Before you upload'),
        el('div', null,
          'Objects only — no people, faces, private documents or screens. Use staged demo photos only; bedrooms and bathrooms are best left out.',
        ),
      ),
      el('label', { style: { display: 'flex', gap: 'var(--space-2)', alignItems: 'flex-start', fontSize: '14px', cursor: 'pointer' } },
        el('input', {
          type: 'checkbox',
          checked: consent,
          disabled: busy,
          style: { marginTop: '2px' },
          onChange: (e) => { consent = e.target.checked; render(); },
        }),
        el('span', null, 'I understand these staged object-only photos are used to build a practice lesson (live mode sends photos to Google Gemini API).'),
      ),
      errMsg ? errorState(errMsg) : null,
      el('div', { style: { display: 'flex', flexWrap: 'wrap', gap: 'var(--space-2)', alignItems: 'center' } },
        el('button', {
          className: 'btn btn-primary btn-lg',
          type: 'button',
          disabled: busy || !consent || files.length === 0,
          onClick: submitScan,
        },
          icon('camera', 18),
          busy ? 'Looking for objects…' : 'Find objects',
        ),
        el('button', {
          className: 'btn btn-ghost btn-body',
          type: 'button',
          disabled: busy,
          onClick: () => ctx.go('/parent'),
        }, 'Back to library'),
      ),
    );

    root.appendChild(el('section', { className: 'hs-split' }, mediaCol, sideCol));
  };

  render();
  return revokeAll;
}

function mountScanConfirm(root, ctx, scanId) {
  let disposed = false;
  let scan = null;
  let objects = [];
  let activePhotoIdx = 0;
  let newLabel = '';
  let newPhotoId = '';
  let busy = false;
  let loadErr = '';
  let actionErr = '';
  let cleanups = [];

  const runCleanups = () => {
    cleanups.forEach((fn) => { try { fn(); } catch {} });
    cleanups = [];
  };

  const load = async () => {
    clear(root);
    root.appendChild(loadingState('Loading scan results…'));
    loadErr = '';
    try {
      scan = await ctx.api(`/api/home/scans/${encodeURIComponent(scanId)}`);
      if (disposed) return;
      ctx.state.lastScanId = scan.id;
      objects = (scan.objects || []).map((o) => ({ ...o }));
      activePhotoIdx = 0;
      newPhotoId = (scan.photos && scan.photos[0]) ? scan.photos[0].id : '';
      render();
    } catch (err) {
      if (disposed) return;
      loadErr = err.detail || 'Could not load this scan.';
      clear(root);
      root.appendChild(errorState(loadErr, () => ctx.go('/parent/scan'), 'Start a new scan'));
    }
  };

  const addObject = () => {
    const label = newLabel.trim();
    if (!label || !scan || !scan.photos.length) return;
    const targetPhotoId = newPhotoId || scan.photos[activePhotoIdx]?.id || scan.photos[0].id;
    objects.push({
      id: '',
      label,
      photo_id: targetPhotoId,
      bbox: null,
      confirmed: true,
    });
    newLabel = '';
    actionErr = '';
    render();
    // Ask Google AI where the hand-added object is, so it gets a box to review too.
    const added = objects[objects.length - 1];
    locateAdded(ctx, root, { scanId: scan.id, object: added, isListed: () => !disposed && objects.includes(added), render });
  };

  const confirmObjects = async () => {
    if (busy) return;
    const confirmedItems = objects.filter((o) => o.confirmed);
    if (confirmedItems.length === 0) {
      actionErr = 'Please confirm at least one visible object before continuing.';
      render();
      return;
    }
    busy = true;
    actionErr = '';
    render();
    try {
      const updated = await ctx.api(`/api/home/scans/${encodeURIComponent(scan.id)}`, {
        method: 'PATCH',
        body: {
          objects: confirmedItems.map((o) => ({
            id: o.id || '',
            label: o.label.trim(),
            photo_id: o.photo_id,
            bbox: o.bbox ?? null,
            confirmed: true,
          })),
          status: 'confirmed',
        },
      });
      if (disposed) return;
      ctx.showToast(`Confirmed ${updated.objects.filter((o) => o.confirmed).length} visible objects.`);
      ctx.go(`/parent/skill?scan_id=${encodeURIComponent(updated.id)}`);
    } catch (err) {
      if (disposed) return;
      busy = false;
      actionErr = err.detail || 'Could not save object confirmation.';
      render();
    }
  };

  const render = () => {
    runCleanups();
    clear(root);
    if (!scan) return;

    const photos = scan.photos || [];
    const activePhoto = photos[activePhotoIdx] || photos[0];
    const activeBoxes = activePhoto
      ? objects
          .filter((o) => o.photo_id === activePhoto.id && Array.isArray(o.bbox))
          .map((o) => ({
            bbox: o.bbox,
            label: o.label,
            variant: o.confirmed ? 'primary' : 'unchecked',
          }))
      : [];

    const checkedCount = objects.filter((o) => o.confirmed).length;

    const mediaCol = el('div', { className: 'hs-split-main' },
      activePhoto
        ? photoWithBoxes({
            src: activePhoto.url,
            alt: activePhoto.label || scan.zone,
            boxes: activeBoxes,
            badgeText: activePhoto.label || scan.zone,
            onCleanup: (fn) => cleanups.push(fn),
          })
        : emptyState({ title: 'No photo available', body: 'Upload a new photo to scan.' }),
      photos.length > 1
        ? el('div', { className: 'hs-thumb-grid' },
            photos.map((p, idx) =>
              el('button', {
                type: 'button',
                className: `hs-thumb-tile${idx === activePhotoIdx ? ' is-selected' : ''}`,
                style: { padding: 0, cursor: 'pointer' },
                'aria-label': `View photo ${idx + 1}: ${p.label}`,
                onClick: () => { activePhotoIdx = idx; newPhotoId = p.id; render(); },
              },
                el('img', { src: p.url, alt: p.label }),
              ),
            ),
          )
        : null,
    );

    const addInput = el('input', {
      className: 'input input-light',
      type: 'text',
      placeholder: 'Add an object you can see in the photo',
      value: newLabel,
      disabled: busy,
      style: { flex: '1', minWidth: '180px' },
      onInput: (e) => { newLabel = e.target.value; },
      onKeydown: (e) => { if (e.key === 'Enter') { e.preventDefault(); addObject(); } },
    });

    const sideCol = el('aside', { className: 'hs-split-side' },
      el('div', null,
        el('div', { className: 'card-kicker' }, 'Step 2 · Confirm objects'),
        el('h2', { style: { marginTop: 'var(--space-2)' } }, `Is this what's in ${scan.zone}?`),
        el('p', { style: { fontSize: '15px', margin: 0 } },
          'Tick only visible objects, rename them the way your child says them, or remove anything wrong. Lessons can only use confirmed objects.',
        ),
      ),

      objects.length === 0
        ? el('div', { className: 'hs-callout hs-callout-warm' },
            el('div', { className: 'hs-callout-title' }, icon('alert', 17), 'No objects auto-detected'),
            el('div', null,
              ctx.isMock
                ? 'Local mock mode never pretends to recognise arbitrary photos. Add the visible objects manually below to build your lesson.'
                : (ctx.state.health?.demo_mode
                    ? 'Sample mode (DEMO_MODE=1) does not run live vision recognition. Add the visible objects manually below — to try the sample school-bag template, include a bag, notebook, and water bottle.'
                    : 'No visible objects were returned for this photo. Add the visible objects manually below.'),
            ),
          )
        : null,

      el('div', { style: { display: 'flex', flexDirection: 'column', gap: 'var(--space-2)' } },
        objects.map((o, idx) =>
          el('div', { className: 'hs-obj-row' },
            el('input', {
              type: 'checkbox',
              checked: o.confirmed,
              disabled: busy,
              'aria-label': `Confirm ${o.label}`,
              onChange: (e) => { objects[idx].confirmed = e.target.checked; render(); },
            }),
            el('input', {
              className: 'input input-light',
              type: 'text',
              value: o.label,
              disabled: busy,
              'aria-label': `Object ${idx + 1} label`,
              style: { flex: '1', minWidth: 0, fontWeight: '600' },
              onInput: (e) => { objects[idx].label = e.target.value; },
            }),
            el('span', { className: o.bbox ? 'tag tag-accent-2' : 'tag tag-neutral' }, o.bbox ? 'In photo' : 'No highlight'),
            el('button', {
              className: 'btn btn-danger-ghost',
              type: 'button',
              disabled: busy,
              'aria-label': `Remove ${o.label}`,
              onClick: () => { objects.splice(idx, 1); render(); },
            }, icon('trash', 16)),
          ),
        ),
        el('div', { style: { display: 'flex', gap: 'var(--space-2)', marginTop: '4px', flexWrap: 'wrap' } },
          addInput,
          photos.length > 1
            ? el('select', {
                className: 'input input-light',
                style: { width: 'auto', minWidth: '130px' },
                'aria-label': 'Photo for new object',
                value: newPhotoId,
                onChange: (e) => { newPhotoId = e.target.value; },
              },
                photos.map((p, i) => el('option', { value: p.id, selected: p.id === newPhotoId }, `Photo ${i + 1}`)),
              )
            : null,
          el('button', {
            className: 'btn btn-secondary btn-body',
            type: 'button',
            disabled: busy,
            onClick: addObject,
          }, icon('plus', 16), 'Add'),
        ),
      ),

      el('p', { className: 'text-muted', style: { fontSize: '13px', margin: 0 } },
        'Only visible items are listed. Nothing inside cupboards or out of frame is guessed.',
      ),

      actionErr ? errorState(actionErr) : null,

      el('div', { style: { display: 'flex', flexWrap: 'wrap', gap: 'var(--space-2)', alignItems: 'center' } },
        el('button', {
          className: 'btn btn-primary btn-lg',
          type: 'button',
          disabled: busy || checkedCount === 0,
          onClick: confirmObjects,
        }, icon('check', 18), busy ? 'Saving…' : `Confirm ${checkedCount} object${checkedCount === 1 ? '' : 's'}`),
        el('button', {
          className: 'btn btn-ghost btn-body',
          type: 'button',
          disabled: busy,
          onClick: () => ctx.go('/parent/scan'),
        }, 'Scan another area'),
      ),
    );

    root.appendChild(el('section', { className: 'hs-split' }, mediaCol, sideCol));
  };

  load();
  return () => { disposed = true; runCleanups(); };
}

/* ── #/parent/skill?scan_id=... — Step 3 Plan Goal & Settings ───────────── */

export function mountParentSkill(root, ctx) {
  let disposed = false;
  const scanId = ctx.params.get('scan_id');
  let scan = null;
  let kind = 'skill'; // "tour" when the photo came from the child: the draft introduces what is in it
  let goal = 'Pack my school bag';
  let settings = {
    reading_level: 'pre_reader',
    language: 'en',
    sensory_mode: 'calm',
    audio_enabled: true,
    support_level: 'full',
    interest: 'dinosaurs',
  };
  let busy = false;
  let errMsg = '';

  const load = async () => {
    if (!scanId) {
      clear(root);
      root.appendChild(emptyState({
        title: 'Choose a scanned area first',
        body: 'Photograph one area of your home and confirm visible objects before choosing a skill.',
        actionLabel: 'Go to Scan',
        onAction: () => ctx.go('/parent/scan'),
      }));
      return;
    }
    clear(root);
    root.appendChild(loadingState('Loading confirmed objects…'));
    try {
      scan = await ctx.api(`/api/home/scans/${encodeURIComponent(scanId)}`);
      if (disposed) return;
      ctx.state.lastScanId = scan.id;
      if (scan.status !== 'confirmed' || !(scan.objects || []).some((o) => o.confirmed)) {
        clear(root);
        root.appendChild(emptyState({
          title: 'Confirm objects before planning',
          body: 'This scan is still a draft. Confirm at least one visible object first.',
          actionLabel: 'Review scan objects',
          onAction: () => ctx.go(`/parent/scan?scan_id=${encodeURIComponent(scan.id)}`),
        }));
        return;
      }
      kind = await lessonKindFor(ctx, scan.id);
      if (disposed) return;
      if (kind === 'tour') goal = TOUR_GOAL;
      render();
    } catch (err) {
      if (disposed) return;
      clear(root);
      root.appendChild(errorState(err.detail || 'Could not load scan.', () => ctx.go('/parent/scan'), 'Start new scan'));
    }
  };

  const generateDraft = async () => {
    if (busy) return;
    if (!goal.trim()) {
      errMsg = 'Please enter a daily-living goal.';
      render();
      return;
    }
    busy = true;
    errMsg = '';
    render();
    try {
      const lesson = await ctx.api('/api/lessons', {
        method: 'POST',
        body: {
          scan_id: scan.id,
          goal: goal.trim(),
          ...(kind === 'tour' ? { kind } : {}),
          settings: {
            ...settings,
            interest: (settings.interest || '').trim(),
          },
        },
      });
      if (disposed) return;
      ctx.state.lastLessonId = lesson.id;
      ctx.go(`/parent/review?lesson_id=${encodeURIComponent(lesson.id)}`);
    } catch (err) {
      if (disposed) return;
      busy = false;
      errMsg = err.detail || 'Could not draft lesson. Please adjust the goal or retry.';
      render();
    }
  };

  const render = () => {
    clear(root);
    if (!scan) return;
    const confirmed = (scan.objects || []).filter((o) => o.confirmed);

    const leftCol = el('div', { className: 'hs-split-main', style: { gap: 'var(--space-6)' } },
      el('div', null,
        el('div', { className: 'card-kicker' }, 'Step 3 · Plan'),
        el('h1', { style: { marginTop: 'var(--space-2)' } }, 'What will you practise?'),
      ),
      kind === 'tour' ? tourNotice() : null,
      el('div', { className: 'field' },
        el('label', { for: 'hs-goal-input' }, 'Daily-living goal'),
        el('input', {
          id: 'hs-goal-input',
          className: 'input input-light',
          type: 'text',
          value: goal,
          disabled: busy,
          style: { fontSize: '18px', minHeight: '52px', fontWeight: '600' },
          onInput: (e) => { goal = e.target.value; },
        }),
        el('div', { style: { display: 'flex', flexWrap: 'wrap', gap: 'var(--space-2)', marginTop: 'var(--space-3)' } },
          GOAL_PRESETS.map((preset) =>
            el('button', {
              className: 'btn btn-secondary btn-body',
              type: 'button',
              disabled: busy,
              style: { fontSize: '13px' },
              onClick: () => { goal = preset; errMsg = ''; render(); },
            }, preset),
          ),
        ),
      ),
      el('div', { className: 'hs-settings-grid' },
        SETTING_GROUPS.map((group) =>
          el('div', { className: 'field' },
            el('label', null, group.label),
            el('div', { className: 'seg', role: 'radiogroup', 'aria-label': group.label },
              group.opts.map(([val, label]) =>
                el('label', { className: 'seg-opt' },
                  el('input', {
                    type: 'radio',
                    name: `hs-set-${group.key}`,
                    checked: settings[group.key] === val,
                    disabled: busy,
                    onChange: () => { settings[group.key] = val; render(); },
                  }),
                  label,
                ),
              ),
            ),
          ),
        ),
        el('div', { className: 'field' },
          el('label', { for: 'hs-interest-input' }, 'Interest (sets tone only — never changes objects)'),
          el('input', {
            id: 'hs-interest-input',
            className: 'input input-light',
            type: 'text',
            value: settings.interest,
            placeholder: 'e.g. dinosaurs, trains, space',
            disabled: busy,
            onInput: (e) => { settings.interest = e.target.value; },
          }),
        ),
      ),
    );

    const sideCol = el('aside', { className: 'hs-split-side', style: { paddingTop: 'var(--space-4)' } },
      el('div', { className: 'card' },
        el('div', { className: 'card-title' }, `Using ${confirmed.length} confirmed object${confirmed.length === 1 ? '' : 's'}`),
        el('div', { style: { display: 'flex', flexWrap: 'wrap', gap: '6px' } },
          confirmed.map((o) => el('span', { className: 'tag tag-accent' }, o.label)),
        ),
        el('button', {
          className: 'btn btn-ghost btn-body',
          type: 'button',
          style: { alignSelf: 'flex-start', paddingLeft: 0 },
          disabled: busy,
          onClick: () => ctx.go(`/parent/scan?scan_id=${encodeURIComponent(scan.id)}`),
        }, icon('arrowLeft', 15), 'Edit objects'),
      ),
      el('div', { className: 'hs-callout hs-callout-sage' },
        el('div', { className: 'hs-callout-title' }, icon('shield', 18), 'Low-risk tasks only'),
        el('div', null,
          'No heat, knives or sharp tools, electrical items, medication, chemicals or unsupervised travel. Every step is yours to review before your child sees it.',
        ),
      ),
      errMsg ? errorState(errMsg) : null,
      el('button', {
        className: 'btn btn-primary btn-lg',
        type: 'button',
        disabled: busy,
        style: { alignSelf: 'flex-start' },
        onClick: generateDraft,
      }, icon('sparkles', 18), busy ? 'Drafting steps…' : 'Draft the lesson'),
    );

    root.appendChild(el('section', { className: 'hs-split' }, leftCol, sideCol));
  };

  load();
  return () => { disposed = true; };
}

/* ── #/parent/review?lesson_id=... — Step 4 Review & Publish ────────────── */

export function mountParentReview(root, ctx) {
  let disposed = false;
  const lessonId = ctx.params.get('lesson_id');
  let lesson = null;
  let scan = null;
  let safetyOk = false;
  let dirty = false;
  let busy = false;
  let errMsg = '';
  let cleanups = [];

  const runCleanups = () => {
    cleanups.forEach((fn) => { try { fn(); } catch {} });
    cleanups = [];
  };

  const load = async () => {
    if (!lessonId) {
      clear(root);
      root.appendChild(emptyState({
        title: 'Select a lesson to review',
        body: 'Pick a draft or published lesson from your library.',
        actionLabel: 'Go to Lesson Library',
        onAction: () => ctx.go('/parent'),
      }));
      return;
    }
    clear(root);
    root.appendChild(loadingState('Loading lesson…'));
    try {
      lesson = await ctx.api(`/api/lessons/${encodeURIComponent(lessonId)}`);
      if (disposed) return;
      ctx.state.lastLessonId = lesson.id;
      ctx.state.lastScanId = lesson.scan_id;
      try {
        scan = await ctx.api(`/api/home/scans/${encodeURIComponent(lesson.scan_id)}`);
      } catch {
        scan = null;
      }
      if (disposed) return;
      render();
    } catch (err) {
      if (disposed) return;
      clear(root);
      root.appendChild(errorState(err.detail || 'Could not load lesson.', () => ctx.go('/parent'), 'Back to library'));
    }
  };

  const saveDraft = async (silent = false) => {
    if (lesson.status === 'published') return true;
    const updated = await ctx.api(`/api/lessons/${encodeURIComponent(lesson.id)}`, {
      method: 'PATCH',
      body: {
        title: lesson.title,
        goal: lesson.goal,
        settings: lesson.settings,
        steps: lesson.steps,
      },
    });
    lesson = updated;
    dirty = false;
    if (!silent) ctx.showToast('Draft changes saved.');
    return true;
  };

  const handleSave = async () => {
    if (busy) return;
    busy = true;
    errMsg = '';
    render();
    try {
      await saveDraft(false);
    } catch (err) {
      errMsg = err.detail || 'Could not save draft changes.';
    } finally {
      busy = false;
      if (!disposed) render();
    }
  };

  const previewFilm = async () => {
    if (busy) return;
    try {
      if (dirty) await saveDraft(true); // the film shows the lesson as saved
    } catch (err) {
      errMsg = err.detail || 'Could not save the draft, so the film was not opened.';
      render();
      return;
    }
    openFilm(ctx, { lessonId: lesson.id, pickGuide: true, sensoryMode: lesson.settings?.sensory_mode });
  };

  const handlePublish = async () => {
    if (busy || !safetyOk) return;
    busy = true;
    errMsg = '';
    render();
    try {
      if (dirty) await saveDraft(true);
      const published = await ctx.api(`/api/lessons/${encodeURIComponent(lesson.id)}/publish`, {
        method: 'POST',
        body: { adult_confirmed: true },
      });
      if (disposed) return;
      lesson = published;
      dirty = false;
      ctx.showToast('Lesson published and ready for Child Space.');
    } catch (err) {
      errMsg = err.detail || 'Could not publish lesson. Please review all fields.';
    } finally {
      busy = false;
      if (!disposed) render();
    }
  };

  const render = () => {
    runCleanups();
    clear(root);
    if (!lesson) return;

    const isPublished = lesson.status === 'published';
    const objMap = new Map((scan?.objects || []).map((o) => [o.id, o]));

    const section = el('section', { className: 'hs-section' },
      el('div', { className: 'hs-page-head' },
        el('div', { className: 'hs-page-head-copy', style: { width: '100%' } },
          el('div', { style: { display: 'flex', alignItems: 'center', gap: 'var(--space-2)', flexWrap: 'wrap' } },
            el('span', { className: 'card-kicker' }, 'Step 4 · Review'),
            el('span', { className: isPublished ? 'tag tag-accent-2' : 'tag tag-neutral' },
              isPublished ? 'Published · read-only' : 'Draft',
            ),
          ),
          isPublished
            ? el('h1', { style: { marginTop: 'var(--space-2)' } }, lesson.title)
            : el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 'var(--space-3)', marginTop: 'var(--space-2)' } },
                el('div', { className: 'field' },
                  el('label', { for: 'hs-lesson-title' }, 'Lesson title'),
                  el('input', {
                    id: 'hs-lesson-title',
                    className: 'input input-light',
                    type: 'text',
                    value: lesson.title,
                    disabled: busy,
                    style: { fontFamily: 'var(--font-heading)', fontSize: '20px' },
                    onInput: (e) => { lesson.title = e.target.value; dirty = true; },
                  }),
                ),
                el('div', { className: 'field' },
                  el('label', { for: 'hs-lesson-goal' }, 'Daily-living goal'),
                  el('input', {
                    id: 'hs-lesson-goal',
                    className: 'input input-light',
                    type: 'text',
                    value: lesson.goal,
                    disabled: busy,
                    onInput: (e) => { lesson.goal = e.target.value; dirty = true; },
                  }),
                ),
              ),
          el('p', { style: { fontSize: '15px', margin: '8px 0 0' } },
            isPublished
              ? `Goal: ${lesson.goal}. Published lessons are read-only so Child Space always sees the exact approved steps.`
              : 'One small, literal action per step, each tied to a real object in your photo. Edit anything before you publish.',
          ),
        ),
      ),

      errMsg ? errorState(errMsg) : null,

      el('div', { style: { display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' } },
        (lesson.steps || []).map((step, idx) => {
          const stepBoxes = (step.object_ids || [])
            .map((oid) => objMap.get(oid))
            .filter((o) => o && o.photo_id === step.photo_id && Array.isArray(o.bbox))
            .map((o, bi) => ({
              bbox: o.bbox,
              variant: bi === 0 ? 'primary' : 'secondary',
            }));
          const stepObjLabels = (step.object_ids || []).map((oid) => objMap.get(oid)?.label || oid);

          return el('article', { className: 'hs-step-review-card' },
            el('div', { className: 'hs-step-review-media' },
              photoWithBoxes({
                src: step.photo_url,
                alt: `Step ${idx + 1}: ${step.title}`,
                boxes: stepBoxes,
                small: true,
                onCleanup: (fn) => cleanups.push(fn),
              }),
              el('div', { style: { display: 'flex', flexWrap: 'wrap', gap: '6px' } },
                stepObjLabels.map((lbl) => el('span', { className: 'tag tag-accent' }, lbl)),
              ),
            ),
            el('div', { className: 'hs-step-review-fields' },
              el('div', { style: { gridColumn: '1 / -1', display: 'flex', alignItems: 'center', gap: 'var(--space-3)' } },
                el('span', { className: 'hs-step-num-badge' }, idx + 1),
                el('input', {
                  className: 'input',
                  type: 'text',
                  value: step.title,
                  disabled: isPublished || busy,
                  'aria-label': `Step ${idx + 1} title`,
                  style: { fontFamily: 'var(--font-heading)', fontSize: '20px', background: isPublished ? 'transparent' : 'var(--color-neutral-100)', borderColor: isPublished ? 'transparent' : undefined },
                  onInput: (e) => { step.title = e.target.value; dirty = true; },
                }),
              ),
              el('div', { className: 'field', style: { gridColumn: '1 / -1' } },
                el('label', null, 'What your child sees'),
                el('input', {
                  className: 'input input-light',
                  type: 'text',
                  value: step.instruction,
                  disabled: isPublished || busy,
                  style: { fontSize: '17px', fontWeight: '600', minHeight: '44px' },
                  onInput: (e) => { step.instruction = e.target.value; dirty = true; },
                }),
              ),
              el('div', { className: 'field' },
                el('label', null, 'What the guide says'),
                el('input', {
                  className: 'input input-light',
                  type: 'text',
                  value: step.narration,
                  disabled: isPublished || busy,
                  onInput: (e) => { step.narration = e.target.value; dirty = true; },
                }),
              ),
              el('div', { className: 'field' },
                el('label', null, 'Hint'),
                el('input', {
                  className: 'input input-light',
                  type: 'text',
                  value: step.hint,
                  disabled: isPublished || busy,
                  onInput: (e) => { step.hint = e.target.value; dirty = true; },
                }),
              ),
              el('div', { className: 'field' },
                el('label', null, 'Done when'),
                el('input', {
                  className: 'input input-light',
                  type: 'text',
                  value: step.completion_criteria,
                  disabled: isPublished || busy,
                  onInput: (e) => { step.completion_criteria = e.target.value; dirty = true; },
                }),
              ),
              el('label', { style: { display: 'flex', alignItems: 'center', gap: 'var(--space-2)', fontSize: '14px', fontWeight: '600', alignSelf: 'end', minHeight: '40px', cursor: isPublished ? 'default' : 'pointer' } },
                el('input', {
                  type: 'checkbox',
                  checked: Boolean(step.adult_required),
                  disabled: isPublished || busy,
                  onChange: (e) => { step.adult_required = e.target.checked; dirty = true; },
                }),
                'A grown-up helps or checks this step',
              ),
            ),
          );
        }),
      ),

      !isPublished
        ? el('div', { className: 'hs-publish-bar' },
            el('label', { style: { display: 'flex', alignItems: 'center', gap: 'var(--space-2)', fontSize: '15px', fontWeight: '600', marginRight: 'auto', cursor: 'pointer' } },
              el('input', {
                type: 'checkbox',
                checked: safetyOk,
                disabled: busy,
                onChange: (e) => { safetyOk = e.target.checked; render(); },
              }),
              "I've checked every step is safe and right for my child.",
            ),
            el('button', {
              className: 'btn btn-secondary btn-body',
              type: 'button',
              disabled: busy,
              onClick: handleSave,
            }, 'Save draft'),
            el('button', {
              className: 'btn btn-secondary btn-body',
              type: 'button',
              disabled: busy,
              onClick: previewFilm,
            }, icon('play', 16), 'Preview film'),
            el('button', {
              className: 'btn btn-secondary btn-body',
              type: 'button',
              disabled: busy,
              onClick: () => ctx.go(`/parent/skill?scan_id=${encodeURIComponent(lesson.scan_id)}`),
            }, 'Back to plan'),
            el('button', {
              className: 'btn btn-primary btn-lg',
              type: 'button',
              disabled: busy || !safetyOk,
              onClick: handlePublish,
            }, icon('check', 18), busy ? 'Publishing…' : 'Publish lesson'),
          )
        : el('div', { style: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 'var(--space-3)' } },
            el('button', {
              className: 'btn btn-primary btn-lg',
              type: 'button',
              onClick: () => ctx.go(`/child?lesson_id=${encodeURIComponent(lesson.id)}`),
            }, 'Start child practice', icon('arrowRight', 18)),
            el('button', {
              className: 'btn btn-secondary btn-body',
              type: 'button',
              onClick: () => ctx.go(`/parent/history?lesson_id=${encodeURIComponent(lesson.id)}`),
            }, icon('clock', 16), 'See practice history'),
            el('button', {
              className: 'btn btn-secondary btn-body',
              type: 'button',
              onClick: previewFilm,
            }, icon('play', 16), 'Preview film'),
            el('button', {
              className: 'btn btn-ghost btn-body',
              type: 'button',
              onClick: () => ctx.go('/parent/scan'),
            }, 'Create new lesson'),
            el('span', { className: 'text-muted', style: { fontSize: '13px' } },
              "Published lessons can't be edited — create a new lesson to change steps.",
            ),
          ),
    );

    root.appendChild(section);
  };

  load();
  return () => { disposed = true; runCleanups(); };
}

/* ── #/parent/history — Practice History ────────────────────────────────── */

export function mountParentHistory(root, ctx) {
  let disposed = false;
  let selectedLessonId = ctx.params.get('lesson_id') || '';

  const render = async () => {
    clear(root);
    const wrap = el('section', { className: 'hs-section', style: { maxWidth: '960px' } });
    wrap.appendChild(loadingState('Loading practice history…'));
    root.appendChild(wrap);

    try {
      const [lessons, characters, sessions] = await Promise.all([
        ctx.api('/api/lessons'),
        ctx.api('/api/characters'),
        ctx.api(selectedLessonId ? `/api/sessions?lesson_id=${encodeURIComponent(selectedLessonId)}` : '/api/sessions'),
      ]);
      if (disposed) return;

      const lessonMap = new Map((lessons || []).map((l) => [l.id, l]));
      const charMap = new Map((characters || []).map((c) => [c.id, c]));
      const activeLesson = selectedLessonId ? lessonMap.get(selectedLessonId) : null;

      clear(wrap);
      wrap.appendChild(
        el('div', { className: 'hs-page-head' },
          el('div', { className: 'hs-page-head-copy' },
            el('div', { className: 'card-kicker' }, 'Practice history'),
            el('h1', { style: { marginTop: '6px' } }, activeLesson ? activeLesson.title : 'All practice sessions'),
            el('p', { style: { fontSize: '15px', margin: 0 } },
              'These are records of what happened in each session — not scores, and not a clinical measure of what your child can do on their own.',
            ),
          ),
          el('div', { className: 'field', style: { minWidth: '220px' } },
            el('label', { for: 'hs-history-filter' }, 'Filter by lesson'),
            el('select', {
              id: 'hs-history-filter',
              className: 'input input-light',
              value: selectedLessonId,
              onChange: (e) => {
                selectedLessonId = e.target.value;
                ctx.go(selectedLessonId ? `/parent/history?lesson_id=${encodeURIComponent(selectedLessonId)}` : '/parent/history');
              },
            },
              el('option', { value: '', selected: !selectedLessonId }, 'All lessons'),
              (lessons || []).map((l) =>
                el('option', { value: l.id, selected: l.id === selectedLessonId }, `${l.title} (${l.status})`),
              ),
            ),
          ),
        ),
      );

      if (!Array.isArray(sessions) || sessions.length === 0) {
        wrap.appendChild(emptyState({
          title: 'No practice sessions yet',
          body: "When your child practises a published lesson, each step's recorded outcome and hints will appear here.",
          actionLabel: 'Open Child Space',
          onAction: () => ctx.go(selectedLessonId ? `/child?lesson_id=${encodeURIComponent(selectedLessonId)}` : '/child'),
        }));
        return;
      }

      for (let i = 0; i < sessions.length; i += 1) {
        const ss = sessions[i];
        const les = lessonMap.get(ss.lesson_id);
        const guide = charMap.get(ss.character_id);
        const statusCls = ss.status === 'finished' ? 'tag tag-accent-2' : (ss.status === 'paused' ? 'tag tag-accent' : 'tag tag-neutral');
        const statusLabel = ss.status === 'finished' ? 'Finished' : (ss.status === 'paused' ? 'Paused' : 'In progress');
        const steps = les?.steps || [];

        wrap.appendChild(
          el('article', { className: 'card', style: { padding: 'var(--space-4) var(--space-6)' } },
            el('div', { style: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 'var(--space-2)' } },
              el('span', { className: 'card-title', style: { marginRight: 'auto' } },
                `${les ? les.title : ss.lesson_id} · with ${guide ? guide.name : ss.character_id}`,
              ),
              el('span', { className: 'tag tag-neutral' }, formatDateTime(ss.created_at)),
              el('span', { className: statusCls }, statusLabel),
            ),
            el('div', { className: 'table-wrap' },
              el('table', { className: 'table' },
                el('thead', null,
                  el('tr', null,
                    el('th', null, 'Step'),
                    el('th', null, 'Outcome'),
                    el('th', null, 'Recorded as'),
                    el('th', null, 'Hints'),
                  ),
                ),
                el('tbody', null,
                  steps.map((step) => {
                    const res = (ss.results || []).find((r) => r.step_id === step.id);
                    const outcomeText = !res ? 'Not reached' : (res.status === 'completed' ? 'Done' : 'Skipped');
                    const outcomeCls = !res ? 'tag tag-neutral' : (res.status === 'completed' ? 'tag tag-accent-2' : 'tag tag-accent');
                    const sourceText = !res
                      ? '—'
                      : ({
                          self_report: 'Child self-report',
                          adult_confirmed: 'Grown-up confirmed',
                          skipped: 'Skipped',
                        })[res.completion_source] || res.completion_source;
                    return el('tr', null,
                      el('td', { style: { fontWeight: '600' } }, step.title),
                      el('td', null, el('span', { className: outcomeCls }, outcomeText)),
                      el('td', null, sourceText),
                      el('td', null, res ? String(res.hints_used) : '—'),
                    );
                  }),
                ),
              ),
            ),
          ),
        );
      }

      wrap.appendChild(
        el('div', { className: 'hs-callout hs-callout-warm' },
          el('div', null,
            el('strong', null, 'Next time: '),
            'if you would like to try fewer prompts, create a new lesson with support set to "Visual" or "Minimal". HomeSteps never changes support levels automatically.',
          ),
        ),
      );
    } catch (err) {
      if (disposed) return;
      clear(wrap);
      wrap.appendChild(errorState(err.detail || 'Could not load practice history.', render));
    }
  };

  render();
  return () => { disposed = true; };
}
