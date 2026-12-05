/* HomeSteps: the grown-up side added after contract v2.0 (Developer B, self-contained).

   - accountMenu     the "Child" / "Admin" dropdown in the header
   - adultOnly       wraps any grown-up page behind the 6-digit passcode
   - mountAdultInbox everything waiting for a grown-up: something worrying their child said,
                     new guides, and photos a child sent in
   - mountAdultSettings  change the passcode, turn talking on or off, lock
   - mountChildSettings  comfort choices kept on this device
   - small helpers the child and plan pages use (waiting guides, the kind of lesson)

   The passcode is a child lock for a shared tablet. It keeps a child out of the grown-up
   pages; it is checked by the server for everything that approves a guide or changes a
   family setting. */

import { clear, el, emptyState, errorState, formatDateTime, icon, loadingState, photoWithBoxes } from './components.js';
import { isReady, xapi } from './extra-api.js';
import { createClock, createPuppet, ensureStyles } from './guide.js';

const STYLES = `
.hsa-account { position: relative; flex: none; display: flex; align-items: center; gap: 6px; }
.hsa-trigger { gap: 8px; min-height: 44px; }
.hsa-trigger[aria-expanded="true"] { background: var(--color-surface); }
.hsa-caret { font-size: 15px; line-height: 1; }
.hsa-pop {
  padding: 8px; min-width: 210px; color: var(--color-text);
  border: 1px solid var(--color-divider); border-radius: var(--radius-md);
  background: var(--color-neutral-100); box-shadow: var(--shadow-lg);
}
.hsa-pop nav { display: flex; flex-direction: column; gap: 2px; }
.hsa-item {
  display: flex; align-items: center; gap: 10px; box-sizing: border-box; width: 100%;
  min-height: 48px; padding: 10px 14px; border: 0; border-radius: var(--radius-sm);
  background: none; color: inherit; cursor: pointer; text-align: left; text-decoration: none;
  font: 600 16px/1.2 var(--font-body);
}
.hsa-item:hover { background: color-mix(in srgb, var(--color-text) 7%, transparent); }
.hsa-item:focus-visible { outline: 3px solid var(--color-accent-700); outline-offset: -3px; }
.hsa-item small { display: block; font-weight: 500; font-size: 12.5px; color: var(--color-neutral-700); margin-top: 2px; }
/* Tethered to its button where the browser can do that itself; otherwise placed by script. */
@supports (position-area: block-end) {
  .hsa-pop {
    inset: auto; margin: 6px 0 0;
    position-area: block-end span-inline-start;
    position-try-fallbacks: flip-block, flip-inline, flip-block flip-inline;
  }
}
@media (prefers-reduced-motion: no-preference) {
  @supports selector(:popover-open) {
    .hsa-pop {
      opacity: 0; translate: 0 -4px;
      transition: opacity, translate, display, overlay; transition-duration: 0.15s;
      transition-behavior: allow-discrete;
    }
    .hsa-pop:popover-open {
      opacity: 1; translate: 0 0; transition-duration: 0.1s;
      @starting-style { opacity: 0; translate: 0 -4px; }
    }
  }
}

/* A class that sets display would otherwise show an element marked hidden. */
.hsa-lock [hidden], .hsa-form [hidden] { display: none !important; }
.hsa-lock { max-width: 440px; margin: var(--space-8) auto; padding: var(--space-8) var(--space-6); gap: var(--space-4); align-items: stretch; text-align: center; }
.hsa-lock-mark { width: 64px; height: 64px; border-radius: 50%; display: grid; place-items: center; margin: 0 auto; background: var(--color-accent-100); color: var(--color-accent-700); }
.hsa-code {
  font: 700 28px/1.2 ui-monospace, "SF Mono", Menlo, monospace; letter-spacing: 0.45em; text-align: center;
  min-height: 60px; padding-left: 0.45em; -webkit-text-security: disc;
}
.hsa-code.is-shown { -webkit-text-security: none; }
.hsa-hint { margin: 0; font-size: 15px; color: var(--color-neutral-800); }

.hsa-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 430px), 1fr)); gap: var(--space-4); align-items: start; }
.hsa-card { gap: var(--space-3); padding: var(--space-4); }
.hsa-pair { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-3); }
.hsa-pair figure { margin: 0; display: flex; flex-direction: column; gap: 6px; font-size: 13px; font-weight: 700; text-align: center; }
.hsa-pair img { width: 100%; aspect-ratio: 1; object-fit: contain; border-radius: var(--radius-md); background: #fff; border: 1px solid var(--color-divider); }
.hsa-poses { display: flex; flex-wrap: wrap; gap: 6px; }
.hsa-poses figure { margin: 0; width: 64px; font-size: 11px; text-align: center; color: var(--color-neutral-700); }
.hsa-poses img { width: 64px; height: 64px; object-fit: contain; border-radius: var(--radius-sm); background: #fff; border: 1px solid var(--color-divider); display: block; }
.hsa-preview {
  position: relative; height: 210px; border-radius: var(--radius-md); overflow: hidden;
  background: linear-gradient(var(--color-neutral-100) 78%, var(--color-neutral-300) 78%);
  border: 1px solid var(--color-divider);
}
.hsa-facts { margin: 0; display: grid; grid-template-columns: auto 1fr; gap: 2px 12px; font-size: 14px; }
.hsa-facts dt { font-weight: 700; color: var(--color-neutral-700); }
.hsa-facts dd { margin: 0; }
.hsa-row { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); }
.hsa-small { font-size: 13px; color: var(--color-neutral-700); margin: 0; }
.hsa-done { display: flex; align-items: center; gap: var(--space-3); padding: 10px 14px; border-radius: var(--radius-md); background: var(--color-neutral-100); flex-wrap: wrap; }
.hsa-done img { width: 48px; height: 48px; border-radius: 50%; object-fit: cover; background: #fff; flex: none; }
.hsa-switch-row { display: flex; align-items: center; gap: var(--space-3); justify-content: space-between; }
.hsa-switch { accent-color: var(--color-accent); margin: 0; cursor: pointer; flex: none; }
.hsa-switch:focus-visible { outline: 3px solid var(--color-accent-700); outline-offset: 4px; }
/* Where the switch control does not exist yet, the same checkbox is drawn as one. */
.hsa-switch.is-drawn {
  appearance: none; width: 52px; height: 30px; border-radius: 999px; position: relative;
  background: var(--color-neutral-400); transition: background 0.15s ease;
}
.hsa-switch.is-drawn::after {
  content: ""; position: absolute; top: 3px; left: 3px; width: 24px; height: 24px; border-radius: 50%;
  background: var(--color-neutral-100); box-shadow: var(--shadow-sm); transition: translate 0.15s ease;
}
.hsa-switch.is-drawn:checked { background: var(--color-accent); }
.hsa-switch.is-drawn:checked::after { translate: 22px 0; }
@media (prefers-reduced-motion: reduce) { .hsa-switch.is-drawn, .hsa-switch.is-drawn::after { transition: none; } }
.hsa-form { display: flex; flex-direction: column; gap: var(--space-3); max-width: 420px; }
.hsa-flag { width: 10px; height: 10px; border-radius: 50%; background: var(--color-error, #b3261e); flex: none; }
.hsa-alert { gap: var(--space-3); padding: var(--space-4); border-left: 6px solid var(--color-error, #b3261e); max-width: 760px; }
.hsa-alert blockquote {
  margin: 0; padding: 12px 16px; border-radius: var(--radius-md); background: var(--color-neutral-100);
  font-size: 20px; font-weight: 600; line-height: 1.35; overflow-wrap: anywhere;
}
.hsa-alert p { margin: 0; font-size: 16px; }
.hsa-form .hsa-code { font-size: 22px; min-height: 52px; }
`;

// ---- what the browser remembers about the lock ---------------------------------------

const KNOWN_FOR_MS = 5 * 60_000; // how long a "yes, unlocked" from the server is trusted before asking again
let unlockedUntil = 0;
let waiting = null; // how many things wait for a grown-up, once known
let toldAboutAlerts = false; // a grown-up is taken to an unread alert once per visit, not on every page

export const adultUnlocked = () => Date.now() < unlockedUntil;
const isAdultRoute = (route) => route.startsWith('/parent');

/** The dot of the Reviews pill: a count when something waits, a tick when nothing does. */
export const reviewDot = () => (waiting ? String(Math.min(waiting, 9)) : '✓');

function paintDot() {
  for (const pill of document.querySelectorAll('.hs-step-pill')) {
    if (pill.dataset.hsReview !== undefined || pill.textContent.trim().endsWith('Reviews')) {
      const dot = pill.querySelector('.hs-step-dot');
      if (dot) dot.textContent = reviewDot();
    }
  }
}

async function countWaiting(ctx) {
  const api = xapi(ctx);
  try {
    const [guides, requests, alerts] = await Promise.all([
      api('/api/admin/characters'), api('/api/admin/requests'), api('/api/admin/alerts').catch(() => []),
    ]);
    waiting = countOf(guides, requests, alerts);
  } catch {
    waiting = null;
  }
  paintDot();
}

const countOf = (guides, requests, alerts) =>
  guides.filter((g) => g.review === 'pending').length
  + requests.filter((r) => r.status === 'pending').length
  + alerts.filter((a) => !a.seen).length;

/** Something a child said is waiting to be read: say so and go to it, once. */
function showAlertsFirst(ctx, status) {
  if (!status || !(status.alerts > 0) || toldAboutAlerts) return false;
  toldAboutAlerts = true;
  ctx.showToast('Your child said something you should read. It is at the top of Reviews.');
  ctx.go('/parent/inbox');
  return true;
}

// The child pages may know only that something waits for a grown-up, never what.
let attention = { at: 0, on: false };
async function needsGrownUp(shell) {
  if (Date.now() - attention.at < 30_000) return attention.on;
  try {
    const settings = await xapi(shell)('/api/app/settings');
    attention = { at: Date.now(), on: Boolean(settings.attention) };
  } catch {
    attention = { at: Date.now(), on: false };
  }
  return attention.on;
}

async function lock(ctx) {
  unlockedUntil = 0;
  waiting = null;
  toldAboutAlerts = false;
  attention.at = 0;
  try { await xapi(ctx)('/api/admin/lock', { method: 'POST', skipGate: true }); } catch {}
}

let lockedOnce = false;

/** For app.js, on every page change: leaving the grown-up pages locks them again, however
    the grown-up left (menu, a link into child space, the logo, a reload). */
export function leaveAdult(shell) {
  if (isAdultRoute(shell.route) || (lockedOnce && !unlockedUntil)) return;
  lockedOnce = true;
  lock(shell);
}

// ---- header: the Child / Admin dropdown ----------------------------------------------

/** shell: { route, go, api, isMock, showToast }. */
export function accountMenu(shell) {
  ensureStyles('hsa-styles', STYLES);
  const inAdmin = isAdultRoute(shell.route);
  const id = 'hs-account-pop';
  let pop = null;
  const close = () => { try { if (pop && pop.matches(':popover-open')) pop.hidePopover(); } catch {} };

  const link = (label, note, hash, glyph) =>
    el('a', { className: 'hsa-item', href: hash, onClick: close }, icon(glyph, 20), el('span', null, label, el('small', null, note)));
  const items = inAdmin
    ? [
        link('Settings', 'Passcode and talking', '#/parent/settings', 'shield'),
        el('button', {
          className: 'hsa-item', type: 'button',
          onClick: async () => { close(); await lock(shell); shell.go('/child'); },
        }, icon('lock', 20), el('span', null, 'Back to child', el('small', null, 'Locks the grown-up pages'))),
      ]
    : [
        link('Settings', 'Movement and voice', '#/child/settings', 'eye'),
        link('Admin', 'For grown-ups · needs the passcode', '#/parent', 'lock'),
      ];
  const flag = el('span', { className: 'hsa-flag', hidden: true, role: 'img', 'aria-label': 'Something is waiting for a grown-up' });
  if (!inAdmin) {
    needsGrownUp(shell).then((on) => {
      if (!on) return;
      flag.hidden = false;
      const note = items[1].querySelector('small');
      if (note) note.textContent = 'Something is waiting for a grown-up';
    });
  }
  const list = el('nav', { 'aria-label': inAdmin ? 'Admin menu' : 'Child menu' }, items);

  // Without the Popover API the same links simply sit in the header.
  if (!Object.hasOwn(HTMLElement.prototype, 'popover')) return el('div', { className: 'hsa-account' }, list);

  const trigger = el('button', {
    className: 'btn btn-secondary btn-body hsa-trigger', type: 'button', popovertarget: id, 'aria-expanded': 'false',
  }, icon(inAdmin ? 'shield' : 'user', 18), inAdmin ? 'Admin' : 'Child', flag, el('span', { className: 'hsa-caret', 'aria-hidden': 'true' }, '▾'));
  pop = el('div', { id, popover: 'auto', className: 'hsa-pop' }, list);
  pop.addEventListener('toggle', (event) => {
    const open = event.newState === 'open';
    trigger.setAttribute('aria-expanded', String(open));
    if (!open || CSS_ANCHORS) return;
    // No CSS anchor positioning: put the menu under its button, inside the window.
    const at = trigger.getBoundingClientRect();
    Object.assign(pop.style, { position: 'fixed', inset: 'auto', margin: '0' });
    const width = pop.offsetWidth;
    pop.style.top = `${Math.round(at.bottom + 6)}px`;
    pop.style.left = `${Math.round(Math.max(8, Math.min(at.right - width, window.innerWidth - width - 8)))}px`;
  });
  return el('div', { className: 'hsa-account' }, trigger, pop);
}

const CSS_ANCHORS = Boolean(window.CSS && window.CSS.supports && window.CSS.supports('position-area: block-end'));

/** Extra pills for the grown-up step bar, in the shape app.js already renders. */
export function adultNavItems(route) {
  return [
    { n: reviewDot(), label: 'Reviews', active: route === '/parent/inbox', disabled: false, to: '/parent/inbox' },
    { n: '⚙', label: 'Settings', active: route === '/parent/settings', disabled: false, to: '/parent/settings' },
  ];
}

// ---- the passcode ---------------------------------------------------------------------

function codeInput(id, describedBy) {
  const input = el('input', {
    id, className: 'input input-light hsa-code', type: 'text', inputmode: 'numeric', pattern: '\\d{6}',
    maxlength: '6', autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', required: true,
    'aria-describedby': describedBy,
  });
  input.addEventListener('input', () => { input.value = input.value.replace(/\D/g, '').slice(0, 6); });
  return input;
}

function passcodeScreen(root, ctx, onUnlocked) {
  ensureStyles('hsa-styles', STYLES);
  const api = xapi(ctx);
  let busy = false;
  const problem = el('div', { className: 'hs-callout hs-callout-error', role: 'alert', hidden: true });
  const input = codeInput('hs-passcode', 'hs-passcode-hint');
  const submit = el('button', { className: 'btn btn-primary btn-lg', type: 'submit' }, icon('lock', 18), 'Unlock');
  const say = (text) => { problem.textContent = text; problem.hidden = !text; };

  const form = el('form', {
    className: 'card hsa-lock', novalidate: true,
    onSubmit: async (event) => {
      event.preventDefault();
      if (busy) return;
      if (!/^\d{6}$/.test(input.value)) { say('Enter all 6 digits.'); input.focus(); return; }
      busy = true;
      submit.disabled = true;
      say('');
      try {
        // skipGate: a wrong passcode answers 401, which must not open the demo-code dialog.
        const status = await api('/api/admin/unlock', { method: 'POST', body: { passcode: input.value }, skipGate: true });
        unlockedUntil = Date.now() + KNOWN_FOR_MS;
        await countWaiting(ctx);
        if (showAlertsFirst(ctx, status)) return;
        if (status.default_passcode) ctx.showToast('The passcode is still the starting one. You can change it in Settings.');
        onUnlocked();
      } catch (err) {
        input.value = '';
        say(err.detail || 'That passcode is not right.');
        input.focus();
      } finally {
        busy = false;
        submit.disabled = false;
      }
    },
  },
    el('span', { className: 'hsa-lock-mark', 'aria-hidden': 'true' }, icon('lock', 30)),
    el('h1', { style: { margin: 0, fontSize: 'clamp(28px, 4vw, 36px)' } }, 'Grown-ups only'),
    el('div', { className: 'field' },
      el('label', { for: 'hs-passcode' }, 'Passcode'),
      // The hint sits above the field so a phone keyboard never covers it.
      el('p', { id: 'hs-passcode-hint', className: 'hsa-hint' }, 'Enter the 6-digit grown-up passcode.'),
      input,
    ),
    problem,
    submit,
    el('button', { className: 'btn btn-ghost btn-body', type: 'button', onClick: () => ctx.go('/child') }, icon('arrowLeft', 16), 'Back to child space'),
  );
  input.addEventListener('input', () => { if (input.value.length === 6 && !busy) form.requestSubmit(); });
  root.appendChild(form);
  input.focus();
}

/** Wrap a grown-up page: it mounts only after the server says the passcode was entered. */
export function adultOnly(handler) {
  return (root, ctx) => {
    let disposed = false;
    let inner = null;
    const open = () => {
      if (disposed) return;
      clear(root);
      inner = handler(root, ctx);
    };
    const check = async () => {
      clear(root);
      root.appendChild(loadingState('One moment…'));
      try {
        const status = await xapi(ctx)('/api/admin/status');
        if (disposed) return;
        clear(root);
        if (status.unlocked) {
          unlockedUntil = Date.now() + KNOWN_FOR_MS;
          await countWaiting(ctx);
          if (disposed || showAlertsFirst(ctx, status)) return;
          ctx.go(window.location.hash); // draw the page again, now with the grown-up step bar
        } else {
          unlockedUntil = 0;
          passcodeScreen(root, ctx, () => { if (!disposed) ctx.go(window.location.hash); });
        }
      } catch (err) {
        if (disposed || err.status === 401) return; // 401: the demo-code dialog is already open
        clear(root);
        root.appendChild(errorState(err.detail || 'Could not check the passcode right now.', check));
      }
    };
    if (adultUnlocked()) open(); else check();
    return () => { disposed = true; if (typeof inner === 'function') inner(); };
  };
}

/** For app.js: grown-up routes get the passcode in front of them, others are untouched. */
export const guardRoute = (route, handler) => (isAdultRoute(route) ? adultOnly(handler) : handler);

/** A 403 from an admin call means the two hours are over: back to the passcode. */
function relock(ctx, err) {
  if (!err || err.status !== 403) return false;
  unlockedUntil = 0;
  ctx.go(window.location.hash);
  return true;
}

// ---- reviews ---------------------------------------------------------------------------

const MOTION_LABEL = { poses: 'Gesture pictures', rig: 'Moving arms and legs', still: 'Still picture' };
const POSE_LABEL = { idle: 'standing', wave: 'wave', point_left: 'point left', point_right: 'point right', think: 'think', cheer: 'cheer', talk: 'talk' };

function motionChoices(guide) {
  const out = [];
  if (guide.poses && guide.poses.idle) out.push('poses');
  if (guide.rig && Array.isArray(guide.rig.parts) && guide.rig.parts.length === 4) out.push('rig');
  out.push('still');
  return out;
}

/** A small stage where the guide shows how it would move, so the choice is seen, not guessed. */
function motionPreview(guide, way, onCleanup) {
  const stage = el('div', { className: 'hsa-preview', role: 'img', 'aria-label': `${guide.name}: ${MOTION_LABEL[way]}` });
  const clock = createClock();
  const puppet = createPuppet({ ...guide, motion: way }, clock);
  puppet.state.size = 0.8;
  stage.appendChild(puppet.node);
  const measure = () => puppet.setLayer(stage.clientWidth, stage.clientHeight);
  const observer = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(measure) : null;
  if (observer) observer.observe(stage);
  requestAnimationFrame(measure);
  let reduced = false;
  try { reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches; } catch {}
  const motion = reduced ? 'none' : 'full';
  puppet.setMotion(motion);
  const play = async () => {
    const token = puppet.begin();
    await puppet.whenSized();
    const spot = { x: 0.5, y: 0.94 };
    puppet.place(spot);
    const steps = [
      () => puppet.wave(motion),
      () => puppet.pointAt([0.02, 0.05, 0.1, 0.2], motion), () => puppet.wait(900),
      () => puppet.pointAt([0.88, 0.05, 0.1, 0.2], motion), () => puppet.wait(900),
      () => puppet.think(motion), () => puppet.wait(900),
      () => puppet.relax(motion),
      () => puppet.cheer(motion), () => puppet.wait(700),
      () => puppet.relax(motion),
    ];
    for (const step of steps) {
      if (!puppet.isCurrent(token) || !(await step())) return;
    }
  };
  onCleanup(() => { if (observer) observer.disconnect(); puppet.destroy(); clock.stop(); });
  return { stage, play };
}

function guideCard(guide, ctx, reload, onCleanup) {
  const api = xapi(ctx);
  const choices = motionChoices(guide);
  let way = choices.includes(guide.motion) ? guide.motion : choices[0];
  let busy = false;
  const generated = guide.asset_status === 'generated';
  const previewSlot = el('div');
  let dropPreview = null;
  let replay = () => {};
  const showPreview = () => {
    if (dropPreview) dropPreview();
    clear(previewSlot);
    const stops = [];
    const made = motionPreview(guide, way, (fn) => stops.push(fn));
    dropPreview = () => stops.forEach((fn) => fn());
    replay = made.play;
    previewSlot.appendChild(made.stage);
    made.play();
  };
  onCleanup(() => { if (dropPreview) dropPreview(); });

  const act = async (verb) => {
    if (busy) return;
    busy = true;
    try {
      await api(`/api/admin/characters/${encodeURIComponent(guide.id)}/${verb}`, { method: 'POST', body: verb === 'approve' ? { motion: way } : {} });
      ctx.showToast(verb === 'approve' ? `${guide.name} can now help your child.` : `${guide.name} was declined.`);
      reload();
    } catch (err) {
      busy = false;
      if (!relock(ctx, err)) ctx.showToast(err.detail || 'That did not work. Please try again.');
    }
  };

  const poses = guide.poses ? Object.entries(guide.poses).filter(([, pose]) => pose && pose.url) : [];
  const card = el('article', { className: 'card hsa-card' },
    el('div', { className: 'hsa-row' },
      el('div', { className: 'card-title', style: { marginRight: 'auto' } }, guide.name),
      el('span', { className: generated ? 'tag tag-accent-2' : 'tag tag-accent' }, generated ? 'Drawn by Google AI from the drawing' : "The child's own drawing"),
    ),
    el('div', { className: 'hsa-pair' },
      el('figure', null, el('img', { src: guide.doodle_url, alt: `${guide.name}: the child's drawing` }), el('figcaption', null, "Your child's drawing")),
      el('figure', null, el('img', { src: guide.avatar_url, alt: `${guide.name}: the guide` }), el('figcaption', null, generated ? 'The cartoon guide' : 'The guide (same drawing)')),
    ),
    el('dl', { className: 'hsa-facts' },
      el('dt', null, 'Kind'), el('dd', null, guide.species),
      el('dt', null, 'Manner'), el('dd', null, guide.personality),
      el('dt', null, 'Says'), el('dd', null, `“${guide.catchphrase}”`),
    ),
    poses.length
      ? el('div', null,
          el('p', { className: 'hsa-small', style: { marginBottom: '6px' } }, 'Gesture pictures Google AI drew for this guide'),
          el('div', { className: 'hsa-poses' }, poses.map(([name, pose]) =>
            el('figure', null, el('img', { src: pose.url, alt: `${guide.name}: ${POSE_LABEL[name] || name}`, loading: 'lazy' }), el('figcaption', null, POSE_LABEL[name] || name)))),
        )
      : null,
    el('div', { className: 'field' },
      el('label', null, 'How should it move?'),
      el('div', { className: 'seg', role: 'radiogroup', 'aria-label': 'How the guide moves' },
        choices.map((choice) =>
          el('label', { className: 'seg-opt' },
            el('input', { type: 'radio', name: `hsa-way-${guide.id}`, checked: choice === way, onChange: () => { way = choice; showPreview(); } }),
            MOTION_LABEL[choice],
          )),
      ),
      choices.length === 2 && choices[0] === 'poses'
        ? el('p', { className: 'hsa-small', style: { marginTop: '6px' } }, 'Moving arms and legs is offered only when the figure is simple enough to take apart cleanly. This one was not.')
        : null,
    ),
    previewSlot,
    el('div', { className: 'hsa-row' },
      el('button', { className: 'btn btn-primary btn-body', type: 'button', onClick: () => act('approve') }, icon('check', 17), 'Approve for my child'),
      el('button', { className: 'btn btn-secondary btn-body', type: 'button', onClick: () => replay() }, icon('play', 15), 'Show again'),
      el('button', { className: 'btn btn-danger-ghost btn-body', type: 'button', style: { marginLeft: 'auto' }, onClick: () => act('decline') }, 'Decline'),
    ),
  );
  showPreview();
  return card;
}

function reviewedRow(guide, ctx, reload) {
  const api = xapi(ctx);
  const approved = guide.review === 'approved';
  const flip = async () => {
    try {
      await api(`/api/admin/characters/${encodeURIComponent(guide.id)}/${approved ? 'decline' : 'approve'}`, { method: 'POST', body: {} });
      reload();
    } catch (err) {
      if (!relock(ctx, err)) ctx.showToast(err.detail || 'That did not work. Please try again.');
    }
  };
  return el('div', { className: 'hsa-done' },
    el('img', { src: guide.avatar_url, alt: '' }),
    el('strong', null, guide.name),
    el('span', { className: approved ? 'tag tag-accent-2' : 'tag tag-neutral' }, approved ? 'Approved' : 'Declined'),
    approved ? el('span', { className: 'hsa-small' }, MOTION_LABEL[guide.motion] || '') : null,
    guide.asset_status === 'demo'
      ? el('span', { className: 'hsa-small', style: { marginLeft: 'auto' } }, 'Sample guide')
      : el('button', { className: 'btn btn-ghost btn-body', type: 'button', style: { marginLeft: 'auto' }, onClick: flip }, approved ? 'Take away' : 'Approve after all'),
  );
}

function requestCard(request, scan, ctx, reload, onCleanup) {
  const api = xapi(ctx);
  const objects = scan ? scan.objects || [] : [];
  const go = (path) => {
    ctx.state.requestScans = { ...(ctx.state.requestScans || {}), [request.scan_id]: true };
    ctx.go(path);
  };
  let next = null;
  if (request.status === 'approved') {
    next = el('span', { className: 'tag tag-accent-2' }, `Sent to your child as “${request.lesson_title}”`);
  } else if (request.status === 'declined') {
    next = el('span', { className: 'tag tag-neutral' }, 'Declined');
  } else if (!request.scan_id) {
    next = el('p', { className: 'hsa-small' }, 'Mock mode keeps the photo only. Connect the real server to turn it into a lesson.');
  } else if (request.draft_lesson_id) {
    next = el('button', { className: 'btn btn-primary btn-body', type: 'button', onClick: () => go(`/parent/review?lesson_id=${encodeURIComponent(request.draft_lesson_id)}`) }, 'Review and publish', icon('arrowRight', 16));
  } else if (request.scan_status === 'confirmed') {
    next = el('button', { className: 'btn btn-primary btn-body', type: 'button', onClick: () => go(`/parent/skill?scan_id=${encodeURIComponent(request.scan_id)}`) }, 'Write the introduction', icon('arrowRight', 16));
  } else {
    next = el('button', { className: 'btn btn-primary btn-body', type: 'button', onClick: () => go(`/parent/scan?scan_id=${encodeURIComponent(request.scan_id)}`) }, 'Check what was found', icon('arrowRight', 16));
  }
  const decline = async () => {
    try {
      await api(`/api/admin/requests/${encodeURIComponent(request.id)}/decline`, { method: 'POST', body: {} });
      reload();
    } catch (err) {
      if (!relock(ctx, err)) ctx.showToast(err.detail || 'That did not work. Please try again.');
    }
  };
  return el('article', { className: 'card hsa-card' },
    el('div', { className: 'hsa-row' },
      el('div', { className: 'card-title', style: { marginRight: 'auto' } }, 'A photo from your child'),
      el('span', { className: 'hsa-small' }, formatDateTime(request.created_at)),
    ),
    photoWithBoxes({
      src: request.photo_url,
      alt: "The photo your child sent",
      boxes: objects.filter((o) => Array.isArray(o.bbox)).map((o) => ({ bbox: o.bbox, label: o.label, variant: o.confirmed ? undefined : 'unchecked' })),
      small: true,
      onCleanup,
    }),
    request.note ? el('p', { style: { margin: 0, fontSize: '16px' } }, el('strong', null, 'Your child asks: '), request.note) : null,
    request.status === 'pending' && request.scan_id
      ? (objects.length
          ? el('div', null,
              el('p', { className: 'hsa-small', style: { marginBottom: '6px' } },
                scan.status === 'confirmed' ? 'You confirmed these things:' : `Google AI thinks it sees ${objects.length} thing${objects.length === 1 ? '' : 's'}. Nothing is shown to your child until you have checked them:`),
              el('div', { className: 'hsa-row', style: { gap: '6px' } }, objects.map((o) => el('span', { className: 'tag tag-accent' }, o.label))),
            )
          : el('p', { className: 'hsa-small' }, 'Nothing was recognised in this photo (sample mode never recognises photos). You can add what you see by hand.'))
      : null,
    el('div', { className: 'hsa-row' },
      next,
      request.status === 'pending'
        ? el('button', { className: 'btn btn-danger-ghost btn-body', type: 'button', style: { marginLeft: 'auto' }, onClick: decline }, 'Decline')
        : null,
    ),
  );
}

const CONCERN_TEXT = {
  'hurting themselves': 'It may be about hurting themselves.',
  'hurting someone': 'It may be about hurting someone.',
  'being hurt by someone': 'It may be about someone hurting or frightening them.',
  'being in danger': 'It may mean they were in danger at that moment.',
  'something worrying': 'It may be something that worries them.',
};

/** Something a child said to their guide that a grown-up should read. Not a judgement of
    the child: only their own words, when they said them, and what to do next. */
function alertCard(alert, ctx, reload) {
  const api = xapi(ctx);
  let busy = false;
  const button = el('button', {
    className: 'btn btn-primary btn-body', type: 'button', style: { alignSelf: 'flex-start' },
    onClick: async () => {
      if (busy) return;
      busy = true;
      button.disabled = true;
      try {
        await api(`/api/admin/alerts/${encodeURIComponent(alert.id)}/seen`, { method: 'POST' });
        reload();
      } catch (err) {
        if (relock(ctx, err)) return;
        busy = false;
        button.disabled = false;
        ctx.showToast(err.detail || 'Could not save that. Please try again.');
      }
    },
  }, icon('check', 16), 'I have read this');
  return el('article', { className: 'card hsa-alert' },
    el('div', { className: 'card-kicker' },
      `Said to ${alert.guide_name} · ${formatDateTime(alert.created_at)}${alert.lesson_title ? ` · during “${alert.lesson_title}”` : ''}`),
    el('blockquote', null, `“${alert.words}”`),
    el('p', null, `Your child typed or said this to their guide. ${CONCERN_TEXT[alert.concern] || CONCERN_TEXT['something worrying']} The guide answered: “Please tell a grown-up you trust now.”`),
    el('p', null, 'Talk with your child calmly, today. If you think they are in danger right now, call your local emergency number.'),
    el('p', { className: 'hsa-small' }, 'HomeSteps only matched their words; it has not assessed your child and cannot contact anyone. When you mark this as read, the words are erased from HomeSteps.'),
    button,
  );
}

export function mountAdultInbox(root, ctx) {
  ensureStyles('hsa-styles', STYLES);
  const api = xapi(ctx);
  let disposed = false;
  let cleanups = [];
  const tidy = () => { cleanups.forEach((fn) => { try { fn(); } catch {} }); cleanups = []; };

  const load = async () => {
    tidy();
    clear(root);
    root.appendChild(loadingState('Looking for things to review…'));
    try {
      const [guides, requests, alerts] = await Promise.all([
        api('/api/admin/characters'), api('/api/admin/requests'), api('/api/admin/alerts').catch(() => []),
      ]);
      const scans = {};
      await Promise.all(requests.filter((r) => r.scan_id && r.status === 'pending').map(async (r) => {
        try { scans[r.scan_id] = await api(`/api/home/scans/${encodeURIComponent(r.scan_id)}`); } catch {}
      }));
      if (disposed) return;
      waiting = countOf(guides, requests, alerts);
      toldAboutAlerts = true; // they are looking at the list now
      paintDot();
      render(guides, requests, scans, alerts);
    } catch (err) {
      if (disposed || relock(ctx, err)) return;
      clear(root);
      root.appendChild(errorState(err.detail || 'Could not load the reviews.', load));
    }
  };

  const render = (guides, requests, scans, alerts) => {
    clear(root);
    const unread = alerts.filter((a) => !a.seen);
    const read = alerts.filter((a) => a.seen);
    const onCleanup = (fn) => cleanups.push(fn);
    const newGuides = guides.filter((g) => g.review === 'pending');
    const oldGuides = guides.filter((g) => g.review !== 'pending');
    const openRequests = requests.filter((r) => r.status === 'pending');
    const closedRequests = requests.filter((r) => r.status !== 'pending');

    root.appendChild(el('section', { className: 'hs-section' },
      el('div', { className: 'hs-page-head' },
        el('div', { className: 'hs-page-head-copy' },
          el('div', { className: 'card-kicker' }, 'Parent Space'),
          el('h1', { style: { marginTop: '6px' } }, 'Waiting for you'),
          el('p', { style: { margin: 0, fontSize: '16px' } },
            'Your child sees a new guide, or anything about a photo they sent, only after you have looked at it here. Lessons are reviewed and published in the Review step, as before.'),
        ),
      ),
      unread.length
        ? el('div', { className: 'hs-section', style: { gap: 'var(--space-3)' } },
            el('div', { className: 'card-kicker' }, `Something your child said (${unread.length})`),
            unread.map((alert) => alertCard(alert, ctx, load)),
          )
        : null,
      unread.length === 0 && newGuides.length === 0 && openRequests.length === 0
        ? emptyState({ title: 'Nothing is waiting', body: 'New guides your child makes and photos they send in will appear here for you to check.' })
        : null,
      newGuides.length
        ? el('div', { className: 'hs-section', style: { gap: 'var(--space-3)' } },
            el('div', { className: 'card-kicker' }, `New guides (${newGuides.length})`),
            el('div', { className: 'hsa-grid' }, newGuides.map((guide) => guideCard(guide, ctx, load, onCleanup))),
          )
        : null,
      openRequests.length
        ? el('div', { className: 'hs-section', style: { gap: 'var(--space-3)' } },
            el('div', { className: 'card-kicker' }, `Photos from your child (${openRequests.length})`),
            el('div', { className: 'hsa-grid' }, openRequests.map((request) => requestCard(request, scans[request.scan_id], ctx, load, onCleanup))),
          )
        : null,
      oldGuides.length || closedRequests.length || read.length
        ? el('div', { className: 'hs-section', style: { gap: 'var(--space-2)' } },
            el('div', { className: 'card-kicker' }, 'Already decided'),
            read.map((alert) =>
              el('div', { className: 'hsa-done' },
                el('strong', null, `Something your child said to ${alert.guide_name}`),
                el('span', { className: 'tag tag-neutral' }, 'Read · words erased'),
                el('span', { className: 'hsa-small', style: { marginLeft: 'auto' } }, formatDateTime(alert.created_at)),
              )),
            oldGuides.map((guide) => reviewedRow(guide, ctx, load)),
            closedRequests.map((request) =>
              el('div', { className: 'hsa-done' },
                el('img', { src: request.photo_url, alt: '' }),
                el('strong', null, request.lesson_title || 'Photo from your child'),
                el('span', { className: request.status === 'approved' ? 'tag tag-accent-2' : 'tag tag-neutral' }, request.status === 'approved' ? 'Published as a lesson' : 'Declined'),
                el('span', { className: 'hsa-small', style: { marginLeft: 'auto' } }, formatDateTime(request.created_at)),
              )),
          )
        : null,
    ));
  };

  load();
  return () => { disposed = true; tidy(); };
}

// ---- settings --------------------------------------------------------------------------

function switchInput(checked, onChange, labelledBy) {
  const input = el('input', { type: 'checkbox', className: 'hsa-switch', switch: '', checked, 'aria-labelledby': labelledBy, onChange: () => onChange(input.checked) });
  if (!('switch' in HTMLInputElement.prototype)) {
    input.setAttribute('role', 'switch');
    input.classList.add('is-drawn');
  }
  return input;
}

export function mountAdultSettings(root, ctx) {
  ensureStyles('hsa-styles', STYLES);
  const api = xapi(ctx);
  let disposed = false;

  const load = async () => {
    clear(root);
    root.appendChild(loadingState('Loading settings…'));
    try {
      const [status, settings] = await Promise.all([api('/api/admin/status'), api('/api/admin/settings')]);
      if (disposed) return;
      render(status, settings);
    } catch (err) {
      if (disposed || relock(ctx, err)) return;
      clear(root);
      root.appendChild(errorState(err.detail || 'Could not load settings.', load));
    }
  };

  const render = (status, settings) => {
    clear(root);
    const current = codeInput('hsa-current', 'hsa-code-hint');
    const fresh = codeInput('hsa-new', 'hsa-code-hint');
    const again = codeInput('hsa-again', 'hsa-code-hint');
    const note = el('div', { className: 'hs-callout hs-callout-error', role: 'alert', hidden: true });
    const say = (text) => { note.textContent = text; note.hidden = !text; };
    const save = el('button', { className: 'btn btn-primary btn-body', type: 'submit', style: { alignSelf: 'flex-start' } }, icon('lock', 16), 'Change passcode');

    const form = el('form', {
      className: 'hsa-form', novalidate: true,
      onSubmit: async (event) => {
        event.preventDefault();
        say('');
        if (![current, fresh, again].every((field) => /^\d{6}$/.test(field.value))) { say('Each passcode is exactly 6 digits.'); return; }
        if (fresh.value !== again.value) { say('The two new passcodes are not the same.'); again.focus(); return; }
        if (fresh.value === current.value) { say('The new passcode is the same as the current one.'); fresh.focus(); return; }
        save.disabled = true;
        try {
          await api('/api/admin/passcode', { method: 'POST', body: { current: current.value, new: fresh.value }, skipGate: true });
          ctx.showToast('Passcode changed.');
          load();
        } catch (err) {
          save.disabled = false;
          if (err.status === 403) { relock(ctx, err); return; }
          say(err.detail || 'Could not change the passcode.');
          current.value = '';
          current.focus();
        }
      },
    },
      el('p', { id: 'hsa-code-hint', className: 'hsa-hint' }, 'A passcode is 6 digits. Pick one your child does not know.'),
      el('div', { className: 'field' }, el('label', { for: 'hsa-current' }, 'Current passcode'), current),
      el('div', { className: 'field' }, el('label', { for: 'hsa-new' }, 'New passcode'), fresh),
      el('div', { className: 'field' }, el('label', { for: 'hsa-again' }, 'New passcode again'), again),
      note,
      save,
    );

    const talkNote = el('p', { className: 'hsa-small' });
    const describeTalk = (on) => {
      talkNote.textContent = on
        ? 'On: during practice your child can ask their guide a question by typing, tapping or speaking. Answers are short and checked by the same safety rules as lessons. What your child says or types is not kept, with one exception: if their words suggest they may be hurt or in danger, the guide tells them to find a grown-up and those words are kept in Reviews until you have read them.'
        : 'Off: the talk button is hidden for your child.';
    };
    describeTalk(settings.talk_enabled);
    const talkSwitch = switchInput(settings.talk_enabled, async (on) => {
      try {
        const saved = await api('/api/admin/settings', { method: 'PATCH', body: { talk_enabled: on } });
        describeTalk(saved.talk_enabled);
      } catch (err) {
        talkSwitch.checked = !on;
        if (!relock(ctx, err)) ctx.showToast(err.detail || 'Could not save that setting.');
      }
    }, 'hsa-talk-label');

    root.appendChild(el('section', { className: 'hs-section' },
      el('div', { className: 'hs-page-head' },
        el('div', { className: 'hs-page-head-copy' },
          el('div', { className: 'card-kicker' }, 'Parent Space'),
          el('h1', { style: { marginTop: '6px' } }, 'Settings'),
          el('p', { style: { margin: 0, fontSize: '16px' } }, 'Choices only a grown-up makes. They apply to everyone using HomeSteps here.'),
        ),
        el('button', {
          className: 'btn btn-secondary btn-body', type: 'button',
          onClick: async () => { await lock(ctx); ctx.go('/child'); },
        }, icon('lock', 16), 'Lock and go to child space'),
      ),
      el('div', { className: 'hs-split' },
        el('div', { className: 'card hs-split-main', style: { padding: 'var(--space-6)' } },
          el('div', { className: 'card-title' }, 'Protection passcode'),
          status.default_passcode
            ? el('div', { className: 'hs-callout hs-callout-warm' },
                el('div', { className: 'hs-callout-title' }, icon('alert', 18), 'Still the starting passcode'),
                el('div', null, 'The grown-up pages open with six zeros until you change it. Change it now so your child cannot guess it.'),
              )
            : el('p', { className: 'hsa-small' }, 'The passcode opens the grown-up pages on this and every device for two hours at a time.'),
          form,
        ),
        el('div', { className: 'card hs-split-side', style: { padding: 'var(--space-6)' } },
          el('div', { className: 'card-title' }, 'Talking with the guide'),
          el('div', { className: 'hsa-switch-row' },
            el('span', { id: 'hsa-talk-label', style: { fontWeight: '600', fontSize: '16px' } }, 'My child may talk with their guide'),
            talkSwitch,
          ),
          talkNote,
        ),
      ),
    ));
  };

  load();
  return () => { disposed = true; };
}

// ---- child settings (kept on this device) ----------------------------------------------

const PREFS_KEY = 'hs-child-prefs';

export function childPrefs() {
  try {
    return { motion: 'lesson', voice: true, ...JSON.parse(localStorage.getItem(PREFS_KEY) || '{}') };
  } catch {
    return { motion: 'lesson', voice: true };
  }
}

export function mountChildSettings(root, ctx) {
  ensureStyles('hsa-styles', STYLES);
  const prefs = childPrefs();
  const keep = () => { try { localStorage.setItem(PREFS_KEY, JSON.stringify(prefs)); } catch {} };
  const motions = [
    ['lesson', 'As the lesson says'],
    ['calm', 'Calm'],
    ['still', 'Still'],
  ];
  const motionNote = el('p', { className: 'hsa-small' });
  const describe = () => {
    motionNote.textContent = {
      lesson: 'Your guide moves the way a grown-up chose for each lesson.',
      calm: 'Your guide always moves slowly and gently.',
      still: 'Your guide does not move. It just stands where it should be.',
    }[prefs.motion];
  };
  describe();

  root.appendChild(el('section', { className: 'hs-section', style: { maxWidth: '720px' } },
    el('div', { className: 'hs-page-head' },
      el('div', { className: 'hs-page-head-copy' },
        el('h1', { style: { fontSize: 'clamp(32px, 4.5vw, 44px)', margin: 0 } }, 'My settings'),
        el('p', { style: { fontSize: '18px', margin: '6px 0 0' } }, 'Choose what feels good. You can change it any time.'),
      ),
      el('button', { className: 'btn btn-secondary btn-child btn-body', type: 'button', onClick: () => ctx.go('/child') }, icon('arrowLeft', 20), 'Back'),
    ),
    el('div', { className: 'card', style: { padding: 'var(--space-6)', gap: 'var(--space-3)' } },
      el('div', { className: 'card-title' }, 'How my guide moves'),
      el('div', { className: 'seg', role: 'radiogroup', 'aria-label': 'How my guide moves' },
        motions.map(([value, label]) =>
          el('label', { className: 'seg-opt', style: { padding: '14px 20px', fontSize: '17px' } },
            el('input', { type: 'radio', name: 'hs-child-motion', checked: prefs.motion === value, onChange: () => { prefs.motion = value; keep(); describe(); } }),
            label,
          )),
      ),
      motionNote,
    ),
    el('div', { className: 'card', style: { padding: 'var(--space-6)', gap: 'var(--space-3)' } },
      el('div', { className: 'card-title' }, 'When I talk with my guide'),
      el('div', { className: 'hsa-switch-row' },
        el('span', { id: 'hs-voice-label', style: { fontWeight: '600', fontSize: '18px' } }, 'My guide answers out loud'),
        switchInput(prefs.voice, (on) => { prefs.voice = on; keep(); }, 'hs-voice-label'),
      ),
      el('p', { className: 'hsa-small' }, 'When this is off, the answer is only written.'),
    ),
  ));
  return () => {};
}

// ---- helpers for the child and plan pages ------------------------------------------------

/** A tag for a guide that is not ready to use yet, or null when it is. */
export function waitingBadge(guide) {
  return isReady(guide) ? null : { text: 'Waiting for a grown-up', cls: 'tag tag-neutral' };
}

/** Shown to the child right after they made a guide that an adult has not seen yet. */
export function waitingGuidePanel(guide, ctx, lessonId) {
  return el('div', { style: { display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' } },
    el('div', { style: { fontFamily: 'var(--font-heading)', fontSize: '22px' } }, `${guide.name} is saved!`),
    el('img', { src: guide.doodle_url, alt: 'My drawing', style: { width: '100%', maxHeight: '220px', objectFit: 'contain', borderRadius: 'var(--radius-md)', background: '#fff' } }),
    el('div', { className: 'hs-callout hs-callout-sage', style: { fontSize: '16px' } },
      el('div', { className: 'hs-callout-title' }, icon('clock', 18), 'Now a grown-up has a look'),
      el('div', null, `Ask a grown-up to open Admin and say yes. Then ${guide.name} can help you practise.`),
    ),
    el('button', {
      className: 'btn btn-primary btn-child', type: 'button',
      onClick: () => ctx.go(lessonId ? `/child?lesson_id=${encodeURIComponent(lessonId)}` : '/child'),
    }, 'Back to my lessons', icon('arrowRight', 20)),
  );
}

/** "tour" when this scan is a photo a child sent in (the plan step then writes an
    introduction to the things in it), otherwise "skill". */
export async function lessonKindFor(ctx, scanId) {
  if (ctx.state.requestScans && ctx.state.requestScans[scanId]) return 'tour';
  try {
    const requests = await xapi(ctx)('/api/admin/requests');
    return requests.some((r) => r.scan_id === scanId) ? 'tour' : 'skill';
  } catch {
    return 'skill';
  }
}

export const TOUR_GOAL = 'Get to know this place';

export function tourNotice() {
  return el('div', { className: 'hs-callout hs-callout-warm' },
    el('div', { className: 'hs-callout-title' }, icon('camera', 18), 'This photo came from your child'),
    el('div', null, 'The draft will introduce the things you confirmed, one per step: what each is and what it is for. You review every line before your child sees it.'),
  );
}
