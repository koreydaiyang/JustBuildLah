/* HomeSteps lesson film (Developer B, added with A's agreement; self-contained).

   Plays a whole lesson as one continuous, video-like walkthrough over the real photo:
   the camera glides to each object, the child's guide walks over and points at it, the
   words appear and the narration plays. The storyboard comes from
   POST /api/lessons/{id}/film; every line in it is text the parent already reviewed.

   It never starts by itself: it opens on a tap and waits on a Play button. It can be
   paused, replayed, jumped scene by scene and closed at any time (also with Esc). */

import { el, icon } from './components.js';
import { EASE, createClock, createPuppet, ensureStyles, motionFor } from './guide.js';

const CSS = `
dialog.hsf {
  border: 0; padding: 0; margin: 0; width: 100vw; height: 100vh; height: 100dvh;
  max-width: none; max-height: none; overscroll-behavior: contain;
  background: #1f1b17; color: #f9f4ed; font-family: var(--font-body, system-ui, sans-serif);
}
dialog.hsf[open] { display: flex; flex-direction: column; }
dialog.hsf::backdrop { background: #1f1b17; overflow: hidden; overscroll-behavior: contain; }
.hsf-view { flex: 1; min-height: 0; display: grid; place-items: center; padding: 12px 12px 0; }
.hsf-screen { position: relative; overflow: hidden; border-radius: 22px; background: #000; }
.hsf-camera { position: absolute; inset: 0; transform-origin: 0 0; will-change: transform; }
.hsf-photo { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; display: block; }
.hsf-stage { position: absolute; }
.hsf-dim {
  position: absolute; border-radius: calc(18px / var(--cam, 1)); opacity: 0; transition: opacity 0.5s ease;
  box-shadow: 0 0 0 300vmax rgba(24, 18, 12, 0.42);
}
.hsf-dim.is-on { opacity: 1; }
.hsf-ring {
  position: absolute; box-sizing: border-box; opacity: 0; scale: 0.9;
  transition: opacity 0.4s ease, scale 0.4s ease;
  border: calc(5px / var(--cam, 1)) solid #f6a06b; border-radius: calc(16px / var(--cam, 1));
  box-shadow: 0 0 0 calc(3px / var(--cam, 1)) rgba(249, 244, 237, 0.9);
}
.hsf-ring.is-on { opacity: 1; scale: 1; }
.hsf-chip {
  position: absolute; left: 50%; bottom: calc(100% + 8px / var(--cam, 1)); translate: -50% 0;
  padding: calc(4px / var(--cam, 1)) calc(14px / var(--cam, 1)); border-radius: 999px; white-space: nowrap;
  font-weight: 800; font-size: calc(clamp(15px, 2.1vw, 24px) / var(--cam, 1)); line-height: 1.3;
  background: #c67139; color: #f9f4ed;
}
.hsf-badges { position: absolute; left: 16px; top: 16px; display: flex; flex-wrap: wrap; gap: 8px; pointer-events: none; }
.hsf-badge {
  padding: 6px 16px; border-radius: 999px; font-weight: 800; font-size: clamp(14px, 1.8vw, 20px);
  background: rgba(249, 244, 237, 0.95); color: #201e1d;
}
.hsf-badge--adult { background: #ffe1d0; color: #643312; }
.hsf-card {
  position: absolute; inset: 0; display: grid; place-items: center; padding: 6%;
  background: rgba(31, 27, 23, 0.5); opacity: 0; pointer-events: none; transition: opacity 0.5s ease;
}
.hsf-card.is-on { opacity: 1; pointer-events: auto; }
.hsf-card-box {
  display: flex; flex-direction: column; align-items: center; gap: 14px; text-align: center;
  max-width: 760px; padding: clamp(18px, 4vw, 36px); border-radius: 28px;
  background: rgba(249, 244, 237, 0.96); color: #201e1d; box-shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
}
.hsf-card-box h1 {
  margin: 0; font-family: var(--font-heading, system-ui, sans-serif); font-weight: 400;
  font-size: clamp(26px, 4.6vw, 52px); line-height: 1.12; color: #201e1d;
}
.hsf-card-box p { margin: 0; font-size: clamp(16px, 2vw, 22px); color: #474238; }
.hsf-card-actions { display: flex; flex-wrap: wrap; justify-content: center; gap: 12px; }
.hsf-caption {
  flex: none; display: grid; place-items: center; text-align: center;
  min-height: clamp(64px, 12vh, 112px); padding: 8px 20px;
  font-weight: 700; font-size: clamp(20px, 3vw, 34px); line-height: 1.22; color: #f9f4ed;
}
.hsf-caption span { transition: opacity 0.3s ease; }
.hsf-bar { flex: none; display: flex; align-items: center; gap: 12px; padding: 0 16px 14px; }
.hsf-btn {
  flex: none; display: inline-flex; align-items: center; justify-content: center; gap: 8px;
  min-width: 52px; min-height: 52px; padding: 0 16px; border: 0; border-radius: 999px; cursor: pointer;
  font: 700 17px/1 var(--font-body, system-ui, sans-serif); background: #3a332c; color: #f9f4ed;
}
.hsf-btn:hover:not(:disabled) { background: #4a4138; }
.hsf-btn:disabled { opacity: 0.45; cursor: default; }
.hsf-btn:focus-visible, .hsf-seg:focus-visible { outline: 3px solid #f6a06b; outline-offset: 2px; }
.hsf-btn--main { background: #c67139; min-width: 64px; }
.hsf-btn--main:hover:not(:disabled) { background: #b2622d; }
.hsf-btn--big { min-height: 72px; padding: 0 36px; font-size: 24px; background: #c67139; }
.hsf-btn--big:hover:not(:disabled) { background: #b2622d; }
.hsf-btn--plain { background: #eee7db; color: #201e1d; }
.hsf-btn--plain:hover:not(:disabled) { background: #dcd3c4; }
.hsf-track { flex: 1; min-width: 0; display: flex; gap: 4px; align-items: center; }
.hsf-seg {
  position: relative; height: 12px; min-width: 6px; padding: 0; border: 0; border-radius: 6px;
  overflow: hidden; cursor: pointer; background: #4a4138;
}
.hsf-seg::before { content: ""; position: absolute; inset: -12px 0; } /* taller touch target */
.hsf-seg i { position: absolute; inset: 0; background: #f6a06b; transform-origin: 0 50%; transform: scaleX(0); }
.hsf-time { flex: none; font-variant-numeric: tabular-nums; font-size: 15px; color: #dcd3c4; }
.hsf-note { flex: none; font-size: 13px; color: #c0b6a5; }
@media (max-width: 640px) {
  .hsf-time, .hsf-note, .hsf-btn .hsf-label { display: none; }
  .hsf-bar { gap: 8px; padding: 0 10px 10px; }
}
`;

const TEXT = {
  en: {
    loading: 'Getting the film ready…', play: 'Play', pause: 'Pause', again: 'Watch again', close: 'Close',
    practise: "I'm ready to practise", theEnd: 'The end', step: (n, total) => `Step ${n} of ${total}`,
    adult: 'A grown-up helps with this one', withGuide: (name) => `with ${name}`, film: 'Lesson film',
    voiceGemini: 'Voice: Gemini guide voice', voiceBrowser: 'Voice: this device', voiceOff: 'Sound is off for this lesson',
    failed: 'The film could not be made right now.', goto: (text) => `Go to: ${text}`,
  },
  zh: {
    loading: '正在准备影片…', play: '播放', pause: '暂停', again: '再看一次', close: '关闭',
    practise: '我准备好练习了', theEnd: '看完了', step: (n, total) => `第 ${n} 步，共 ${total} 步`,
    adult: '这一步请大人帮忙', withGuide: (name) => `和${name}一起`, film: '课程影片',
    voiceGemini: '声音：Gemini 向导', voiceBrowser: '声音：本设备', voiceOff: '这节课已关闭声音',
    failed: '现在无法生成影片。', goto: (text) => `跳到：${text}`,
  },
};

const LINES = {
  en: {
    intro: (name, title) => (name ? `Hi! I am ${name}. Let us look at: ${title}.` : `Let us look at: ${title}.`),
    object: (label) => `This is the ${label}.`,
    outro: (count) => `That is all ${count} steps. You can practise when you are ready.`,
  },
  zh: {
    intro: (name, title) => (name ? `你好！我是${name}。我们来看看：${title}。` : `我们来看看：${title}。`),
    object: (label) => `这是${label}。`,
    outro: (count) => `一共${count}步。准备好了就可以开始练习。`,
  },
};

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const stamp = (ms) => {
  const total = Math.max(0, Math.round(ms / 1000));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`;
};

/** The same storyboard the server writes, built here for local mock mode (no backend). */
function localFilm(lesson, scan, character) {
  const language = lesson.settings && lesson.settings.language === 'zh' ? 'zh' : 'en';
  const say = LINES[language];
  const objects = new Map(((scan && scan.objects) || []).map((o) => [o.id, o]));
  const photos = new Map(((scan && scan.photos) || []).map((p) => [p.id, p]));
  const hold = (text) => clamp((language === 'zh' ? text.length * 300 : text.split(/\s+/).length * 430) + 900, 4000, 20000);
  const focusOf = (targets) => {
    const boxes = targets.map((t) => t.bbox).filter(Boolean);
    if (!boxes.length) return null;
    const left = Math.min(...boxes.map((b) => b[0]));
    const top = Math.min(...boxes.map((b) => b[1]));
    const right = Math.max(...boxes.map((b) => b[0] + b[2]));
    const bottom = Math.max(...boxes.map((b) => b[1] + b[3]));
    return [left, top, right - left, bottom - top];
  };
  const scenes = [];
  const add = (scene) => scenes.push({
    targets: [], step_id: null, step_number: null, adult_required: false, audio_url: null,
    ...scene, focus: focusOf(scene.targets || []), duration_ms: hold(scene.narration),
  });
  const steps = lesson.steps || [];
  const first = steps[0];
  add({ id: 'intro', kind: 'intro', photo_id: first.photo_id, photo_url: first.photo_url, caption: lesson.title, narration: say.intro(character ? character.name : '', lesson.title) });
  const toured = new Set();
  for (const step of steps) {
    for (const id of step.object_ids || []) {
      const obj = objects.get(id);
      const photo = obj ? photos.get(obj.photo_id) : null;
      if (!obj || !photo || toured.has(id)) continue;
      toured.add(id);
      add({ id: `object-${id}`, kind: 'object', photo_id: photo.id, photo_url: photo.url, caption: obj.label, narration: say.object(obj.label), targets: [{ object_id: id, label: obj.label, bbox: obj.bbox || null }] });
    }
  }
  steps.forEach((step, i) => add({
    id: `step-${step.id}`, kind: 'step', photo_id: step.photo_id, photo_url: step.photo_url,
    caption: step.instruction, narration: step.narration, step_id: step.id, step_number: i + 1, adult_required: Boolean(step.adult_required),
    targets: (step.object_ids || []).map((id) => objects.get(id)).filter(Boolean)
      .map((o) => ({ object_id: o.id, label: o.label, bbox: o.photo_id === step.photo_id ? o.bbox || null : null })),
  }));
  const last = steps[steps.length - 1];
  add({ id: 'outro', kind: 'outro', photo_id: last.photo_id, photo_url: last.photo_url, caption: lesson.title, narration: say.outro(steps.length) });
  return {
    lesson_id: lesson.id, character_id: character ? character.id : null, title: lesson.title, language,
    audio: lesson.settings && lesson.settings.audio_enabled === false ? 'off' : 'browser',
    scenes, total_ms: scenes.reduce((sum, scene) => sum + scene.duration_ms, 0),
  };
}

async function fetchFilm(ctx, lessonId, character) {
  const local = async () => {
    const lesson = await ctx.api(`/api/lessons/${encodeURIComponent(lessonId)}`);
    let scan = null;
    try { scan = await ctx.api(`/api/home/scans/${encodeURIComponent(lesson.scan_id)}`); } catch {}
    return localFilm(lesson, scan, character);
  };
  if (ctx.isMock) return local();
  return ctx.api(`/api/lessons/${encodeURIComponent(lessonId)}/film`, {
    method: 'POST',
    body: { character_id: character ? character.id : null },
  });
}

/** Open the film for a lesson.
    character:   the guide to show and voice it with (a Character record), or null
    pickGuide:   with no character given, use the newest saved guide if there is one
    sensoryMode: the lesson's "calm" or "standard", which sets how lively the motion is
    onPractise:  when given, the end card offers "I'm ready to practise" */
export async function openFilm(ctx, { lessonId, character = null, pickGuide = false, sensoryMode = 'calm', onPractise = null }) {
  ensureStyles('hsf-styles', CSS);
  const motion = motionFor(sensoryMode);
  const clock = createClock();
  const cameraMoves = clock.scope();
  const sceneTimers = clock.scope();

  let t = TEXT.en;
  let film = null;
  let puppet = null;
  let index = -1;
  let run = 0;          // changes whenever the scene being played changes
  let started = false;
  let playing = false;
  let ended = false;
  let closed = false;
  let sceneStart = 0;
  let line = null;      // the narration in progress: { kind, finish }
  const cam = { x: 0, y: 0, s: 1 };
  let rect = { x: 0, y: 0, w: 1, h: 1 }; // where the current photo sits inside the screen (0..1)
  let shownPhoto = '';
  const ratios = new Map(); // photo url -> width / height

  const title = el('h1', { id: 'hsf-title' }, t.film);
  const cardNote = el('p', null, t.loading);
  const cardActions = el('div', { className: 'hsf-card-actions' });
  const card = el('div', { className: 'hsf-card is-on' }, el('div', { className: 'hsf-card-box' }, title, cardNote, cardActions));
  const photoA = el('img', { className: 'hsf-photo', alt: '' });
  const photoB = el('img', { className: 'hsf-photo', alt: '', style: { opacity: '0' } });
  let front = photoA;
  let back = photoB;
  const dim = el('div', { className: 'hsf-dim' });
  const rings = el('div', { style: { position: 'absolute', inset: '0' } });
  const stage = el('div', { className: 'hsf-stage' }, dim, rings);
  const camera = el('div', { className: 'hsf-camera' }, photoA, photoB, stage);
  const badges = el('div', { className: 'hsf-badges' });
  const screen = el('div', { className: 'hsf-screen' }, camera, badges, card);
  const view = el('div', { className: 'hsf-view' }, screen);
  const captionText = el('span');
  const caption = el('div', { className: 'hsf-caption' }, captionText);
  const playLabel = el('span', { className: 'hsf-label' }, t.play);
  const playButton = el('button', { className: 'hsf-btn hsf-btn--main', type: 'button', disabled: true });
  const track = el('div', { className: 'hsf-track' });
  const time = el('span', { className: 'hsf-time' }, '0:00');
  const note = el('span', { className: 'hsf-note' });
  const againButton = el('button', { className: 'hsf-btn', type: 'button', disabled: true });
  const closeButton = el('button', { className: 'hsf-btn', type: 'button' });
  const bar = el('div', { className: 'hsf-bar' }, playButton, track, time, note, againButton, closeButton);
  const dialog = el('dialog', { className: 'hsf', 'aria-labelledby': 'hsf-title' }, view, caption, bar);
  const audio = new Audio();
  audio.preload = 'auto';
  let fills = [];

  const labelButtons = () => {
    playButton.replaceChildren(icon(playing ? 'pause' : 'play', 24), playLabel);
    playLabel.textContent = playing ? t.pause : t.play;
    playButton.setAttribute('aria-label', playing ? t.pause : t.play);
    againButton.replaceChildren(icon('rotateCcw', 20), el('span', { className: 'hsf-label' }, t.again));
    againButton.setAttribute('aria-label', t.again);
    closeButton.replaceChildren(icon('x', 22), el('span', { className: 'hsf-label' }, t.close));
    closeButton.setAttribute('aria-label', t.close);
  };
  labelButtons();

  // ---- layout: the screen takes the first photo's shape and the largest size that fits

  let screenRatio = 4 / 3;
  const fitScreen = () => {
    const availW = view.clientWidth - 24;
    const availH = view.clientHeight - 12;
    if (availW <= 0 || availH <= 0) return;
    const width = Math.min(availW, availH * screenRatio);
    screen.style.width = `${Math.floor(width)}px`;
    screen.style.height = `${Math.floor(width / screenRatio)}px`;
    if (puppet) puppet.setLayer(stage.clientWidth, stage.clientHeight);
  };
  const resizeObserver = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(fitScreen) : null;

  const placeStage = (url) => {
    const ratio = ratios.get(url) || screenRatio;
    const w = Math.min(1, ratio / screenRatio);
    const h = Math.min(1, screenRatio / ratio);
    rect = { x: (1 - w) / 2, y: (1 - h) / 2, w, h };
    Object.assign(stage.style, { left: `${rect.x * 100}%`, top: `${rect.y * 100}%`, width: `${rect.w * 100}%`, height: `${rect.h * 100}%` });
    if (puppet) puppet.setLayer(stage.clientWidth, stage.clientHeight);
  };

  const loadPhoto = (url) => new Promise((resolve) => {
    if (ratios.has(url)) { resolve(); return; }
    const probe = new Image();
    probe.onload = () => { ratios.set(url, probe.naturalWidth / Math.max(1, probe.naturalHeight)); resolve(); };
    probe.onerror = () => resolve();
    probe.src = url;
  });

  // ---- camera: x, y, s place the photo so the part being talked about fills the screen

  const paintCamera = () => {
    camera.style.transform = `translate(${cam.x * 100}%, ${cam.y * 100}%) scale(${cam.s})`;
    stage.style.setProperty('--cam', String(cam.s));
  };
  const frame = (box, maxZoom) => {
    // box is in the photo's coordinates; convert to the screen's and centre on it
    if (!box) return { x: 0, y: 0, s: 1 };
    const w = box[2] * rect.w;
    const h = box[3] * rect.h;
    const s = clamp(Math.min(0.7 / Math.max(w, 0.01), 0.74 / Math.max(h, 0.01)), 1, maxZoom);
    const cx = rect.x + (box[0] + box[2] / 2) * rect.w;
    const cy = rect.y + (box[1] + box[3] / 2) * rect.h;
    return { s, x: clamp(0.5 - cx * s, 1 - s, 0), y: clamp(0.5 - cy * s, 1 - s, 0) };
  };
  const glide = (target, ms, ease = EASE.inOut) => {
    cameraMoves.cancel();
    const from = { ...cam };
    return cameraMoves.tween(ms, (k) => {
      cam.x = from.x + (target.x - from.x) * k;
      cam.y = from.y + (target.y - from.y) * k;
      cam.s = from.s + (target.s - from.s) * k;
      paintCamera();
    }, ease);
  };
  const union = (a, b) => {
    const left = Math.min(a[0], b[0]);
    const top = Math.min(a[1], b[1]);
    return [left, top, Math.max(a[0] + a[2], b[0] + b[2]) - left, Math.max(a[1] + a[3], b[1] + b[3]) - top];
  };

  // ---- narration: the lesson's own Gemini audio, the device's voice, or silent timing

  const stopVoice = () => {
    if (line) { const done = line.finish; line = null; done(false); }
    try { audio.pause(); } catch {}
    try { if (window.speechSynthesis) window.speechSynthesis.cancel(); } catch {}
    if (puppet) puppet.setTalking(false);
  };
  const speak = (scene) => new Promise((resolve) => {
    const current = { kind: 'silent', finish: null };
    current.finish = (spoken) => {
      if (line === current) line = null;
      if (puppet) puppet.setTalking(false);
      resolve(spoken);
    };
    line = current;
    const text = scene.narration || '';
    const byDevice = () => {
      if (!window.speechSynthesis || !text || film.audio === 'off') { current.finish(false); return; }
      try {
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.lang = film.language === 'zh' ? 'zh-CN' : 'en-US';
        utterance.rate = 0.85;
        utterance.onend = () => current.finish(true);
        utterance.onerror = () => current.finish(false);
        current.kind = 'speech';
        window.speechSynthesis.cancel();
        window.speechSynthesis.speak(utterance);
        if (puppet) puppet.setTalking(true);
      } catch { current.finish(false); }
    };
    if (film.audio === 'gemini_tts' && scene.audio_url) {
      current.kind = 'audio';
      audio.onended = () => current.finish(true);
      audio.onerror = () => { if (line === current) byDevice(); };
      audio.src = scene.audio_url;
      audio.play()
        .then(() => { if (puppet && line === current) puppet.setTalking(true); })
        // Refused by the browser: use the device voice. (A pause also lands here; then
        // the line stays as it is and Play carries on with it.)
        .catch(() => { if (line === current && playing) byDevice(); });
    } else {
      byDevice();
    }
  });

  // ---- what is on screen for one scene

  const setCaption = (text) => {
    if (captionText.textContent === text) return;
    captionText.style.opacity = '0';
    window.setTimeout(() => {
      if (closed) return;
      captionText.textContent = text;
      captionText.style.opacity = '1';
    }, motion === 'none' ? 0 : 160);
  };
  const setBadges = (scene) => {
    const steps = film.scenes.filter((sc) => sc.kind === 'step').length;
    badges.replaceChildren(
      ...(scene.kind === 'step' ? [el('span', { className: 'hsf-badge' }, t.step(scene.step_number, steps))] : []),
      ...(scene.adult_required ? [el('span', { className: 'hsf-badge hsf-badge--adult' }, t.adult)] : []),
    );
  };
  const showCard = (heading, sub, actions) => {
    title.textContent = heading;
    cardNote.textContent = sub || '';
    cardNote.style.display = sub ? '' : 'none';
    cardActions.replaceChildren(...actions);
    card.classList.add('is-on');
  };
  const hideCard = () => { card.classList.remove('is-on'); cardActions.replaceChildren(); };
  const setRings = (scene) => {
    const boxed = scene.targets.filter((target) => Array.isArray(target.bbox));
    rings.replaceChildren(...boxed.map((target) => {
      const [x, y, w, h] = target.bbox;
      return el('div', {
        className: 'hsf-ring',
        style: { left: `${x * 100}%`, top: `${y * 100}%`, width: `${w * 100}%`, height: `${h * 100}%` },
      }, el('span', { className: 'hsf-chip' }, target.label));
    }));
    if (scene.focus) {
      const [x, y, w, h] = scene.focus;
      const pad = 0.012;
      Object.assign(dim.style, { left: `${(x - pad) * 100}%`, top: `${(y - pad) * 100}%`, width: `${(w + pad * 2) * 100}%`, height: `${(h + pad * 2) * 100}%` });
    }
    dim.classList.remove('is-on');
    return boxed;
  };
  const lightRings = (on) => {
    for (const ring of rings.children) ring.classList.toggle('is-on', on);
    dim.classList.toggle('is-on', on && rings.children.length > 0);
  };

  const swapPhoto = async (url, my) => {
    if (url === shownPhoto) return true;
    await loadPhoto(url);
    if (my !== run) return false;
    back.src = url;
    try { await back.decode(); } catch {}
    if (my !== run) return false;
    const first = !shownPhoto;
    shownPhoto = url;
    lightRings(false);
    if (puppet && !first) puppet.state.opacity = 0;
    const incoming = back;
    const outgoing = front;
    front = incoming;
    back = outgoing;
    if (!first && motion !== 'none') {
      await sceneTimers.tween(450, (k) => { incoming.style.opacity = String(k); outgoing.style.opacity = String(1 - k); });
    }
    incoming.style.opacity = '1';
    outgoing.style.opacity = '0';
    if (my !== run) return false;
    placeStage(url);
    cam.x = 0; cam.y = 0; cam.s = 1;
    paintCamera();
    if (puppet && !first) { puppet.begin(); puppet.place(puppet.spotFor(null)); }
    return true;
  };

  const paintProgress = () => {
    if (!film || index < 0) return false;
    const scene = film.scenes[index];
    const part = ended ? 1 : clamp((clock.time() - sceneStart) / Math.max(1, scene.duration_ms), 0, 1);
    fills.forEach((fill, i) => { fill.style.transform = `scaleX(${i < index ? 1 : i === index ? part : 0})`; });
    const before = film.scenes.slice(0, index).reduce((sum, sc) => sum + sc.duration_ms, 0);
    time.textContent = `${stamp(before + part * scene.duration_ms)} / ${stamp(film.total_ms)}`;
    return playing && !ended;
  };

  const playScene = async (i, my) => {
    const scene = film.scenes[i];
    const alive = () => my === run && !closed;
    index = i;
    ended = false;
    sceneStart = clock.time();
    clock.onFrame(paintProgress);
    hideCard();
    setBadges(scene);
    if (!(await swapPhoto(scene.photo_url, my)) || !alive()) return;
    sceneStart = clock.time();
    const boxed = setRings(scene);
    const target = boxed[0] || null;
    const edge = scene.kind === 'intro' || scene.kind === 'outro';
    setCaption(edge ? scene.narration : scene.kind === 'object' ? scene.narration : scene.caption);

    // Where the guide will stand decides the shot: the camera frames guide and object together.
    const spot = puppet ? puppet.spotFor(target ? target.bbox : null) : null;
    let shot = scene.focus;
    if (shot && spot) shot = union(shot, puppet.boxAt(spot));
    const maxZoom = motion === 'full' ? 2.2 : 1.8;
    const to = frame(shot, maxZoom);
    const travel = motion === 'none' ? 0 : motion === 'full' ? 1100 : 1500;
    const spoken = speak(scene);
    const next = film.scenes[i + 1];
    if (next && next.audio_url) fetch(next.audio_url).catch(() => {}); // warm the cache so the next line starts at once

    const token = puppet ? puppet.begin() : 0;
    const act = (async () => {
      if (!puppet) return;
      puppet.setIdle(false);
      if (puppet.state.opacity === 0) {
        if (!(await puppet.enter(spot, motion))) return;
        if (scene.kind === 'intro') { await puppet.wave(motion); return; }
      } else if (!(await puppet.moveTo(spot, motion))) return;
      if (!puppet.isCurrent(token)) return;
      if (scene.kind === 'outro') { await puppet.cheer(motion); return; }
      if (target) await puppet.pointAt(target.bbox, motion);
      else await puppet.relax(motion);
    })();

    // The highlight comes up with the first word, while the camera is still travelling.
    requestAnimationFrame(() => { if (alive() && index === i) lightRings(true); });
    await glide(to, travel);
    if (!alive()) return;
    // A slow push-in for the rest of the scene keeps the picture alive, like a video.
    if (motion !== 'none') {
      const drift = motion === 'full' ? 1.05 : 1.03;
      const s = to.s * drift;
      const cx = (0.5 - to.x) / to.s;
      const cy = (0.5 - to.y) / to.s;
      glide({ s, x: clamp(0.5 - cx * s, 1 - s, 0), y: clamp(0.5 - cy * s, 1 - s, 0) }, Math.max(4000, scene.duration_ms * 1.5), EASE.out);
    }

    // The scene lasts as long as its narration; without sound, as long as it takes to read.
    const cap = sceneTimers.wait(scene.duration_ms + 8000);
    const wasSpoken = await Promise.race([spoken, cap.then(() => false)]);
    if (!alive()) return;
    await act;
    if (!alive()) return;
    // Never cut away sooner than the storyboard says: a short line still gets time for
    // the camera to arrive and the guide to point. A line that ran long gets a breath.
    const shown = clock.time() - sceneStart;
    const least = Math.max(scene.duration_ms, travel + 1600);
    if (shown < least) { if (!(await sceneTimers.wait(least - shown))) return; }
    else if (wasSpoken && !(await sceneTimers.wait(500))) return;
    if (!alive()) return;
    sceneTimers.cancel();
    if (i + 1 < film.scenes.length) {
      playScene(i + 1, my);
      return;
    }
    ended = true;
    playing = false;
    labelButtons();
    paintProgress();
    lightRings(false);
    const again = el('button', { className: 'hsf-btn hsf-btn--plain', type: 'button', onClick: () => start(0) }, icon('rotateCcw', 20), t.again);
    const done = el('button', { className: 'hsf-btn hsf-btn--plain', type: 'button', onClick: () => dialog.close() }, t.close);
    const practise = onPractise
      ? el('button', { className: 'hsf-btn hsf-btn--big', type: 'button', onClick: () => { dialog.close(); onPractise(); } }, t.practise)
      : null;
    showCard(t.theEnd, film.title, [practise, again, done].filter(Boolean));
    (practise || again).focus();
  };

  const start = (i) => {
    run += 1;
    sceneTimers.cancel();
    cameraMoves.cancel();
    stopVoice();
    if (puppet) {
      puppet.begin();
      if (i === 0) puppet.state.opacity = 0; // a replay starts with the guide coming in again
    }
    started = true;
    playing = true;
    clock.resume();
    labelButtons();
    playScene(i, run);
  };
  const pause = () => {
    if (!playing) return;
    playing = false;
    clock.pause();
    if (line && line.kind === 'audio') { try { audio.pause(); } catch {} }
    if (line && line.kind === 'speech') { try { window.speechSynthesis.pause(); } catch {} }
    labelButtons();
  };
  const resume = () => {
    if (playing || !started || ended) return;
    playing = true;
    clock.resume();
    if (line && line.kind === 'audio') audio.play().catch(() => {});
    if (line && line.kind === 'speech') { try { window.speechSynthesis.resume(); } catch {} }
    clock.onFrame(paintProgress);
    labelButtons();
  };

  playButton.addEventListener('click', () => {
    if (!film) return;
    if (!started || ended) start(0);
    else if (playing) pause();
    else resume();
  });
  againButton.addEventListener('click', () => { if (film) start(0); });
  closeButton.addEventListener('click', () => dialog.close());
  const onHidden = () => { if (document.hidden) pause(); };
  document.addEventListener('visibilitychange', onHidden);
  dialog.addEventListener('close', () => {
    closed = true;
    run += 1;
    stopVoice();
    audio.removeAttribute('src');
    clock.stop();
    if (resizeObserver) resizeObserver.disconnect();
    document.removeEventListener('visibilitychange', onHidden);
    dialog.remove();
  });

  document.body.appendChild(dialog);
  dialog.showModal();
  closeButton.focus();
  fitScreen();
  if (resizeObserver) resizeObserver.observe(view);

  // ---- load, then wait on a poster for the tap that starts it

  try {
    if (!character && pickGuide) {
      try {
        const guides = await ctx.api('/api/characters');
        // only a guide an adult has approved (older records and the mock carry no review field)
        character = (Array.isArray(guides) ? guides : []).find((g) => g.review === undefined || g.review === 'approved') || null;
      } catch { character = null; }
    }
    film = await fetchFilm(ctx, lessonId, character);
    if (closed) return;
    if (!film.scenes || !film.scenes.length) throw new Error('empty film');
    t = TEXT[film.language] || TEXT.en;
    await loadPhoto(film.scenes[0].photo_url);
    if (closed) return;
    screenRatio = clamp(ratios.get(film.scenes[0].photo_url) || 4 / 3, 0.6, 2.2);
    fitScreen();
    front.src = film.scenes[0].photo_url;
    shownPhoto = film.scenes[0].photo_url;
    placeStage(shownPhoto);
    paintCamera();
    if (character) {
      puppet = createPuppet(character, clock);
      puppet.setMotion(motion);
      puppet.state.size = 0.3;
      stage.appendChild(puppet.node);
      puppet.setLayer(stage.clientWidth, stage.clientHeight);
    }
    const total = Math.max(1, film.total_ms);
    fills = film.scenes.map((scene, i) => {
      const fill = el('i');
      track.appendChild(el('button', {
        className: 'hsf-seg', type: 'button', style: { flex: `${scene.duration_ms / total} 1 0` },
        'aria-label': t.goto(scene.caption), title: scene.caption, onClick: () => start(i),
      }, fill));
      return fill;
    });
    time.textContent = `0:00 / ${stamp(film.total_ms)}`;
    note.textContent = film.audio === 'gemini_tts' ? t.voiceGemini : film.audio === 'browser' ? t.voiceBrowser : t.voiceOff;
    playButton.disabled = false;
    againButton.disabled = false;
    labelButtons();
    const begin = el('button', { className: 'hsf-btn hsf-btn--big', type: 'button', onClick: () => start(0) }, icon('play', 28), t.play);
    showCard(film.title, character ? t.withGuide(character.name) : '', [begin]);
    begin.focus();
  } catch (err) {
    if (closed) return;
    const done = el('button', { className: 'hsf-btn hsf-btn--plain', type: 'button', onClick: () => dialog.close() }, t.close);
    showCard(t.failed, (err && err.detail) || '', [done]);
    done.focus();
  }
}
