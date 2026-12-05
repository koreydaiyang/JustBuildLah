/* HomeSteps application shell, hash router, shared Organic header,
   mode switching, and central Demo Access Gate modal. */

import { api, checkHealth, isMockMode, setUnauthorizedHandler, unlockDemo } from './api.js';
import { clear, el, icon } from './components.js';
import { mountHome } from './pages/home.js';
import {
  mountParentHistory,
  mountParentLibrary,
  mountParentReview,
  mountParentScan,
  mountParentSkill,
} from './pages/parent.js';
import { mountChildCharacter, mountChildLanding } from './pages/child.js';
import { mountTrain } from './pages/train.js';
import {
  accountMenu,
  adultNavItems,
  adultUnlocked,
  guardRoute,
  leaveAdult,
  mountAdultInbox,
  mountAdultSettings,
  mountChildSettings,
} from './adult.js';
import { mountChildAsk } from './ask.js';

const appRoot = document.getElementById('app');

const sharedState = {
  lastLessonId: null,
  lastScanId: null,
  lastCharacterId: null,
  health: null,
};

let activeCleanup = null;
let toastTimer = null;
let unlockModalOpen = false;

function parseHash() {
  const raw = window.location.hash.replace(/^#/, '') || '/';
  const qIndex = raw.indexOf('?');
  const route = qIndex >= 0 ? (raw.slice(0, qIndex) || '/') : raw;
  const params = new URLSearchParams(qIndex >= 0 ? raw.slice(qIndex + 1) : '');
  return { route, params };
}

function go(path) {
  const target = path.startsWith('#') ? path : `#${path.startsWith('/') ? path : '/' + path}`;
  if (window.location.hash === target) {
    renderRoute();
  } else {
    window.location.hash = target;
  }
}

function showToast(message) {
  let toast = document.getElementById('hs-toast');
  if (!toast) {
    toast = el('div', { id: 'hs-toast', className: 'hs-toast', role: 'status', 'aria-live': 'polite' });
    document.body.appendChild(toast);
  }
  toast.textContent = message;
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    if (toast) toast.hidden = true;
  }, 3600);
}

function openUnlockModal(initialMessage = '', { reloadOnUnlock = true } = {}) {
  if (unlockModalOpen) return;
  unlockModalOpen = true;

  let codeVal = '';
  let busy = false;
  const errorBox = el('div', { className: 'hs-callout hs-callout-error', hidden: !initialMessage }, initialMessage);
  const input = el('input', {
    className: 'input input-light',
    type: 'password',
    autocomplete: 'off',
    placeholder: 'Enter demo access code',
    onInput: (e) => { codeVal = e.target.value; },
  });
  const submitBtn = el('button', { className: 'btn btn-primary', type: 'submit' }, icon('lock', 16), 'Unlock');

  const close = () => {
    unlockModalOpen = false;
    backdrop.remove();
  };

  const form = el('form', {
    style: { display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' },
    onSubmit: async (e) => {
      e.preventDefault();
      if (busy) return;
      if (!codeVal.trim()) {
        errorBox.textContent = 'Please enter the demo access code.';
        errorBox.hidden = false;
        return;
      }
      busy = true;
      submitBtn.disabled = true;
      errorBox.hidden = true;
      try {
        await unlockDemo(codeVal.trim());
        close();
        if (reloadOnUnlock) {
          showToast('Demo unlocked.');
          renderRoute();
        } else {
          showToast('Demo unlocked — please click again to submit.');
        }
      } catch (err) {
        errorBox.textContent = err.detail || 'That access code was not accepted. Please try again.';
        errorBox.hidden = false;
      } finally {
        busy = false;
        submitBtn.disabled = false;
      }
    },
  },
    el('div', { className: 'field' },
      el('label', null, 'Demo access code'),
      input,
    ),
    errorBox,
    el('div', { className: 'dialog-actions' },
      el('button', { className: 'btn btn-secondary btn-body', type: 'button', onClick: close }, 'Cancel'),
      submitBtn,
    ),
  );

  const backdrop = el('div', { className: 'dialog-backdrop', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Demo access gate' },
    el('div', { className: 'dialog' },
      el('div', { className: 'dialog-title' }, 'Demo access required'),
      el('div', { className: 'dialog-body' },
        'This HomeSteps demo protects stored media and AI actions with an access code. Enter the shared demo code to unlock.',
      ),
      form,
    ),
  );

  document.body.appendChild(backdrop);
  input.focus();
}

setUnauthorizedHandler((err, meta) => {
  const isSafeGet = !meta || meta.method === 'GET';
  openUnlockModal(err.detail || 'Session locked or expired. Please enter the demo access code.', {
    reloadOnUnlock: isSafeGet,
  });
});

function buildModeBanner() {
  if (isMockMode()) {
    return el('div', { className: 'hs-mode-banner', role: 'status' },
      el('span', { className: 'tag tag-accent' }, 'Local mock mode'),
      el('span', null, 'Running against local mock API (?mock=1) with bundled synthetic fixtures. No live AI calls are made.'),
    );
  }
  if (sharedState.health && sharedState.health.demo_mode) {
    return el('div', { className: 'hs-mode-banner hs-mode-banner--sample', role: 'status' },
      el('span', { className: 'tag tag-accent-2' }, 'Sample demo mode'),
      el('span', null, 'Connected to real backend in no-key sample mode (DEMO_MODE=1).'),
    );
  }
  return null;
}

function buildStepNav(route, params) {
  const isParent = route.startsWith('/parent');
  const isChild = route.startsWith('/child') || route.startsWith('/train');
  if (!isParent && !isChild) return null;
  if (isParent && !adultUnlocked()) return null; // no grown-up steps until the passcode is in

  const lessonId = params.get('lesson_id') || sharedState.lastLessonId;
  const scanId = params.get('scan_id') || sharedState.lastScanId;
  const charId = params.get('character_id') || sharedState.lastCharacterId;

  const items = isParent
    ? [
        { n: 1, label: 'Lessons', active: route === '/parent', disabled: false, to: '/parent' },
        { n: 2, label: 'Scan', active: route === '/parent/scan', disabled: false, to: '/parent/scan' },
        { n: 3, label: 'Plan', active: route === '/parent/skill', disabled: !scanId, to: scanId ? `/parent/skill?scan_id=${encodeURIComponent(scanId)}` : '/parent/scan' },
        { n: 4, label: 'Review', active: route === '/parent/review', disabled: !lessonId, to: lessonId ? `/parent/review?lesson_id=${encodeURIComponent(lessonId)}` : '/parent' },
        { n: 5, label: 'History', active: route === '/parent/history', disabled: false, to: lessonId ? `/parent/history?lesson_id=${encodeURIComponent(lessonId)}` : '/parent/history' },
        ...adultNavItems(route),
      ]
    : [
        { n: 1, label: 'Lessons & Guide', active: route === '/child', disabled: false, to: lessonId ? `/child?lesson_id=${encodeURIComponent(lessonId)}` : '/child' },
        { n: 2, label: 'Make guide', active: route === '/child/character', disabled: false, to: lessonId ? `/child/character?lesson_id=${encodeURIComponent(lessonId)}` : '/child/character' },
        { n: 3, label: 'Practice', active: route === '/train', disabled: !(lessonId && charId), to: (lessonId && charId) ? `/train?lesson_id=${encodeURIComponent(lessonId)}&character_id=${encodeURIComponent(charId)}` : '/child' },
        { n: 4, label: 'My photos', active: route === '/child/ask', disabled: false, to: '/child/ask' },
      ];

  return el('nav', { className: 'hs-step-nav', 'aria-label': isParent ? 'Parent steps' : 'Child steps' },
    items.map((item) =>
      el('button', {
        className: `hs-step-pill${item.active ? ' is-active' : ''}`,
        type: 'button',
        disabled: item.disabled,
        'aria-current': item.active ? 'page' : null,
        onClick: () => go(item.to),
      },
        el('span', { className: 'hs-step-dot' }, item.n),
        item.label,
      ),
    ),
  );
}

function buildHeader(route, params) {
  return el('header', { className: 'hs-header' },
    el('button', {
      className: 'hs-brand',
      type: 'button',
      'aria-label': 'HomeSteps Home',
      onClick: () => go('/'),
    },
      el('span', { className: 'hs-brand-mark' }, icon('home', 20)),
      el('span', { className: 'hs-brand-name' }, 'HomeSteps'),
    ),
    buildStepNav(route, params),
    accountMenu({ route, go, api, isMock: isMockMode(), showToast }),
  );
}

const ROUTES = {
  '/': mountHome,
  '/home': mountHome,
  '/parent/inbox': mountAdultInbox,
  '/parent/settings': mountAdultSettings,
  '/child/settings': mountChildSettings,
  '/child/ask': mountChildAsk,
  '/parent': mountParentLibrary,
  '/parent/scan': mountParentScan,
  '/parent/skill': mountParentSkill,
  '/parent/review': mountParentReview,
  '/parent/history': mountParentHistory,
  '/child': mountChildLanding,
  '/child/character': mountChildCharacter,
  '/train': mountTrain,
};

function renderRoute() {
  if (typeof activeCleanup === 'function') {
    try { activeCleanup(); } catch {}
    activeCleanup = null;
  }
  try {
    if (window.speechSynthesis) window.speechSynthesis.cancel();
  } catch {}

  const parsed = parseHash();
  const params = parsed.params;
  const route = parsed.route === '/' ? '/child' : parsed.route; // the app opens in child space
  leaveAdult({ route, go, api, isMock: isMockMode(), showToast });
  if (params.get('lesson_id')) sharedState.lastLessonId = params.get('lesson_id');
  if (params.get('scan_id')) sharedState.lastScanId = params.get('scan_id');
  if (params.get('character_id')) sharedState.lastCharacterId = params.get('character_id');

  clear(appRoot);

  const banner = buildModeBanner();
  if (banner) appRoot.appendChild(banner);
  appRoot.appendChild(buildHeader(route, params));

  const main = el('main', { className: 'hs-main', id: 'hs-main-content' });
  appRoot.appendChild(main);

  const handler = guardRoute(route, ROUTES[route] || mountChildLanding); // grown-up pages sit behind the passcode
  const ctx = {
    route,
    params,
    go,
    api,
    isMock: isMockMode(),
    showToast,
    openUnlockModal,
    state: sharedState,
  };

  const cleanup = handler(main, ctx);
  if (typeof cleanup === 'function') {
    activeCleanup = cleanup;
  }
  window.scrollTo({ top: 0 });
}

window.addEventListener('hashchange', renderRoute);

async function boot() {
  if (!window.location.hash) {
    window.history.replaceState(null, '', `${window.location.pathname}${window.location.search}#/`);
  }
  sharedState.health = await checkHealth();
  renderRoute();
}

boot();
