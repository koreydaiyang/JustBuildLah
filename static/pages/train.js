/* Unified Training Player (#/train?lesson_id=...&character_id=...&session_id=...)
   Combines real home photos, accurate normalized bbox highlights, reusable child guide,
   explicit on-demand narration (cached, never autoplay), support-level controls,
   adult-required confirmation, pause/resume, and server-authoritative session state. */

import {
  assetStatusLabel,
  clear,
  el,
  emptyState,
  errorState,
  icon,
  loadingState,
  photoWithBoxes,
} from '../components.js';
import { openFilm } from '../film.js';
import { motionFor, sceneTargets, syncGuide } from '../guide.js';
import { talkPanel } from '../talk.js';

const LAST_SESSION_KEY = 'homesteps-last-session-v2';

function saveLastSessionRef(session) {
  try {
    sessionStorage.setItem(LAST_SESSION_KEY, JSON.stringify({
      session_id: session.id,
      lesson_id: session.lesson_id,
      character_id: session.character_id,
    }));
  } catch {}
}

function readLastSessionRef(lessonId, characterId) {
  try {
    const raw = sessionStorage.getItem(LAST_SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (parsed && parsed.lesson_id === lessonId && parsed.character_id === characterId && parsed.session_id) {
      return parsed.session_id;
    }
  } catch {}
  return null;
}

function clearLastSessionRef() {
  try { sessionStorage.removeItem(LAST_SESSION_KEY); } catch {}
}

export function mountTrain(root, ctx) {
  let disposed = false;
  const lessonId = ctx.params.get('lesson_id');
  const characterId = ctx.params.get('character_id');
  let sessionId = ctx.params.get('session_id') || '';

  let lesson = null;
  let character = null;
  let scan = null;
  let session = null;

  let busy = false;
  let audioBusy = false;
  let isSpeaking = false;
  let showHint = false;
  let showCriteria = false;
  let minimalRevealed = false;
  let adultChecked = false;
  let warnMsg = '';
  let voiceNote = '';

  let activeAudioEl = null;
  const narrationCache = new Map(); // key -> { audio_url, text, source }
  let cleanups = [];
  const guideMemory = {}; // scene guide (static/guide.js): kept across re-renders
  const talkMemory = {}; // talk panel (static/talk.js): kept across re-renders

  const runCleanups = () => {
    cleanups.forEach((fn) => { try { fn(); } catch {} });
    cleanups = [];
  };

  const stopAudio = () => {
    if (activeAudioEl) {
      try {
        activeAudioEl.pause();
        activeAudioEl.currentTime = 0;
      } catch {}
      activeAudioEl = null;
    }
    try {
      if (window.speechSynthesis) window.speechSynthesis.cancel();
    } catch {}
    if (talkMemory.hush) talkMemory.hush();
    if (isSpeaking) {
      isSpeaking = false;
      const av = root.querySelector('.hs-avatar-circle');
      if (av) av.classList.remove('is-speaking');
      if (guideMemory.puppet) guideMemory.puppet.setTalking(false);
    }
  };

  const setSpeakingUI = (speaking) => {
    isSpeaking = speaking;
    const allowMotion = lesson?.settings?.sensory_mode === 'standard';
    const av = root.querySelector('.hs-avatar-circle');
    if (av) av.classList.toggle('is-speaking', speaking && allowMotion);
    if (guideMemory.puppet) guideMemory.puppet.setTalking(speaking && allowMotion);
  };

  const speakBrowser = (text) => {
    if (!window.speechSynthesis || !text) {
      voiceNote = 'Text only (browser speech is not available on this device)';
      render();
      return;
    }
    try {
      window.speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text);
      u.lang = lesson?.settings?.language === 'zh' ? 'zh-CN' : 'en-US';
      u.rate = 0.85;
      u.onstart = () => setSpeakingUI(true);
      u.onend = () => setSpeakingUI(false);
      u.onerror = () => setSpeakingUI(false);
      window.speechSynthesis.speak(u);
      voiceNote = 'Voice: browser speech (fallback)';
      render();
    } catch {
      voiceNote = 'Text only (browser speech unavailable)';
      render();
    }
  };

  const playNarration = async (stepId, kind = 'instruction') => {
    if (!lesson?.settings?.audio_enabled || audioBusy) return;
    stopAudio();
    warnMsg = '';

    // Ready phase has no step narration endpoint; use browser speech on explicit tap if supported.
    if (!stepId) {
      speakBrowser(readyLine());
      return;
    }

    const cacheKey = `${lesson.id}:${stepId}:${character.id}:${kind}`;
    audioBusy = true;
    render();
    try {
      let result = narrationCache.get(cacheKey);
      if (!result) {
        result = await ctx.api('/api/narration', {
          method: 'POST',
          body: {
            lesson_id: lesson.id,
            step_id: stepId,
            character_id: character.id,
            kind,
          },
        });
        narrationCache.set(cacheKey, result);
      }
      if (disposed) return;

      if (result.audio_url && result.source === 'gemini_tts') {
        const audio = new Audio(result.audio_url);
        activeAudioEl = audio;
        voiceNote = 'Voice: Gemini guide voice';
        audio.addEventListener('play', () => setSpeakingUI(true));
        audio.addEventListener('ended', () => setSpeakingUI(false));
        audio.addEventListener('pause', () => setSpeakingUI(false));
        audio.addEventListener('error', () => {
          setSpeakingUI(false);
          speakBrowser(result.text);
        });
        try {
          await audio.play();
        } catch {
          warnMsg = 'Tap Play again to start audio on this device.';
        }
      } else {
        speakBrowser(result.text);
      }
    } catch (err) {
      if (disposed) return;
      warnMsg = err.detail || 'Could not play voice right now — you can still read the step.';
    } finally {
      audioBusy = false;
      if (!disposed) render();
    }
  };

  const readyLine = () => {
    const title = lesson?.title || 'this skill';
    const short = title.replace(/^pack my/i, 'pack your');
    return `Let's ${short.charAt(0).toLowerCase()}${short.slice(1)}.`;
  };

  const syncHashSession = (sid) => {
    const q = new URLSearchParams({ lesson_id: lessonId, character_id: characterId });
    if (sid) q.set('session_id', sid);
    const nextHash = `#/train?${q.toString()}`;
    if (window.location.hash !== nextHash) {
      window.history.replaceState(null, '', `${window.location.pathname}${window.location.search}${nextHash}`);
    }
  };

  const load = async () => {
    if (!lessonId || !characterId) {
      clear(root);
      root.appendChild(emptyState({
        title: 'Choose a lesson and a guide first',
        body: 'Pick a published lesson and your favourite guide in Child Space before starting practice.',
        actionLabel: 'Go to Child Space',
        onAction: () => ctx.go('/child'),
      }));
      return;
    }

    clear(root);
    root.appendChild(loadingState('Setting up your practice space…'));

    try {
      const [les, ch] = await Promise.all([
        ctx.api(`/api/lessons/${encodeURIComponent(lessonId)}`),
        ctx.api(`/api/characters/${encodeURIComponent(characterId)}`),
      ]);
      if (disposed) return;
      if (les.status !== 'published') {
        clear(root);
        root.appendChild(emptyState({
          title: 'This lesson is still a draft',
          body: 'A grown-up needs to review and publish this lesson before practice can begin.',
          actionLabel: 'Back to Child Space',
          onAction: () => ctx.go('/child'),
        }));
        return;
      }

      lesson = les;
      character = ch;
      ctx.state.lastLessonId = lesson.id;
      ctx.state.lastCharacterId = character.id;

      try {
        scan = await ctx.api(`/api/home/scans/${encodeURIComponent(lesson.scan_id)}`);
      } catch {
        scan = null;
      }

      const candidateSessionId = sessionId || readLastSessionRef(lesson.id, character.id);
      if (candidateSessionId) {
        try {
          const existing = await ctx.api(`/api/sessions/${encodeURIComponent(candidateSessionId)}`);
          if (existing && existing.lesson_id === lesson.id && existing.character_id === character.id) {
            if (existing.status !== 'finished' || sessionId) {
              session = existing;
              sessionId = existing.id;
              syncHashSession(existing.id);
              saveLastSessionRef(existing);
            }
          }
        } catch {
          clearLastSessionRef();
        }
      }

      if (!disposed) render();
    } catch (err) {
      if (disposed) return;
      clear(root);
      root.appendChild(errorState(err.detail || 'Could not load training session.', () => ctx.go('/child'), 'Back to Child Space'));
    }
  };

  const startSession = async () => {
    if (busy) return;
    stopAudio();
    busy = true;
    warnMsg = '';
    render();
    try {
      const created = await ctx.api('/api/sessions', {
        method: 'POST',
        body: { lesson_id: lesson.id, character_id: character.id },
      });
      if (disposed) return;
      session = created;
      sessionId = created.id;
      showHint = false;
      showCriteria = false;
      minimalRevealed = false;
      adultChecked = false;
      syncHashSession(created.id);
      saveLastSessionRef(created);
    } catch (err) {
      if (disposed) return;
      warnMsg = err.detail || 'Could not start practice session.';
    } finally {
      busy = false;
      if (!disposed) render();
    }
  };

  const refreshSession = async () => {
    if (!session) return;
    try {
      const latest = await ctx.api(`/api/sessions/${encodeURIComponent(session.id)}`);
      if (!disposed) {
        session = latest;
        showHint = false;
        adultChecked = false;
        minimalRevealed = false;
      }
    } catch {}
  };

  const sendAction = async (action, opts = {}) => {
    if (busy || !session) return;
    const step = lesson.steps[session.current_step_index] || null;

    if (action === 'complete' && step?.adult_required && !adultChecked) {
      warnMsg = 'Please ask a grown-up to tick "Grown-up checked this step" first.';
      render();
      return;
    }

    stopAudio();
    busy = true;
    warnMsg = '';
    render();

    const payload = {
      step_id: (action === 'pause' || action === 'resume') ? null : (step ? step.id : null),
      action,
    };
    if (action === 'complete') {
      payload.adult_confirmed = Boolean(adultChecked);
    }

    try {
      const updated = await ctx.api(`/api/sessions/${encodeURIComponent(session.id)}/action`, {
        method: 'POST',
        body: payload,
      });
      if (disposed) return;
      const movedStep = updated.current_step_index !== session.current_step_index;
      session = updated;
      saveLastSessionRef(updated);

      if (action === 'hint') {
        showHint = true;
      } else if (movedStep || updated.status === 'finished') {
        showHint = false;
        showCriteria = false;
        minimalRevealed = false;
        adultChecked = false;
        if (updated.status === 'finished') clearLastSessionRef();
      }
      if (opts.afterSuccess) opts.afterSuccess();
    } catch (err) {
      if (disposed) return;
      if (err.isConflict) {
        await refreshSession();
        warnMsg = 'Updated to the latest step from the server.';
      } else {
        warnMsg = err.detail || 'Action could not be completed. Please try again.';
      }
    } finally {
      busy = false;
      if (!disposed) render();
    }
  };

  const handleStopToChild = async () => {
    stopAudio();
    const dest = `/child?lesson_id=${encodeURIComponent(lesson.id)}&character_id=${encodeURIComponent(character.id)}`;
    if (session && session.status === 'active') {
      await sendAction('pause', { afterSuccess: () => ctx.go(dest) });
      return;
    }
    ctx.go(dest);
  };

  const render = () => {
    runCleanups();
    clear(root);
    if (!lesson || !character) return;

    const steps = lesson.steps || [];
    const total = steps.length;
    const phase = !session ? 'ready' : (session.status === 'finished' ? 'finished' : 'step');
    const currentIdx = session ? session.current_step_index : -1;
    const step = phase === 'step' ? steps[currentIdx] : null;
    const displayStep = step || steps[0];

    const supportLevel = lesson.settings?.support_level || 'full';
    const audioEnabled = Boolean(lesson.settings?.audio_enabled);
    const hidePhotoMinimal = phase === 'step' && supportLevel === 'minimal' && !minimalRevealed;

    const objMap = new Map((scan?.objects || []).map((o) => [o.id, o]));
    const photoMap = new Map((scan?.photos || []).map((p) => [p.id, p]));
    const activePhotoMeta = displayStep ? photoMap.get(displayStep.photo_id) : null;
    const photoBadge = activePhotoMeta?.label || scan?.zone || lesson.title;

    const highlightBoxes = (phase === 'step' && step)
      ? (step.object_ids || [])
          .map((oid) => objMap.get(oid))
          .filter((o) => o && o.photo_id === step.photo_id && Array.isArray(o.bbox))
          .map((o, idx) => ({
            bbox: o.bbox,
            variant: idx === 0 ? 'practice' : 'secondary',
          }))
      : [];

    const bubbleText = phase === 'ready'
      ? readyLine()
      : phase === 'finished'
        ? 'We practised together. Take a break whenever you like.'
        : (showHint ? step.hint : step.narration);

    const charBadge = assetStatusLabel(character.asset_status);

    const scheduleBar = el('div', { className: 'hs-schedule-bar', 'aria-label': 'Practice schedule' },
      el('button', {
        className: 'btn btn-secondary btn-body',
        type: 'button',
        disabled: busy,
        onClick: handleStopToChild,
      }, icon('arrowLeft', 18), 'Back'),
      el('span', { className: `hs-phase-chip${phase === 'ready' ? ' is-active' : ''}` }, 'Start'),
      el('span', { className: `hs-phase-chip${phase === 'step' ? ' is-active' : ''}` },
        phase === 'step' ? `Practise ${currentIdx + 1} / ${total}` : 'Practise',
      ),
      el('span', { className: `hs-phase-chip${phase === 'finished' ? ' is-active' : ''}` }, 'Finish'),
      el('div', { className: 'hs-progress-dots', 'aria-label': 'Step progress' },
        steps.map((st, idx) => {
          const res = session?.results?.find((r) => r.step_id === st.id);
          const isCur = phase === 'step' && idx === currentIdx;
          const cls = [
            'hs-progress-dot',
            res ? (res.status === 'completed' ? 'is-done' : 'is-skipped') : '',
            isCur ? 'is-current' : '',
          ].filter(Boolean).join(' ');
          const glyph = res ? (res.status === 'completed' ? '✓' : '–') : String(idx + 1);
          return el('span', {
            className: cls,
            title: `Step ${idx + 1}: ${st.title}${res ? ` (${res.status})` : ''}`,
          }, glyph);
        }),
      ),
    );

    const photoColumn = el('div', { className: 'hs-player-photo-col' },
      hidePhotoMinimal
        ? el('div', { className: 'card', style: { flex: '1', justifyContent: 'center', alignItems: 'center', textAlign: 'center', padding: 'var(--space-8)', minHeight: '320px' } },
            el('span', { className: 'tag tag-accent-2' }, 'Minimal support mode'),
            el('h3', { style: { marginTop: '8px' } }, step.title),
            el('p', { style: { fontSize: '18px', maxWidth: '400px' } }, 'Try this step using your room. Tap below anytime if you want to see the photo and full instruction.'),
            el('button', {
              className: 'btn btn-secondary btn-child btn-body',
              type: 'button',
              onClick: () => { minimalRevealed = true; render(); },
            }, icon('eye', 20), 'Show photo & instruction'),
          )
        : displayStep
          ? photoWithBoxes({
              src: displayStep.photo_url,
              alt: photoBadge,
              boxes: highlightBoxes,
              badgeText: photoBadge,
              onCleanup: (fn) => cleanups.push(fn),
            })
          : null,
      phase === 'step' && supportLevel === 'minimal' && minimalRevealed
        ? el('button', {
            className: 'btn btn-ghost btn-body',
            type: 'button',
            style: { alignSelf: 'flex-start' },
            onClick: () => { minimalRevealed = false; render(); },
          }, 'Hide photo again')
        : null,
    );

    // Scene guide: the child's guide stands inside the photo, names the lesson's objects
    // before practice starts, then points at each step's object.
    syncGuide(guideMemory, photoColumn.querySelector('.hs-photo-stage'), {
      character,
      key: `${phase}:${step ? step.id : ''}:${displayStep ? displayStep.photo_id : ''}`,
      mode: phase === 'ready' ? 'tour' : (phase === 'finished' ? 'cheer' : 'point'),
      targets: sceneTargets(phase === 'ready' ? steps : [step], scan, displayStep ? displayStep.photo_id : ''),
      motion: motionFor(lesson.settings?.sensory_mode),
    });

    const guideColumn = el('div', { className: 'hs-player-guide-col' },
      el('div', { style: { display: 'flex', alignItems: 'center', gap: 'var(--space-3)' } },
        el('div', { className: `hs-avatar-circle hs-avatar-circle--lg${isSpeaking && lesson.settings?.sensory_mode === 'standard' ? ' is-speaking' : ''}` },
          el('img', { src: character.avatar_url, alt: character.name }),
        ),
        el('div', null,
          el('div', { style: { fontFamily: 'var(--font-heading)', fontSize: '26px', color: 'var(--color-accent-2-900)' } }, character.name),
          el('div', { style: { fontSize: '14px', color: 'var(--color-accent-2-800)', marginBottom: '6px' } }, 'Your guide'),
          el('span', { className: charBadge.cls, style: { fontSize: '11px' } }, charBadge.text),
        ),
      ),
      el('div', { className: 'hs-speech-bubble', 'aria-live': 'polite' },
        showHint && phase === 'step'
          ? el('div', { style: { fontSize: '12px', textTransform: 'uppercase', letterSpacing: '0.08em', color: 'var(--color-accent-700)', marginBottom: '4px' } }, 'Hint')
          : null,
        el('div', null, bubbleText),
      ),
      phase === 'step' && step
        ? el('div', { style: { display: 'flex', flexDirection: 'column', gap: '6px' } },
            el('button', {
              className: 'btn btn-ghost btn-body',
              type: 'button',
              style: { alignSelf: 'flex-start', paddingLeft: 0, fontSize: '14px' },
              onClick: () => { showCriteria = !showCriteria; render(); },
            }, showCriteria ? 'Hide "done when"' : 'What does done look like?'),
            showCriteria
              ? el('div', { style: { fontSize: '14px', padding: '10px 14px', borderRadius: 'var(--radius-md)', background: 'var(--color-neutral-100)' } },
                  el('strong', null, 'Done when: '),
                  step.completion_criteria,
                )
              : null,
          )
        : null,
      phase !== 'finished'
        ? talkPanel(talkMemory, ctx, {
            character, lesson, step: phase === 'step' ? step : null, photoId: displayStep ? displayStep.photo_id : '',
            guide: guideMemory, motion: motionFor(lesson.settings?.sensory_mode), hushPage: stopAudio,
          })
        : null,
      voiceNote
        ? el('span', { style: { fontSize: '12px', color: 'var(--color-accent-2-800)', marginTop: 'auto' } }, voiceNote)
        : null,
    );

    let footerArea = null;

    if (phase === 'ready') {
      footerArea = el('div', { style: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 'var(--space-4)' } },
        el('h2', { style: { fontSize: 'clamp(28px, 4vw, 42px)', margin: 0, marginRight: 'auto' } }, readyLine()),
        audioEnabled
          ? el('button', {
              className: 'btn btn-secondary btn-child btn-body',
              type: 'button',
              disabled: busy || audioBusy,
              onClick: () => playNarration(null, 'instruction'),
            }, icon('volume', 22), 'Listen')
          : null,
        el('button', {
          className: 'btn btn-secondary btn-child btn-body',
          type: 'button',
          disabled: busy,
          onClick: () => {
            stopAudio();
            openFilm(ctx, { lessonId: lesson.id, character, sensoryMode: lesson.settings?.sensory_mode, onPractise: startSession });
          },
        }, icon('play', 22), 'Watch the film'),
        el('button', {
          className: 'btn btn-primary btn-child-xl',
          type: 'button',
          disabled: busy,
          onClick: startSession,
        }, busy ? 'Starting…' : "I'm ready"),
      );
    } else if (phase === 'step' && step) {
      footerArea = el('div', { style: { display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' } },
        el('div', { style: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 'var(--space-3)' } },
          el('h2', { style: { fontSize: 'clamp(28px, 4vw, 42px)', margin: 0 } },
            hidePhotoMinimal ? `Step ${currentIdx + 1}: ${step.title}` : step.instruction,
          ),
          step.adult_required
            ? el('span', { className: 'tag tag-accent', style: { fontSize: '15px', padding: '6px 14px' } }, 'A grown-up helps with this one')
            : null,
        ),
        el('div', { className: 'hs-player-controls' },
          audioEnabled
            ? el('button', {
                className: 'btn btn-secondary btn-child btn-body',
                type: 'button',
                disabled: busy || audioBusy,
                onClick: () => playNarration(step.id, showHint ? 'hint' : 'instruction'),
              }, icon('volumeHigh', 22), audioBusy ? 'Loading voice…' : (showHint ? 'Play hint' : 'Play / Repeat'))
            : null,
          el('button', {
            className: 'btn btn-secondary btn-child btn-body',
            type: 'button',
            disabled: busy,
            onClick: () => sendAction('hint'),
          }, icon('lightbulb', 22), 'Help'),
          el('button', {
            className: 'btn btn-secondary btn-child btn-body',
            type: 'button',
            disabled: busy,
            onClick: () => sendAction('pause'),
          }, icon('pause', 22), 'Pause'),
          !step.adult_required
            ? el('button', {
                className: 'btn btn-ghost btn-child btn-body',
                type: 'button',
                disabled: busy,
                onClick: () => sendAction('skip'),
              }, 'Skip')
            : null,
          el('button', {
            className: 'btn btn-primary btn-child-xl',
            type: 'button',
            style: { marginLeft: 'auto' },
            disabled: busy,
            onClick: () => sendAction('complete'),
          }, icon('check', 26), busy ? 'Saving…' : 'I did it'),
        ),
        el('div', { className: 'hs-adult-bar' },
          el('label', { style: { display: 'flex', alignItems: 'center', gap: '10px', fontSize: '16px', fontWeight: '600', cursor: 'pointer' } },
            el('input', {
              type: 'checkbox',
              checked: adultChecked,
              disabled: busy,
              style: { width: '24px', height: '24px' },
              onChange: (e) => { adultChecked = e.target.checked; warnMsg = ''; render(); },
            }),
            icon('user', 18),
            step.adult_required ? 'Grown-up checked this step (required)' : 'Grown-up checked this step (optional)',
          ),
          warnMsg
            ? el('span', { role: 'alert', style: { fontSize: '15px', fontWeight: '700', color: 'var(--color-accent-800)' } }, warnMsg)
            : null,
        ),
      );
    } else if (phase === 'finished') {
      footerArea = el('div', { style: { display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' } },
        el('div', { style: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 'var(--space-4)' } },
          el('h2', { style: { fontSize: 'clamp(28px, 4vw, 42px)', margin: 0, marginRight: 'auto' } }, 'We practised together.'),
          el('button', {
            className: 'btn btn-secondary btn-child btn-body',
            type: 'button',
            onClick: () => {
              session = null;
              sessionId = '';
              clearLastSessionRef();
              syncHashSession('');
              render();
            },
          }, 'Practise again'),
          el('button', {
            className: 'btn btn-secondary btn-child btn-body',
            type: 'button',
            onClick: () => ctx.go(`/child?lesson_id=${encodeURIComponent(lesson.id)}&character_id=${encodeURIComponent(character.id)}`),
          }, 'Back to Child Space'),
          el('button', {
            className: 'btn btn-primary btn-child',
            type: 'button',
            onClick: () => ctx.go(`/parent/history?lesson_id=${encodeURIComponent(lesson.id)}`),
          }, 'View in Parent History'),
        ),
        el('div', { className: 'card' },
          el('div', { className: 'card-title' }, 'Session summary (self-report / grown-up check)'),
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
                steps.map((st) => {
                  const r = (session.results || []).find((x) => x.step_id === st.id);
                  const outcome = !r ? 'Not reached' : (r.status === 'completed' ? 'Done' : 'Skipped');
                  const source = !r ? '—' : ({
                    self_report: 'Child self-report',
                    adult_confirmed: 'Grown-up confirmed',
                    skipped: 'Skipped',
                  })[r.completion_source] || r.completion_source;
                  return el('tr', null,
                    el('td', { style: { fontWeight: '600' } }, st.title),
                    el('td', null, el('span', { className: r?.status === 'completed' ? 'tag tag-accent-2' : 'tag tag-neutral' }, outcome)),
                    el('td', null, source),
                    el('td', null, r ? String(r.hints_used) : '—'),
                  );
                }),
              ),
            ),
          ),
        ),
      );
    }

    const pauseOverlay = session?.status === 'paused'
      ? el('div', { className: 'hs-pause-overlay', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Practice paused' },
          el('div', { className: 'hs-pause-box' },
            el('h2', { style: { fontSize: 'clamp(36px, 5vw, 48px)', margin: 0 } }, 'Paused.'),
            el('p', { style: { fontSize: '21px', margin: 0 } }, 'Take your time. Your progress is saved.'),
            el('div', { style: { display: 'flex', flexWrap: 'wrap', justifyContent: 'center', gap: 'var(--space-3)' } },
              el('button', {
                className: 'btn btn-primary btn-child',
                type: 'button',
                disabled: busy,
                onClick: () => sendAction('resume'),
              }, icon('play', 22), 'Keep going'),
              el('button', {
                className: 'btn btn-secondary btn-child btn-body',
                type: 'button',
                disabled: busy,
                onClick: () => ctx.go(`/child?lesson_id=${encodeURIComponent(lesson.id)}&character_id=${encodeURIComponent(character.id)}`),
              }, 'Stop for now'),
            ),
          ),
        )
      : null;

    root.appendChild(
      el('section', { className: 'hs-train-wrap', 'aria-label': 'Training player' },
        scheduleBar,
        el('div', { className: 'hs-player-grid' }, photoColumn, guideColumn),
        footerArea,
        pauseOverlay,
      ),
    );
  };

  load();
  return () => {
    disposed = true;
    stopAudio();
    runCleanups();
    if (guideMemory.destroy) guideMemory.destroy();
    if (talkMemory.destroy) talkMemory.destroy();
  };
}
