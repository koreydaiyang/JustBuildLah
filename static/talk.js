/* HomeSteps: talking with the guide (Developer B, self-contained).

   A small panel on the practice page. The child taps a ready-made question, types one,
   or (if they want to, and the device allows it) records a short one. One request goes
   to the server per turn; the answer comes back as text, a gesture for the guide and,
   when it is about a thing in the photo, which thing to point at. The guide in the
   photo then waves, thinks, cheers or walks over and points, and says the answer.

   Speech is never required: every question can be tapped or typed, and the answer is
   always written. Nothing listens until the child taps the microphone, and nothing of
   the conversation is kept after the page is left. */

import { el, icon } from './components.js';
import { isReady, xapi } from './extra-api.js';
import { ensureStyles } from './guide.js';

const STYLES = `
.hst { display: flex; flex-direction: column; gap: 10px; }
.hst[hidden], .hst [hidden] { display: none !important; }
.hst-open { align-self: flex-start; }
.hst-panel {
  display: flex; flex-direction: column; gap: 10px; padding: 14px;
  border-radius: var(--radius-md); background: var(--color-neutral-100); border: 1.5px solid var(--color-divider);
}
.hst-head { display: flex; align-items: center; gap: 8px; font: 700 15px/1.2 var(--font-body); }
.hst-head button { margin-left: auto; }
.hst-said { margin: 0; font-size: 14px; color: var(--color-neutral-700); }
.hst-reply { margin: 0; font-size: 19px; line-height: 1.35; min-height: 1.35em; }
.hst-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.hst-chip {
  min-height: 44px; padding: 8px 14px; border-radius: 999px; cursor: pointer;
  border: 1.5px solid var(--color-accent-2-500); background: var(--color-accent-2-100); color: var(--color-accent-2-900);
  font: 600 15px/1.2 var(--font-body);
}
.hst-chip:hover:not(:disabled) { background: var(--color-accent-2-200); }
.hst-chip:disabled, .hst-mic:disabled { opacity: 0.5; cursor: not-allowed; }
.hst-row { display: flex; gap: 6px; align-items: stretch; }
.hst-row .input { flex: 1; min-width: 0; min-height: 48px; font-size: 16px; }
.hst-mic {
  flex: none; width: 52px; min-height: 48px; border-radius: var(--radius-md); cursor: pointer; display: grid; place-items: center;
  border: 1.5px solid var(--color-accent-700); background: var(--color-neutral-100); color: var(--color-accent-700);
}
.hst-mic[aria-pressed="true"] { background: var(--color-accent); color: var(--color-neutral-100); }
.hst-status { margin: 0; font-size: 14px; min-height: 1.3em; color: var(--color-neutral-800); }
`;

const TEXT = {
  en: {
    open: (name) => `Talk with ${name}`,
    title: (name) => `Talking with ${name}`,
    close: 'Close',
    placeholder: 'Type a question',
    send: 'Ask',
    micStart: 'Record a question',
    micStop: 'Stop recording',
    listening: 'I am listening. Tap the microphone again when you have finished.',
    thinking: 'Thinking…',
    youSaid: 'You said: ',
    tooShort: 'I did not hear anything. You can try again, or tap a question.',
    noMic: 'The microphone is not allowed here. You can type or tap a question.',
    failed: 'I cannot answer right now. You can try again in a little while.',
    off: 'A grown-up has turned talking off.',
    stepChips: ['What do I do now?', 'Where is it?', 'Can you say it again?'],
    freeChips: ['Hello!', 'What will we do?', 'Who are you?'],
    hello: 'You can ask me about this lesson. Tap a question, or type one.',
  },
  zh: {
    open: (name) => `和${name}说话`,
    title: (name) => `正在和${name}说话`,
    close: '关闭',
    placeholder: '输入一个问题',
    send: '问',
    micStart: '录一个问题',
    micStop: '停止录音',
    listening: '我在听。说完后再点一下麦克风。',
    thinking: '正在想…',
    youSaid: '你说：',
    tooShort: '我没有听到声音。你可以再试一次，或者点一个问题。',
    noMic: '这里不能使用麦克风。你可以打字或者点一个问题。',
    failed: '我现在回答不了。你可以等一会儿再试。',
    off: '大人把说话功能关掉了。',
    stepChips: ['现在我要做什么？', '它在哪里？', '可以再说一次吗？'],
    freeChips: ['你好！', '我们要做什么？', '你是谁？'],
    hello: '你可以问我这节课的事。点一个问题，或者打字。',
  },
};

const MAX_RECORD_MS = 15000;
const RATE = 16000;

function micIcon() {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  for (const [k, v] of Object.entries({ width: 24, height: 24, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': 2.5, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true' })) svg.setAttribute(k, v);
  for (const d of ['M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z', 'M19 10v2a7 7 0 0 1-14 0v-2', 'M12 19v3']) {
    const path = document.createElementNS(ns, 'path');
    path.setAttribute('d', d);
    svg.appendChild(path);
  }
  return svg;
}

const canRecord = () => Boolean(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder && (window.AudioContext || window.webkitAudioContext) && window.OfflineAudioContext);

/** Whatever the browser recorded (WebM, MP4...) as a small mono 16 kHz WAV, which is
    what the server accepts. Returns null for silence-length clips. */
async function toWav(blob) {
  const Ctx = window.AudioContext || window.webkitAudioContext;
  const decoder = new Ctx();
  let decoded;
  try {
    decoded = await decoder.decodeAudioData(await blob.arrayBuffer());
  } finally {
    try { await decoder.close(); } catch {}
  }
  if (!decoded || decoded.duration < 0.3) return null;
  const frames = Math.ceil(Math.min(decoded.duration, MAX_RECORD_MS / 1000 + 1) * RATE);
  const offline = new OfflineAudioContext(1, frames, RATE);
  const source = offline.createBufferSource();
  source.buffer = decoded;
  source.connect(offline.destination);
  source.start();
  const samples = (await offline.startRendering()).getChannelData(0);
  const out = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const ascii = (at, text) => { for (let i = 0; i < text.length; i += 1) out.setUint8(at + i, text.charCodeAt(i)); };
  ascii(0, 'RIFF'); out.setUint32(4, 36 + samples.length * 2, true); ascii(8, 'WAVE'); ascii(12, 'fmt ');
  out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true);
  out.setUint32(24, RATE, true); out.setUint32(28, RATE * 2, true); out.setUint16(32, 2, true); out.setUint16(34, 16, true);
  ascii(36, 'data'); out.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i += 1) {
    const v = Math.max(-1, Math.min(1, samples[i]));
    out.setInt16(44 + i * 2, v < 0 ? v * 0x8000 : v * 0x7fff, true);
  }
  return new Blob([out.buffer], { type: 'audio/wav' });
}

function childWantsVoice() {
  try { return JSON.parse(localStorage.getItem('hs-child-prefs') || '{}').voice !== false; } catch { return true; }
}

/** The talk panel for the practice page. `memory` is a plain object the page keeps while
    it is mounted; the same panel node is handed back on every re-render, so a page
    update never interrupts a question or an answer.

    info: { character, lesson, step (or null), photoId, guide (the scene guide's memory),
            motion, hushPage (stops the page's own narration) } */
export function talkPanel(memory, ctx, info) {
  if (!info.character || !info.lesson || !isReady(info.character)) return null;
  memory.info = info;
  if (memory.node) { memory.refresh(); return memory.node; }

  ensureStyles('hst-styles', STYLES);
  const api = xapi(ctx);
  const t = () => TEXT[memory.info.lesson.settings?.language] || TEXT.en;
  const history = []; // this page only: { role: 'child' | 'guide', text }
  let open = false;
  let busy = false;
  let enabled = null; // unknown until the server says whether a grown-up allows talking
  let recorder = null;
  let recordTimer = 0;
  let audio = null;
  let settleTimer = 0;
  let gone = false;

  const node = el('div', { className: 'hst', hidden: true });
  const openButton = el('button', { className: 'btn btn-sage btn-body hst-open', type: 'button' });
  const title = el('span');
  const closeButton = el('button', { className: 'btn btn-ghost btn-body', type: 'button', style: { minHeight: '40px', padding: '4px 10px' } });
  const said = el('p', { className: 'hst-said', hidden: true });
  const reply = el('p', { className: 'hst-reply', 'aria-live': 'polite' });
  const chips = el('div', { className: 'hst-chips' });
  const input = el('input', { className: 'input input-light', type: 'text', maxlength: '200', autocomplete: 'off', enterkeyhint: 'send' });
  const sendButton = el('button', { className: 'btn btn-primary btn-body', type: 'submit', style: { minHeight: '48px' } });
  const micButton = el('button', { className: 'hst-mic', type: 'button', 'aria-pressed': 'false', hidden: !canRecord() }, micIcon());
  const status = el('p', { className: 'hst-status', role: 'status' });
  const form = el('form', { className: 'hst-row', onSubmit: (event) => { event.preventDefault(); ask({ text: input.value }); } }, input, micButton, sendButton);
  const panel = el('div', { className: 'hst-panel', hidden: true },
    el('div', { className: 'hst-head' }, title, closeButton), said, reply, chips, form, status);
  node.append(openButton, panel);

  const puppet = () => {
    const guide = memory.info.guide;
    return guide && guide.puppet && guide.puppet.node.isConnected ? guide.puppet : null;
  };

  const stopSound = () => {
    if (audio) { try { audio.pause(); } catch {} audio = null; }
    try { if (window.speechSynthesis) window.speechSynthesis.cancel(); } catch {}
    const p = puppet();
    if (p) p.setTalking(false);
  };

  /** When the answer is over the guide goes back to what the step needs it to do. */
  const settle = (ms) => {
    clearTimeout(settleTimer);
    settleTimer = setTimeout(() => {
      const guide = memory.info.guide;
      const p = puppet();
      if (p) p.setTalking(false);
      if (guide && typeof guide.resume === 'function' && p) guide.resume();
    }, ms);
  };

  const speak = (turn) => {
    const lesson = memory.info.lesson;
    const readingMs = Math.max(2600, turn.reply.length * 75);
    if (lesson.settings?.audio_enabled === false || !childWantsVoice()) { settle(readingMs + 1200); return; }
    const p = puppet();
    const started = () => { if (p) p.setTalking(true); };
    const ended = () => settle(1200);
    const browserVoice = () => {
      try {
        if (!window.speechSynthesis) throw new Error('no speech');
        const say = new SpeechSynthesisUtterance(turn.reply);
        say.lang = lesson.settings?.language === 'zh' ? 'zh-CN' : 'en-US';
        say.rate = 0.85;
        say.onstart = started;
        say.onend = ended;
        say.onerror = ended;
        window.speechSynthesis.speak(say);
        settle(readingMs + 6000); // in case the browser never reports the end
      } catch {
        settle(readingMs + 1200);
      }
    };
    if (!turn.audio_url) { browserVoice(); return; }
    audio = new Audio(turn.audio_url);
    audio.addEventListener('play', started);
    audio.addEventListener('ended', ended);
    audio.addEventListener('error', browserVoice, { once: true });
    audio.play().catch(() => settle(readingMs + 1200)); // blocked: the written answer is enough
    settle(readingMs + 15000);
  };

  const act = async (turn) => {
    const p = puppet();
    const guide = memory.info.guide;
    if (!p) return;
    const motion = memory.info.motion || 'gentle';
    p.begin();
    p.setIdle(false);
    if (guide.showSpot) guide.showSpot(null);
    const target = turn.target;
    if (turn.gesture === 'point' && target && Array.isArray(target.bbox) && target.photo_id === memory.info.photoId) {
      if (!(await p.moveTo(p.spotFor(target.bbox), motion))) return;
      if (guide.showSpot) guide.showSpot({ bbox: target.bbox, label: target.label });
      await p.pointAt(target.bbox, motion);
    } else if (turn.gesture === 'wave') {
      await p.wave(motion);
    } else if (turn.gesture === 'cheer') {
      await p.cheer(motion);
    } else if (turn.gesture === 'think') {
      await p.think(motion);
    } else {
      await p.relax(motion);
    }
  };

  const setBusy = (on, message = '') => {
    busy = on;
    status.textContent = message;
    for (const control of [input, sendButton, ...chips.querySelectorAll('button')]) control.disabled = on;
    micButton.disabled = on && !recorder;
  };

  const ask = async ({ text = '', wav = null }) => {
    const typed = text.trim();
    if (busy || gone || (!typed && !wav)) return;
    const { character, lesson, step, hushPage } = memory.info;
    if (typeof hushPage === 'function') hushPage();
    stopSound();
    clearTimeout(settleTimer);
    setBusy(true, t().thinking);
    const body = new FormData();
    body.append('character_id', character.id);
    body.append('lesson_id', lesson.id);
    if (step) body.append('step_id', step.id);
    if (wav) body.append('audio', wav, 'talk.wav'); else body.append('text', typed);
    body.append('history', JSON.stringify(history.slice(-6)));
    try {
      const turn = await api('/api/talk', { method: 'POST', body });
      if (gone) return;
      input.value = '';
      said.textContent = turn.heard ? `${t().youSaid}${turn.heard}` : '';
      said.hidden = !turn.heard;
      reply.textContent = turn.reply;
      if (turn.heard) history.push({ role: 'child', text: turn.heard });
      history.push({ role: 'guide', text: turn.reply });
      setBusy(false);
      act(turn);
      speak(turn);
    } catch (err) {
      if (gone) return;
      setBusy(false);
      if (err.status === 403) { enabled = false; memory.refresh(); return; }
      status.textContent = err.status === 422 && err.detail ? err.detail : t().failed;
    }
  };

  const stopRecording = () => {
    clearTimeout(recordTimer);
    if (recorder && recorder.state !== 'inactive') recorder.stop();
  };

  const startRecording = async () => {
    if (busy || recorder) return;
    const { hushPage } = memory.info;
    if (typeof hushPage === 'function') hushPage();
    stopSound();
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
    } catch {
      status.textContent = t().noMic;
      return;
    }
    if (gone) { stream.getTracks().forEach((track) => track.stop()); return; }
    const chunks = [];
    recorder = new MediaRecorder(stream);
    recorder.addEventListener('dataavailable', (event) => { if (event.data && event.data.size) chunks.push(event.data); });
    recorder.addEventListener('stop', async () => {
      const type = recorder.mimeType;
      recorder = null;
      stream.getTracks().forEach((track) => track.stop()); // the microphone is released at once
      micButton.setAttribute('aria-pressed', 'false');
      micButton.setAttribute('aria-label', t().micStart);
      if (gone) return;
      setBusy(true, t().thinking);
      let wav = null;
      try { wav = await toWav(new Blob(chunks, { type })); } catch { wav = null; }
      setBusy(false);
      if (!wav) { status.textContent = t().tooShort; return; }
      ask({ wav });
    });
    recorder.start();
    micButton.setAttribute('aria-pressed', 'true');
    micButton.setAttribute('aria-label', t().micStop);
    status.textContent = t().listening;
    recordTimer = setTimeout(stopRecording, MAX_RECORD_MS);
  };

  micButton.addEventListener('click', () => (recorder ? stopRecording() : startRecording()));
  openButton.addEventListener('click', () => { open = true; memory.refresh(); input.focus({ preventScroll: true }); });
  closeButton.addEventListener('click', () => { open = false; stopRecording(); stopSound(); memory.refresh(); openButton.focus({ preventScroll: true }); });

  let chipsFor = '';
  memory.refresh = () => {
    const text = t();
    const { character, step } = memory.info;
    node.hidden = enabled !== true;
    openButton.hidden = open;
    panel.hidden = !open;
    openButton.replaceChildren(micIcon(), text.open(character.name));
    title.textContent = text.title(character.name);
    closeButton.replaceChildren(icon('x', 16), text.close);
    input.placeholder = text.placeholder;
    input.setAttribute('aria-label', text.placeholder);
    sendButton.textContent = text.send;
    if (!recorder) micButton.setAttribute('aria-label', text.micStart);
    if (!reply.textContent) reply.textContent = text.hello;
    const key = `${step ? 'step' : 'free'}:${text === TEXT.zh ? 'zh' : 'en'}`;
    if (key !== chipsFor) {
      chipsFor = key;
      chips.replaceChildren(...(step ? text.stepChips : text.freeChips).map((question) =>
        el('button', { className: 'hst-chip', type: 'button', disabled: busy, onClick: () => ask({ text: question }) }, question)));
    }
  };

  memory.hush = stopSound;
  memory.destroy = () => {
    gone = true;
    clearTimeout(settleTimer);
    stopRecording();
    stopSound();
    node.remove();
    memory.node = null;
  };
  memory.node = node;
  memory.refresh();

  api('/api/app/settings')
    .then((settings) => { enabled = Boolean(settings && settings.talk_enabled); })
    .catch(() => { enabled = false; })
    .finally(() => { if (!gone) memory.refresh(); });

  return node;
}
