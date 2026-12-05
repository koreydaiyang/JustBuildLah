/* HomeSteps: "What is in my photo?" for the child (Developer B, self-contained).

   The child takes or picks a photo of a place at home and sends it in. They get nothing
   back about it straight away: a grown-up sees the photo first, with what Google AI
   found in it, checks that, and publishes an introduction. Only then does it come back
   to the child, as one of their lessons. */

import { clear, el, errorState, icon, loadingState } from './components.js';
import { xapi } from './extra-api.js';
import { ensureStyles } from './guide.js';

const STYLES = `
.hsq-card { display: flex; flex-direction: row; flex-wrap: wrap; align-items: center; gap: var(--space-4); padding: var(--space-4) var(--space-6); max-width: 820px; }
.hsq-card-mark { width: 56px; height: 56px; border-radius: 50%; display: grid; place-items: center; flex: none; background: var(--color-accent-2-100); color: var(--color-accent-2-800); }
.hsq-list { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 250px), 1fr)); gap: var(--space-3); }
.hsq-item { padding: var(--space-3); gap: var(--space-2); }
.hsq-item img { width: 100%; aspect-ratio: 4 / 3; object-fit: cover; border-radius: var(--radius-md); background: var(--color-neutral-200); }
.hsq-preview { width: 100%; max-height: 360px; object-fit: contain; border-radius: var(--radius-lg); background: var(--color-neutral-100); }
`;

const ALLOWED = ['image/jpeg', 'image/png', 'image/webp'];

/** A card for the child's home page that leads to the photo page and says how many
    photos are still with a grown-up. */
export function askPhotoCard(ctx) {
  ensureStyles('hsq-styles', STYLES);
  const line = el('span', { style: { fontSize: '17px', color: 'var(--color-neutral-800)' } }, 'Take a photo of a place at home and ask what is in it.');
  const card = el('div', { className: 'card hsq-card' },
    el('span', { className: 'hsq-card-mark', 'aria-hidden': 'true' }, icon('camera', 28)),
    el('div', { style: { flex: '1', minWidth: '220px', display: 'flex', flexDirection: 'column', gap: '4px' } },
      el('span', { style: { fontFamily: 'var(--font-heading)', fontSize: '24px', lineHeight: '1.15' } }, 'What is in my photo?'),
      line,
    ),
    el('button', { className: 'btn btn-secondary btn-child btn-body', type: 'button', onClick: () => ctx.go('/child/ask') }, icon('camera', 20), 'My photos'),
  );
  xapi(ctx)('/api/requests').then((requests) => {
    const waiting = requests.filter((r) => r.status === 'pending').length;
    if (waiting) line.textContent = `${waiting} photo${waiting === 1 ? ' is' : 's are'} with a grown-up now. You can send another one.`;
  }).catch(() => {});
  return card;
}

export function mountChildAsk(root, ctx) {
  ensureStyles('hsq-styles', STYLES);
  const api = xapi(ctx);
  let disposed = false;
  let file = null;
  let previewUrl = null;
  let note = '';
  let busy = false;
  let problem = '';
  let justSent = false;
  let requests = null; // null while loading
  let listError = '';

  const dropPreview = () => { if (previewUrl) { URL.revokeObjectURL(previewUrl); previewUrl = null; } };

  const loadList = async () => {
    try {
      requests = await api('/api/requests');
      listError = '';
    } catch (err) {
      requests = [];
      listError = err.detail || 'Could not load your photos.';
    }
    if (!disposed) render();
  };

  const choose = (picked) => {
    if (!picked) return;
    if (!ALLOWED.includes(picked.type)) { problem = 'Please choose a JPEG, PNG or WebP photo.'; render(); return; }
    dropPreview();
    file = picked;
    previewUrl = URL.createObjectURL(picked);
    problem = '';
    justSent = false;
    render();
  };

  const send = async () => {
    if (busy || !file) return;
    busy = true;
    problem = '';
    render();
    try {
      const body = new FormData();
      body.append('photo', file, file.name || 'photo.jpg');
      if (note.trim()) body.append('note', note.trim());
      await api('/api/requests', { method: 'POST', body });
      if (disposed) return;
      dropPreview();
      file = null;
      note = '';
      justSent = true;
      busy = false;
      await loadList();
    } catch (err) {
      if (disposed) return;
      busy = false;
      problem = err.detail || 'Could not send the photo right now. Please try again.';
      render();
    }
  };

  const picker = (asButton) => {
    const input = el('input', {
      type: 'file', accept: ALLOWED.join(','), capture: 'environment', className: asButton ? 'sr-only' : null,
      onChange: (event) => { choose(event.target.files?.[0]); event.target.value = ''; },
    });
    return input;
  };

  const render = () => {
    clear(root);
    const sendArea = file
      ? el('div', { className: 'hs-split-main' },
          el('img', { className: 'hsq-preview', src: previewUrl, alt: 'The photo I chose' }),
          el('div', { className: 'field' },
            el('label', { for: 'hsq-note', style: { fontSize: '16px' } }, 'What do you want to know? (you can leave this empty)'),
            el('input', {
              id: 'hsq-note', className: 'input input-light', type: 'text', maxlength: '120', value: note, disabled: busy,
              placeholder: 'e.g. What is in my kitchen?', style: { fontSize: '18px', minHeight: '54px' },
              onInput: (event) => { note = event.target.value; },
            }),
          ),
          el('div', { style: { display: 'flex', flexWrap: 'wrap', gap: 'var(--space-3)' } },
            el('button', { className: 'btn btn-primary btn-child', type: 'button', disabled: busy, onClick: send },
              icon('upload', 22), busy ? 'Sending…' : 'Send to a grown-up'),
            el('label', { className: 'btn btn-secondary btn-child btn-body', style: { position: 'relative' } }, icon('camera', 20), 'Choose another', picker(true)),
          ),
        )
      : el('div', { className: 'hs-split-main' },
          el('label', { className: 'hs-dropzone', style: { aspectRatio: 'auto', minHeight: '260px', maxWidth: '760px' } },
            picker(false),
            el('span', { className: 'hs-drop-circle' }, icon('camera', 34)),
            el('span', { style: { fontFamily: 'var(--font-heading)', fontSize: '26px' } }, 'Take or choose a photo'),
            el('span', { className: 'text-muted', style: { fontSize: '16px', maxWidth: '380px' } }, 'A photo of a place or of things at home. No people and no faces, please.'),
          ),
        );

    const list = requests === null
      ? loadingState('Looking for your photos…')
      : requests.length === 0
        ? el('p', { style: { fontSize: '17px', margin: 0 } }, 'You have not sent a photo yet.')
        : el('div', { className: 'hsq-list' }, requests.map((request) => {
            const ready = request.status === 'approved' && request.lesson_id;
            return el('div', { className: 'card hsq-item' },
              el('img', { src: request.photo_url, alt: 'A photo I sent', loading: 'lazy' }),
              el('span', { className: ready ? 'tag tag-accent-2' : 'tag tag-neutral', style: { alignSelf: 'flex-start' } }, ready ? 'Ready!' : 'With a grown-up'),
              request.note ? el('span', { style: { fontSize: '15px' } }, `“${request.note}”`) : null,
              ready
                ? el('button', {
                    className: 'btn btn-primary btn-body', type: 'button',
                    onClick: () => ctx.go(`/child?lesson_id=${encodeURIComponent(request.lesson_id)}`),
                  }, `Open “${request.lesson_title}”`, icon('arrowRight', 16))
                : el('span', { style: { fontSize: '15px', color: 'var(--color-neutral-700)' } }, 'A grown-up will look at it first.'),
            );
          }));

    root.appendChild(el('section', { className: 'hs-section' },
      el('div', { className: 'hs-page-head' },
        el('div', { className: 'hs-page-head-copy' },
          el('h1', { style: { fontSize: 'clamp(34px, 4.5vw, 48px)', margin: 0 } }, 'What is in my photo?'),
          el('p', { style: { fontSize: '19px', margin: '8px 0 0' } }, 'Send a photo. A grown-up looks at it first. Then it comes back to you as a lesson.'),
        ),
        el('button', { className: 'btn btn-secondary btn-child btn-body', type: 'button', onClick: () => ctx.go('/child') }, icon('arrowLeft', 20), 'Back'),
      ),
      justSent
        ? el('div', { className: 'hs-callout hs-callout-sage', role: 'status', style: { fontSize: '18px', maxWidth: '720px' } },
            el('div', { className: 'hs-callout-title' }, icon('check', 18), 'Sent!'),
            el('div', null, 'A grown-up will look at your photo. When they say yes, a new lesson appears in your lessons.'),
          )
        : null,
      problem ? errorState(problem) : null,
      el('div', { className: 'hs-split' }, sendArea),
      el('div', { style: { display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' } },
        el('div', { className: 'card-kicker' }, 'My photos'),
        listError ? errorState(listError, loadList) : list,
      ),
    ));
  };

  render();
  loadList();
  return () => { disposed = true; dropPreview(); };
}
