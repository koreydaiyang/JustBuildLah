/* HomeSteps shared UI primitives — safe DOM builders (no innerHTML with dynamic data),
   Lucide inline SVG icons (stroke-width 2.75), and accurate object-fit:contain photo+bbox viewer. */

const SVG_NS = 'http://www.w3.org/2000/svg';

/**
 * Safe DOM element builder. Text children are always created via Text nodes.
 */
export function el(tag, attrs = null, ...children) {
  const node = document.createElement(tag);
  if (attrs) {
    for (const [key, val] of Object.entries(attrs)) {
      if (val === undefined || val === null || val === false) continue;
      if (key === 'className') {
        node.className = val;
      } else if (key === 'style' && typeof val === 'object') {
        Object.assign(node.style, val);
      } else if (key === 'dataset' && typeof val === 'object') {
        for (const [dk, dv] of Object.entries(val)) {
          if (dv !== undefined && dv !== null) node.dataset[dk] = String(dv);
        }
      } else if (key.startsWith('on') && typeof val === 'function') {
        node.addEventListener(key.slice(2).toLowerCase(), val);
      } else if (key === 'checked' || key === 'disabled' || key === 'selected' || key === 'multiple' || key === 'required') {
        node[key] = Boolean(val);
      } else if (key === 'value') {
        node.value = String(val);
      } else {
        node.setAttribute(key, val === true ? '' : String(val));
      }
    }
  }
  const appendChild = (child) => {
    if (child === null || child === undefined || child === false) return;
    if (Array.isArray(child)) {
      child.forEach(appendChild);
    } else if (child instanceof Node) {
      node.appendChild(child);
    } else {
      node.appendChild(document.createTextNode(String(child)));
    }
  };
  children.forEach(appendChild);
  return node;
}

const ICONS = {
  home: [
    ['path', { d: 'M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8' }],
    ['path', { d: 'M3 10a2 2 0 0 1 .709-1.528l7-5.999a2 2 0 0 1 2.582 0l7 5.999A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z' }],
  ],
  camera: [
    ['path', { d: 'M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3z' }],
    ['circle', { cx: '12', cy: '13', r: '3' }],
  ],
  shield: [
    ['path', { d: 'M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z' }],
    ['path', { d: 'm9 12 2 2 4-4' }],
  ],
  check: [['path', { d: 'M20 6 9 17l-5-5' }]],
  plus: [['path', { d: 'M5 12h14' }], ['path', { d: 'M12 5v14' }]],
  trash: [
    ['path', { d: 'M3 6h18' }],
    ['path', { d: 'M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6' }],
    ['path', { d: 'M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2' }],
  ],
  sparkles: [
    ['path', { d: 'M9.937 15.5A2 2 0 0 0 8.5 14.063l-6.135-1.582a.5.5 0 0 1 0-.962L8.5 9.936A2 2 0 0 0 9.937 8.5l1.582-6.135a.5.5 0 0 1 .963 0L14.063 8.5A2 2 0 0 0 15.5 9.937l6.135 1.581a.5.5 0 0 1 0 .964L15.5 14.063a2 2 0 0 0-1.437 1.437l-1.582 6.135a.5.5 0 0 1-.963 0z' }],
  ],
  arrowRight: [['path', { d: 'M5 12h14' }], ['path', { d: 'm12 5 7 7-7 7' }]],
  arrowLeft: [['path', { d: 'M19 12H5' }], ['path', { d: 'm12 19-7-7 7-7' }]],
  pencil: [
    ['path', { d: 'M12 20h9' }],
    ['path', { d: 'M16.376 3.622a1 1 0 0 1 3.002 3.002L7.368 18.635a2 2 0 0 1-.855.506l-2.872.838a.5.5 0 0 1-.62-.62l.838-2.872a2 2 0 0 1 .506-.854z' }],
  ],
  volume: [
    ['path', { d: 'M11 4.702a.705.705 0 0 0-1.203-.498L6.413 7.587A1.4 1.4 0 0 1 5.416 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.416a1.4 1.4 0 0 1 .997.413l3.383 3.384A.705.705 0 0 0 11 19.298z' }],
    ['path', { d: 'M16 9a5 5 0 0 1 0 6' }],
  ],
  volumeHigh: [
    ['path', { d: 'M11 4.702a.705.705 0 0 0-1.203-.498L6.413 7.587A1.4 1.4 0 0 1 5.416 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.416a1.4 1.4 0 0 1 .997.413l3.383 3.384A.705.705 0 0 0 11 19.298z' }],
    ['path', { d: 'M16 9a5 5 0 0 1 0 6' }],
    ['path', { d: 'M19.364 18.364a9 9 0 0 0 0-12.728' }],
  ],
  lightbulb: [
    ['path', { d: 'M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5' }],
    ['path', { d: 'M9 18h6' }],
    ['path', { d: 'M10 22h4' }],
  ],
  pause: [
    ['rect', { x: '14', y: '4', width: '4', height: '16', rx: '1' }],
    ['rect', { x: '6', y: '4', width: '4', height: '16', rx: '1' }],
  ],
  play: [['polygon', { points: '6 3 20 12 6 21 6 3' }]],
  user: [
    ['circle', { cx: '12', cy: '8', r: '5' }],
    ['path', { d: 'M20 21a8 8 0 0 0-16 0' }],
  ],
  undo: [
    ['path', { d: 'M3 7v6h6' }],
    ['path', { d: 'M21 17a9 9 0 0 0-9-9 9 9 0 0 0-6 2.3L3 13' }],
  ],
  rotateCcw: [
    ['path', { d: 'M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8' }],
    ['path', { d: 'M3 3v5h5' }],
  ],
  eraser: [
    ['path', { d: 'm7 21-4.3-4.3c-1-1-1-2.5 0-3.4l9.6-9.6c1-1 2.5-1 3.4 0l5.6 5.6c1 1 1 2.5 0 3.4L13 21' }],
    ['path', { d: 'M22 21H7' }],
    ['path', { d: 'm5 11 9 9' }],
  ],
  upload: [
    ['path', { d: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4' }],
    ['polyline', { points: '17 8 12 3 7 8' }],
    ['line', { x1: '12', y1: '3', x2: '12', y2: '15' }],
  ],
  clock: [
    ['circle', { cx: '12', cy: '12', r: '10' }],
    ['polyline', { points: '12 6 12 12 16 14' }],
  ],
  book: [
    ['path', { d: 'M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H19a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1H6.5a1 1 0 0 1 0-5H20' }],
  ],
  lock: [
    ['rect', { width: '18', height: '11', x: '3', y: '11', rx: '2', ry: '2' }],
    ['path', { d: 'M7 11V7a5 5 0 0 1 10 0v4' }],
  ],
  alert: [
    ['circle', { cx: '12', cy: '12', r: '10' }],
    ['line', { x1: '12', y1: '8', x2: '12', y2: '12' }],
    ['line', { x1: '12', y1: '16', x2: '12.01', y2: '16' }],
  ],
  eye: [
    ['path', { d: 'M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0' }],
    ['circle', { cx: '12', cy: '12', r: '3' }],
  ],
  x: [
    ['path', { d: 'M18 6 6 18' }],
    ['path', { d: 'm6 6 12 12' }],
  ],
};

export function icon(name, size = 18) {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('width', String(size));
  svg.setAttribute('height', String(size));
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', '2.75');
  svg.setAttribute('stroke-linecap', 'round');
  svg.setAttribute('stroke-linejoin', 'round');
  svg.setAttribute('aria-hidden', 'true');
  for (const [shape, attrs] of (ICONS[name] || [])) {
    const s = document.createElementNS(SVG_NS, shape);
    for (const [k, v] of Object.entries(attrs)) s.setAttribute(k, v);
    svg.appendChild(s);
  }
  return svg;
}

/**
 * Renders a real photo using object-fit:contain and computes the exact rendered
 * content rect so normalized [x, y, w, h] (0..1) bounding boxes align accurately
 * regardless of container vs image aspect ratio.
 */
export function photoWithBoxes({
  src,
  alt = 'Home space photo',
  boxes = [],
  badgeText = '',
  small = false,
  onCleanup = null,
}) {
  const stage = el('div', { className: small ? 'hs-photo-stage hs-photo-stage--sm' : 'hs-photo-stage' });
  const img = el('img', { className: 'hs-photo-img', src, alt });
  const layer = el('div', { className: 'hs-bbox-layer' });

  const renderBoxes = () => {
    layer.textContent = '';
    for (const b of boxes) {
      if (!Array.isArray(b.bbox) || b.bbox.length !== 4) continue;
      const [x, y, w, h] = b.bbox;
      if (w <= 0 || h <= 0 || x < 0 || y < 0 || x + w > 1.01 || y + h > 1.01) continue;
      const cls = [
        'hs-bbox',
        b.variant === 'secondary' ? 'hs-bbox--secondary' : '',
        b.variant === 'unchecked' ? 'hs-bbox--unchecked' : '',
        b.variant === 'practice' ? 'hs-bbox--practice' : '',
      ].filter(Boolean).join(' ');
      const boxEl = el('div', {
        className: cls,
        style: {
          left: `${x * 100}%`,
          top: `${y * 100}%`,
          width: `${w * 100}%`,
          height: `${h * 100}%`,
        },
      });
      if (b.label) {
        boxEl.appendChild(el('span', { className: 'hs-bbox-chip' }, b.label));
      }
      layer.appendChild(boxEl);
    }
  };

  const syncLayerRect = () => {
    const cw = stage.clientWidth;
    const ch = stage.clientHeight;
    const nw = img.naturalWidth || 0;
    const nh = img.naturalHeight || 0;
    if (!cw || !ch || !nw || !nh) return;
    const scale = Math.min(cw / nw, ch / nh);
    const rw = nw * scale;
    const rh = nh * scale;
    const left = (cw - rw) / 2;
    const top = (ch - rh) / 2;
    layer.style.left = `${left}px`;
    layer.style.top = `${top}px`;
    layer.style.width = `${rw}px`;
    layer.style.height = `${rh}px`;
  };

  img.addEventListener('load', syncLayerRect);
  stage.appendChild(img);
  stage.appendChild(layer);
  if (badgeText) {
    stage.appendChild(el('span', { className: 'hs-photo-badge' }, badgeText));
  }
  renderBoxes();

  if (typeof ResizeObserver !== 'undefined') {
    const ro = new ResizeObserver(syncLayerRect);
    ro.observe(stage);
    if (typeof onCleanup === 'function') onCleanup(() => ro.disconnect());
  }
  requestAnimationFrame(syncLayerRect);

  return stage;
}

export function loadingState(message = 'Loading…') {
  return el('div', { className: 'hs-loading', role: 'status', 'aria-live': 'polite' },
    el('span', { className: 'hs-spinner', 'aria-hidden': 'true' }),
    el('span', null, message),
  );
}

export function errorState(message, onRetry = null, retryLabel = 'Try again') {
  return el('div', { className: 'hs-callout hs-callout-error', role: 'alert' },
    el('div', { className: 'hs-callout-title' }, icon('alert', 18), 'Something went wrong'),
    el('div', null, message),
    onRetry
      ? el('div', { style: { marginTop: '6px' } },
          el('button', { className: 'btn btn-secondary btn-body', type: 'button', onClick: onRetry }, retryLabel),
        )
      : null,
  );
}

export function emptyState({ title, body, actionLabel = null, onAction = null }) {
  return el('div', { className: 'card', style: { padding: 'var(--space-6)', alignItems: 'flex-start', maxWidth: '640px' } },
    el('div', { className: 'card-title', style: { fontSize: '24px' } }, title),
    el('p', { className: 'card-body' }, body),
    actionLabel && onAction
      ? el('button', { className: 'btn btn-primary btn-lg', type: 'button', onClick: onAction }, actionLabel)
      : null,
  );
}

export function assetStatusLabel(status) {
  if (status === 'generated') return { text: 'Generated guide', cls: 'tag tag-accent-2' };
  if (status === 'original_doodle') return { text: 'Original drawing', cls: 'tag tag-accent' };
  return { text: 'Sample guide', cls: 'tag tag-neutral' };
}

export function formatDateTime(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString([], { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
}

export function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}
