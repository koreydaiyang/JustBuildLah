/* HomeSteps: "What do you want your child to learn here?" (Developer B, self-contained).

   The plan page asks the grown-up for their aim in their own words, and the lesson is
   drafted from exactly that: a skill to practise, or a rule that keeps the child away
   from something (a stove, a kettle). When the photos do not show what the aim is about,
   the server says which thing is missing, and missingPanel asks for new photos instead
   of leaving the grown-up with an error. */

import { el, icon } from './components.js';
import { ensureStyles } from './guide.js';

export const AIM_MAX = 300;
const KEY = 'hs-lesson-aim';

const STYLES = `
.hsm-aim {
  width: 100%; height: auto; min-block-size: 3lh; max-block-size: 8lh; resize: vertical;
  field-sizing: content; /* grows with the sentence where the browser can; a fixed three lines elsewhere */
  font-size: 18px; line-height: 1.4; font-weight: 600; padding: 12px 16px;
}
.hsm-hint { margin: 0 0 6px; font-size: 14px; color: var(--color-neutral-700); }
.hsm-count { font-size: 12.5px; color: var(--color-neutral-700); align-self: flex-end; font-variant-numeric: tabular-nums; }
.hsm-row { display: flex; flex-wrap: wrap; gap: var(--space-2); align-items: center; }
.hsm-row > span { font-size: 12.5px; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: var(--color-neutral-700); }
.hsm-row .btn { font-size: 13px; text-align: left; }
.hsm-missing { display: flex; flex-direction: column; gap: var(--space-3); }
.hsm-missing ul { margin: 0; padding-left: 20px; }
.hsm-missing li { font-weight: 700; }
`;

// Rules a grown-up may want. They only work when a photo shows the thing they are about.
const KEEP_SAFE = [
  'My child should not go near the stove or touch anything on it',
  'My child should not touch the kettle',
];

/** An aim the grown-up had typed before being sent to upload new photos. Read once. */
export function takeAim() {
  try {
    const kept = sessionStorage.getItem(KEY) || '';
    sessionStorage.removeItem(KEY);
    return kept.slice(0, AIM_MAX);
  } catch {
    return '';
  }
}

function keepAim(text) {
  try { sessionStorage.setItem(KEY, String(text || '').slice(0, AIM_MAX)); } catch {}
}

/** The aim field for the plan page. `presets` are the page's own skill examples. */
export function aimField({ value, disabled, presets = [], fixed = false, onInput, onPick }) {
  ensureStyles('hsm-styles', STYLES);
  const count = el('span', { className: 'hsm-count', 'aria-hidden': 'true' }, `${value.length} / ${AIM_MAX}`);
  const area = el('textarea', {
    id: 'hs-goal-input', className: 'input input-light hsm-aim', rows: '3', maxlength: String(AIM_MAX),
    'aria-describedby': 'hs-goal-hint', disabled, readOnly: fixed,
    placeholder: 'e.g. I want my child to know not to go near the stove',
    onInput: (event) => { count.textContent = `${event.target.value.length} / ${AIM_MAX}`; onInput(event.target.value); },
  });
  area.value = value;
  const chips = (label, list) => el('div', { className: 'hsm-row' },
    el('span', null, label),
    list.map((text) => el('button', { className: 'btn btn-secondary btn-body', type: 'button', disabled, onClick: () => onPick(text) }, text)),
  );
  return el('div', { className: 'field' },
    el('label', { for: 'hs-goal-input', style: { fontSize: '17px', fontWeight: '700' } }, 'What do you want your child to learn here?'),
    // Above the field, so it is read before typing and a phone keyboard never hides it.
    el('p', { id: 'hs-goal-hint', className: 'hsm-hint' },
      fixed
        ? 'This photo came from your child, so the lesson introduces what is in it.'
        : 'Say it in your own words: a skill to practise, or a rule that keeps them safe. The lesson is drafted from exactly this, using only what your photos show.'),
    area,
    fixed ? null : count,
    fixed ? null : chips('A skill', presets),
    fixed ? null : chips('A keep-safe rule', KEEP_SAFE),
  );
}

/** Shown when the server answers that the photos do not show what the aim is about. */
export function missingPanel({ missing, aim, scanId, go }) {
  ensureStyles('hsm-styles', STYLES);
  const leave = (path) => { keepAim(aim); go(path); };
  return el('div', { className: 'hs-callout hs-callout-warm hsm-missing', role: 'alert' },
    el('div', { className: 'hs-callout-title' }, icon('camera', 18), 'This was not found in your photos'),
    el('div', null, 'A lesson can only use things that were found in your photos and confirmed by you. Not found:'),
    el('ul', null, missing.map((thing) => el('li', null, thing))),
    el('div', null, 'If no photo shows it, take one that does and upload again. If a photo does show it and it was missed, mark it yourself. What you wrote here is kept.'),
    el('div', { style: { display: 'flex', flexWrap: 'wrap', gap: 'var(--space-2)' } },
      el('button', { className: 'btn btn-primary btn-body', type: 'button', onClick: () => leave('/parent/scan') },
        icon('camera', 16), 'Upload photos again'),
      scanId
        ? el('button', {
            className: 'btn btn-secondary btn-body', type: 'button',
            onClick: () => leave(`/parent/scan?scan_id=${encodeURIComponent(scanId)}`),
          }, 'It is in a photo: mark it myself')
        : null,
    ),
  );
}
