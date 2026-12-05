/* Child Space screens:
   - #/child?lesson_id=...&character_id=...         Published lessons + saved guide picker
   - #/child/character?lesson_id=...                Drawing canvas (undo/eraser/clear) & upload */

import {
  assetStatusLabel,
  clear,
  el,
  emptyState,
  errorState,
  icon,
  loadingState,
} from '../components.js';
import { waitingBadge, waitingGuidePanel } from '../adult.js';
import { askPhotoCard } from '../ask.js';
import { isReady } from '../extra-api.js';

const PENS = [
  { color: '#201e1d', label: 'Charcoal' },
  { color: '#c67139', label: 'Terracotta' },
  { color: '#7a8a5e', label: 'Sage green' },
  { color: '#8c491a', label: 'Warm brown' },
  { color: '#3b6d8c', label: 'Soft blue' },
];

const CANVAS_BG = '#f9f4ed';

/* ── #/child — Published Lesson & Guide Picker ──────────────────────────── */

export function mountChildLanding(root, ctx) {
  let disposed = false;
  let lessons = [];
  let characters = [];
  let sessions = [];
  let selectedCharId = ctx.params.get('character_id') || ctx.state.lastCharacterId || '';
  const preferredLessonId = ctx.params.get('lesson_id') || ctx.state.lastLessonId || '';

  const load = async () => {
    clear(root);
    root.appendChild(loadingState('Getting your lessons ready…'));
    try {
      const [pubLessons, chars, allSessions] = await Promise.all([
        ctx.api('/api/lessons?status=published'),
        ctx.api('/api/characters'),
        ctx.api('/api/sessions').catch(() => []),
      ]);
      if (disposed) return;
      lessons = Array.isArray(pubLessons) ? pubLessons : [];
      characters = Array.isArray(chars) ? chars : [];
      sessions = Array.isArray(allSessions) ? allSessions : [];

      // Only a guide a grown-up has approved can be picked; waiting ones are shown, not used.
      if (!selectedCharId || !characters.some((c) => c.id === selectedCharId && isReady(c))) {
        selectedCharId = characters.find(isReady)?.id || '';
      }
      if (selectedCharId) ctx.state.lastCharacterId = selectedCharId;
      render();
    } catch (err) {
      if (disposed) return;
      clear(root);
      root.appendChild(errorState(err.detail || 'Could not load Child Space.', load));
    }
  };

  const render = () => {
    clear(root);
    const activeChar = characters.find((c) => c.id === selectedCharId) || null;
    const statusBadge = activeChar ? assetStatusLabel(activeChar.asset_status) : null;

    // Sort preferred lesson first so parent handoff is immediately prominent.
    const sortedLessons = [...lessons].sort((a, b) => {
      if (a.id === preferredLessonId) return -1;
      if (b.id === preferredLessonId) return 1;
      return 0;
    });

    const targetLessonForNewGuide = sortedLessons[0]?.id || preferredLessonId;
    const makeGuideUrl = targetLessonForNewGuide
      ? `/child/character?lesson_id=${encodeURIComponent(targetLessonForNewGuide)}`
      : '/child/character';

    const section = el('section', { className: 'hs-section' },
      el('div', { className: 'hs-child-hero-row' },
        el('div', { className: 'hs-avatar-circle' },
          activeChar
            ? el('img', { src: activeChar.avatar_url, alt: activeChar.name })
            : icon('sparkles', 38),
        ),
        el('div', { style: { marginRight: 'auto' } },
          el('h1', { style: { fontSize: 'clamp(32px, 4.5vw, 44px)', margin: 0 } },
            activeChar ? `Hi! I'm ${activeChar.name}.` : 'Choose your guide',
          ),
          el('p', { style: { fontSize: '19px', margin: '6px 0 0' } },
            activeChar
              ? (lessons.length > 0 ? 'Pick a lesson to practise together.' : 'A grown-up can prepare a lesson for us.')
              : 'Draw or upload a guide first to practise together.',
          ),
          statusBadge
            ? el('div', { style: { marginTop: '8px' } }, el('span', { className: statusBadge.cls }, statusBadge.text))
            : null,
        ),
        el('button', {
          className: 'btn btn-secondary btn-child btn-body',
          type: 'button',
          onClick: () => ctx.go(makeGuideUrl),
        }, icon('pencil', 20), characters.length > 0 ? 'Make a new guide' : 'Make your guide'),
      ),

      // Saved reusable guide picker
      characters.length > 0
        ? el('div', { style: { display: 'flex', flexDirection: 'column', gap: 'var(--space-2)' } },
            el('div', { className: 'card-kicker' }, 'Your guides (reusable across lessons)'),
            el('div', { className: 'hs-guide-picker', role: 'radiogroup', 'aria-label': 'Choose your guide' },
              characters.map((ch) => {
                const isSel = ch.id === selectedCharId;
                const badge = waitingBadge(ch) || assetStatusLabel(ch.asset_status);
                return el('button', {
                  type: 'button',
                  className: `hs-guide-tile${isSel ? ' is-selected' : ''}`,
                  role: 'radio',
                  'aria-checked': String(isSel),
                  onClick: () => {
                    if (!isReady(ch)) { ctx.showToast('A grown-up needs to check this guide first.'); return; }
                    selectedCharId = ch.id;
                    ctx.state.lastCharacterId = ch.id;
                    render();
                  },
                },
                  el('div', { className: 'hs-guide-tile-img' },
                    el('img', { src: ch.avatar_url, alt: ch.name }),
                  ),
                  el('span', { style: { fontFamily: 'var(--font-heading)', fontSize: '18px' } }, ch.name),
                  el('span', { className: badge.cls, style: { fontSize: '11px' } }, badge.text),
                );
              }),
            ),
          )
        : null,

      askPhotoCard(ctx),

      // Published lessons
      el('div', { style: { display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' } },
        el('div', { className: 'card-kicker' }, 'Ready lessons'),
        sortedLessons.length === 0
          ? emptyState({
              title: 'Ask a grown-up to prepare a lesson',
              body: 'No published lessons are ready yet. A grown-up can photograph a home area and publish a lesson in Parent Space.',
              actionLabel: 'Go to grown-up mode',
              onAction: () => ctx.go('/parent'),
            })
          : sortedLessons.map((lesson) => {
              const thumb = lesson.steps && lesson.steps[0] ? lesson.steps[0].photo_url : null;
              const isPreferred = lesson.id === preferredLessonId;
              const resumable = activeChar
                ? sessions.find((s) => s.lesson_id === lesson.id && s.character_id === activeChar.id && (s.status === 'paused' || s.status === 'active'))
                : null;

              const openTrain = (resumeSessionId = null) => {
                if (!activeChar) {
                  ctx.go(`/child/character?lesson_id=${encodeURIComponent(lesson.id)}`);
                  return;
                }
                const q = new URLSearchParams({
                  lesson_id: lesson.id,
                  character_id: activeChar.id,
                });
                if (resumeSessionId) q.set('session_id', resumeSessionId);
                ctx.go(`/train?${q.toString()}`);
              };

              return el('div', { style: { display: 'flex', flexDirection: 'column', gap: '8px', maxWidth: '820px' } },
                el('button', {
                  type: 'button',
                  className: `hs-child-lesson-card${isPreferred ? ' is-highlighted' : ''}`,
                  onClick: () => openTrain(null),
                },
                  thumb
                    ? el('div', { className: 'hs-child-lesson-thumb' },
                        el('img', { src: thumb, alt: lesson.title }),
                      )
                    : null,
                  el('div', { style: { flex: '1', minWidth: '200px', display: 'flex', flexDirection: 'column', gap: '8px' } },
                    isPreferred ? el('span', { className: 'tag tag-accent-2', style: { alignSelf: 'flex-start' } }, 'Selected for you') : null,
                    el('span', { style: { fontFamily: 'var(--font-heading)', fontSize: 'clamp(24px, 3vw, 32px)', lineHeight: '1.1' } }, lesson.title),
                    el('span', { style: { fontSize: '18px', color: 'var(--color-neutral-800)' } }, `${(lesson.steps || []).length} calm steps`),
                  ),
                  el('span', { className: 'hs-child-go-circle', 'aria-hidden': 'true' }, icon('arrowRight', 28)),
                ),
                resumable
                  ? el('div', { style: { display: 'flex', alignItems: 'center', gap: 'var(--space-2)', paddingLeft: '8px' } },
                      el('button', {
                        className: 'btn btn-sage btn-body',
                        type: 'button',
                        onClick: () => openTrain(resumable.id),
                      },
                        icon('play', 16),
                        `Resume paused practice (step ${resumable.current_step_index + 1} of ${(lesson.steps || []).length})`,
                      ),
                    )
                  : null,
              );
            }),
      ),
    );

    root.appendChild(section);
  };

  load();
  return () => { disposed = true; };
}

/* ── #/child/character — Drawing Canvas & Upload Character Maker ────────── */

export function mountChildCharacter(root, ctx) {
  let disposed = false;
  const lessonId = ctx.params.get('lesson_id') || ctx.state.lastLessonId || '';

  let sourceMode = 'draw'; // 'draw' | 'photo'
  let penColor = PENS[2].color;
  let eraserOn = false;
  let guideName = '';
  let hasStroke = false;
  let undoStack = []; // ImageData snapshots
  let photoFile = null;
  let photoPreviewUrl = null;
  let busy = false;
  let errMsg = '';
  let createdChar = null;
  let canvasEl = null;

  const cleanupPreview = () => {
    if (photoPreviewUrl) {
      URL.revokeObjectURL(photoPreviewUrl);
      photoPreviewUrl = null;
    }
  };

  const resetCanvasBitmap = (canvas) => {
    const c2d = canvas.getContext('2d', { willReadFrequently: true });
    c2d.fillStyle = CANVAS_BG;
    c2d.fillRect(0, 0, canvas.width, canvas.height);
    c2d.lineCap = 'round';
    c2d.lineJoin = 'round';
  };

  const initCanvas = (canvas) => {
    canvasEl = canvas;
    resetCanvasBitmap(canvas);
    const c2d = canvas.getContext('2d', { willReadFrequently: true });

    // Restore latest snapshot if re-rendered while drawing
    if (undoStack.length > 0) {
      c2d.putImageData(undoStack[undoStack.length - 1], 0, 0);
    }

    let drawing = false;
    let last = null;

    const getPos = (e) => {
      const rect = canvas.getBoundingClientRect();
      return [
        ((e.clientX - rect.left) * canvas.width) / rect.width,
        ((e.clientY - rect.top) * canvas.height) / rect.height,
      ];
    };

    const pushSnapshot = () => {
      const snap = c2d.getImageData(0, 0, canvas.width, canvas.height);
      undoStack.push(snap);
      if (undoStack.length > 25) undoStack.shift();
    };

    canvas.addEventListener('pointerdown', (e) => {
      if (busy) return;
      e.preventDefault();
      if (undoStack.length === 0) pushSnapshot();
      drawing = true;
      last = getPos(e);
      canvas.setPointerCapture(e.pointerId);

      const strokeColor = eraserOn ? CANVAS_BG : penColor;
      const radius = eraserOn ? 14 : 7;
      c2d.fillStyle = strokeColor;
      c2d.beginPath();
      c2d.arc(last[0], last[1], radius, 0, Math.PI * 2);
      c2d.fill();

      if (!hasStroke && !eraserOn) {
        hasStroke = true;
        updateActionButtons();
      }
    });

    canvas.addEventListener('pointermove', (e) => {
      if (!drawing || busy) return;
      e.preventDefault();
      const next = getPos(e);
      c2d.strokeStyle = eraserOn ? CANVAS_BG : penColor;
      c2d.lineWidth = eraserOn ? 28 : 14;
      c2d.lineCap = 'round';
      c2d.lineJoin = 'round';
      c2d.beginPath();
      c2d.moveTo(last[0], last[1]);
      c2d.lineTo(next[0], next[1]);
      c2d.stroke();
      last = next;
    });

    const endStroke = () => {
      if (!drawing) return;
      drawing = false;
      pushSnapshot();
      updateActionButtons();
    };
    canvas.addEventListener('pointerup', endStroke);
    canvas.addEventListener('pointercancel', endStroke);
  };

  let makeBtnRef = null;
  let undoBtnRef = null;

  const updateActionButtons = () => {
    if (makeBtnRef) {
      makeBtnRef.disabled = busy || (sourceMode === 'photo' ? !photoFile : !hasStroke);
    }
    if (undoBtnRef) {
      undoBtnRef.disabled = busy || undoStack.length <= 1;
    }
  };

  const handleUndo = () => {
    if (!canvasEl || undoStack.length <= 1) return;
    undoStack.pop();
    const prev = undoStack[undoStack.length - 1];
    const c2d = canvasEl.getContext('2d', { willReadFrequently: true });
    c2d.putImageData(prev, 0, 0);
    if (undoStack.length <= 1) hasStroke = false;
    updateActionButtons();
  };

  const handleClear = () => {
    if (!canvasEl) return;
    resetCanvasBitmap(canvasEl);
    undoStack = [];
    hasStroke = false;
    createdChar = null;
    errMsg = '';
    updateActionButtons();
  };

  const handlePhotoFile = (file) => {
    if (!file) return;
    const allowed = ['image/jpeg', 'image/png', 'image/webp'];
    if (!allowed.includes(file.type)) {
      errMsg = 'Please choose a JPEG, PNG, or WebP photo of your drawing.';
      render();
      return;
    }
    cleanupPreview();
    photoFile = file;
    photoPreviewUrl = URL.createObjectURL(file);
    createdChar = null;
    errMsg = '';
    render();
  };

  const exportCanvasBlob = () =>
    new Promise((resolve) => {
      if (!canvasEl) return resolve(null);
      canvasEl.toBlob((blob) => resolve(blob), 'image/png');
    });

  const submitCharacter = async () => {
    if (busy) return;
    errMsg = '';

    if (sourceMode === 'draw' && !hasStroke) {
      errMsg = 'Please draw something on the canvas first, or pick a saved guide.';
      render();
      return;
    }
    if (sourceMode === 'photo' && !photoFile) {
      errMsg = 'Please choose or take a photo of your drawing first.';
      render();
      return;
    }

    busy = true;
    createdChar = null;
    render();

    try {
      const fd = new FormData();
      if (sourceMode === 'photo') {
        fd.append('doodle', photoFile, photoFile.name || 'doodle.jpg');
      } else {
        const blob = await exportCanvasBlob();
        if (!blob) throw new Error('Could not read drawing from canvas.');
        fd.append('doodle', blob, 'drawing.png');
      }
      if (guideName.trim()) {
        fd.append('name', guideName.trim());
      }
      const character = await ctx.api('/api/characters', { method: 'POST', body: fd });
      if (disposed) return;
      createdChar = character;
      ctx.state.lastCharacterId = character.id;
      ctx.showToast(isReady(character) ? `${character.name} is ready!` : `${character.name} is saved. A grown-up will have a look.`);
    } catch (err) {
      if (disposed) return;
      errMsg = err.detail || err.message || 'Could not create guide right now. Please try again.';
    } finally {
      busy = false;
      if (!disposed) render();
    }
  };

  const render = () => {
    clear(root);

    const header = el('div', { className: 'hs-page-head' },
      el('div', { className: 'hs-page-head-copy' },
        el('h1', { style: { fontSize: 'clamp(34px, 4.5vw, 48px)', margin: 0 } }, 'Make your guide'),
        el('p', { style: { fontSize: '19px', margin: '8px 0 0' } }, 'Draw it here, or upload a photo of a drawing on paper.'),
      ),
      el('div', { className: 'seg', role: 'radiogroup', 'aria-label': 'How to make your guide' },
        el('label', { className: 'seg-opt', style: { padding: '12px 20px', fontSize: '16px' } },
          el('input', {
            type: 'radio',
            name: 'hs-guide-src',
            checked: sourceMode === 'draw',
            disabled: busy,
            onChange: () => { sourceMode = 'draw'; errMsg = ''; render(); },
          }),
          icon('pencil', 18),
          'Draw here',
        ),
        el('label', { className: 'seg-opt', style: { padding: '12px 20px', fontSize: '16px' } },
          el('input', {
            type: 'radio',
            name: 'hs-guide-src',
            checked: sourceMode === 'photo',
            disabled: busy,
            onChange: () => { sourceMode = 'photo'; errMsg = ''; render(); },
          }),
          icon('camera', 18),
          'Photo of my drawing',
        ),
      ),
    );

    let leftCol;
    if (sourceMode === 'photo') {
      const fileInput = el('input', {
        type: 'file',
        accept: 'image/jpeg,image/png,image/webp',
        capture: 'environment',
        className: 'sr-only',
        onChange: (e) => { handlePhotoFile(e.target.files?.[0]); e.target.value = ''; },
      });

      leftCol = el('div', { className: 'hs-split-main' },
        photoPreviewUrl
          ? el('div', { className: 'hs-photo-stage' },
              el('img', { className: 'hs-photo-img', src: photoPreviewUrl, alt: 'Photo of my drawing' }),
            )
          : el('label', { className: 'hs-dropzone' },
              el('input', {
                type: 'file',
                accept: 'image/jpeg,image/png,image/webp',
                capture: 'environment',
                onChange: (e) => { handlePhotoFile(e.target.files?.[0]); e.target.value = ''; },
              }),
              el('span', { className: 'hs-drop-circle' }, icon('camera', 34)),
              el('span', { style: { fontFamily: 'var(--font-heading)', fontSize: '26px' } }, 'Take or choose a photo'),
              el('span', { className: 'text-muted', style: { fontSize: '16px', maxWidth: '360px' } },
                'Put your drawing flat on a table in good light. Only the drawing — no faces.',
              ),
            ),
        photoPreviewUrl
          ? el('div', { style: { display: 'flex', gap: 'var(--space-2)' } },
              el('label', { className: 'btn btn-secondary btn-child btn-body', style: { position: 'relative', fontSize: '16px', minHeight: '52px' } },
                icon('camera', 18),
                'Choose another',
                fileInput,
              ),
            )
          : null,
      );
    } else {
      const canvas = el('canvas', {
        className: 'hs-canvas',
        width: '640',
        height: '480',
        'aria-label': 'Character drawing canvas',
      });
      initCanvas(canvas);

      undoBtnRef = el('button', {
        className: 'btn btn-secondary btn-body',
        type: 'button',
        style: { minHeight: '48px', paddingInline: '16px' },
        disabled: busy || undoStack.length <= 1,
        onClick: handleUndo,
      }, icon('undo', 18), 'Undo');

      leftCol = el('div', { className: 'hs-split-main' },
        el('div', { className: 'hs-canvas-wrap' }, canvas),
        el('div', { className: 'hs-pen-bar' },
          PENS.map((p) =>
            el('button', {
              type: 'button',
              className: `hs-pen-swatch${!eraserOn && penColor === p.color ? ' is-selected' : ''}`,
              style: { background: p.color },
              'aria-label': `${p.label} pen`,
              'aria-pressed': String(!eraserOn && penColor === p.color),
              disabled: busy,
              onClick: () => { penColor = p.color; eraserOn = false; render(); },
            }),
          ),
          el('button', {
            className: `btn ${eraserOn ? 'btn-primary' : 'btn-secondary'} btn-body`,
            type: 'button',
            style: { minHeight: '48px', paddingInline: '16px' },
            'aria-pressed': String(eraserOn),
            disabled: busy,
            onClick: () => { eraserOn = !eraserOn; render(); },
          }, icon('eraser', 18), 'Eraser'),
          undoBtnRef,
          el('button', {
            className: 'btn btn-secondary btn-body',
            type: 'button',
            style: { minHeight: '48px', paddingInline: '16px', marginLeft: 'auto' },
            disabled: busy,
            onClick: handleClear,
          }, icon('rotateCcw', 18), 'Clear'),
        ),
      );
    }

    makeBtnRef = el('button', {
      className: 'btn btn-primary btn-child',
      type: 'button',
      disabled: busy || (sourceMode === 'photo' ? !photoFile : !hasStroke),
      onClick: submitCharacter,
    }, icon('sparkles', 22), busy ? `Making ${guideName.trim() || 'your guide'}…` : 'Make my guide');

    const badge = createdChar ? assetStatusLabel(createdChar.asset_status) : null;

    const rightCol = el('aside', { className: 'hs-split-side card', style: { padding: 'var(--space-6)' } },
      el('div', { className: 'field' },
        el('label', { for: 'hs-guide-name', style: { fontSize: '15px' } }, "My guide's name (optional)"),
        el('input', {
          id: 'hs-guide-name',
          className: 'input input-light',
          type: 'text',
          placeholder: 'e.g. Pip, Sunny, Dino',
          value: guideName,
          disabled: busy,
          style: { fontFamily: 'var(--font-heading)', fontSize: '22px', minHeight: '54px' },
          onInput: (e) => { guideName = e.target.value; },
        }),
      ),

      errMsg ? errorState(errMsg) : null,

      busy
        ? el('div', { style: { padding: 'var(--space-6) 0', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 'var(--space-3)', textAlign: 'center' } },
            el('span', { className: 'hs-spinner', style: { width: '36px', height: '36px', borderWidth: '4px' } }),
            el('div', { style: { fontFamily: 'var(--font-heading)', fontSize: '22px' } }, `Making ${guideName.trim() || 'your guide'}…`),
          )
        : null,

      createdChar && !isReady(createdChar)
        ? waitingGuidePanel(createdChar, ctx, lessonId)
        : createdChar
        ? el('div', { style: { display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' } },
            el('div', { style: { display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' } },
              el('span', { style: { fontFamily: 'var(--font-heading)', fontSize: '22px' } }, createdChar.name),
              el('span', { className: badge.cls }, badge.text),
            ),
            el('div', { className: 'hs-compare-grid' },
              el('div', { className: 'hs-compare-box' },
                el('img', { src: createdChar.doodle_url, alt: 'Original drawing' }),
                el('span', { style: { fontWeight: '700', fontSize: '14px' } }, 'Original drawing'),
              ),
              el('div', { className: 'hs-compare-box' },
                el('img', { src: createdChar.avatar_url, alt: createdChar.name }),
                el('span', { style: { fontWeight: '700', fontSize: '14px' } }, createdChar.asset_status === 'generated' ? `Generated ${createdChar.name}` : 'Guide ready'),
              ),
            ),
            createdChar.asset_status === 'original_doodle'
              ? el('div', { className: 'hs-callout hs-callout-warm', style: { fontSize: '13px' } },
                  'Using your original drawing directly as your guide (no image generation was applied).',
                )
              : null,
            el('button', {
              className: 'btn btn-primary btn-child',
              type: 'button',
              onClick: () => {
                if (lessonId) {
                  ctx.go(`/train?lesson_id=${encodeURIComponent(lessonId)}&character_id=${encodeURIComponent(createdChar.id)}`);
                } else {
                  ctx.go(`/child?character_id=${encodeURIComponent(createdChar.id)}`);
                }
              },
            }, lessonId ? 'Start practising with this guide' : 'Use this guide', icon('arrowRight', 20)),
            el('button', {
              className: 'btn btn-secondary btn-body',
              type: 'button',
              onClick: () => {
                const q = new URLSearchParams({ character_id: createdChar.id });
                if (lessonId) q.set('lesson_id', lessonId);
                ctx.go(`/child?${q.toString()}`);
              },
            }, 'Back to lesson list'),
          )
        : !busy
          ? el('div', { style: { marginTop: 'auto', display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' } },
              makeBtnRef,
              el('button', {
                className: 'btn btn-ghost btn-body',
                type: 'button',
                onClick: () => ctx.go(lessonId ? `/child?lesson_id=${encodeURIComponent(lessonId)}` : '/child'),
              }, 'Pick a saved guide instead'),
            )
          : null,
    );

    root.appendChild(
      el('section', { className: 'hs-section' },
        header,
        el('div', { className: 'hs-split', style: { alignItems: 'stretch' } }, leftCol, rightCol),
      ),
    );
  };

  render();
  return () => {
    disposed = true;
    cleanupPreview();
  };
}
