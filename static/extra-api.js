/* HomeSteps: API access for the features added after contract v2.0 (Developer B).

   xapi(ctx) is ctx.api for the real backend. In local mock mode (?mock=1 on localhost)
   the teammate's mock does not know these endpoints, so they are emulated here, in the
   browser, with the same shapes: the adult passcode, the talk setting, guide reviews,
   photos a child sends in, and a talk turn. Nothing in the emulation calls any AI. */

import { ApiError } from './api.js';

const KEY = 'homesteps-mock-extra-v1';
const DEFAULT_PASSCODE = '000000';

function load() {
  try {
    return { passcode: DEFAULT_PASSCODE, unlocked: false, talk_enabled: true, reviews: {}, requests: [], ...JSON.parse(sessionStorage.getItem(KEY) || '{}') };
  } catch {
    return { passcode: DEFAULT_PASSCODE, unlocked: false, talk_enabled: true, reviews: {}, requests: [] };
  }
}

function save(db) {
  try { sessionStorage.setItem(KEY, JSON.stringify(db)); } catch {}
}

const fileToDataUrl = (file) => new Promise((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(String(reader.result));
  reader.onerror = () => reject(new ApiError(422, 'That photo could not be read.'));
  reader.readAsDataURL(file);
});

const childView = (request) => ({
  id: request.id, photo_url: request.photo_url, note: request.note, status: request.status,
  lesson_id: null, lesson_title: null, created_at: request.created_at,
});

async function mock(ctx, path, options) {
  const method = (options.method || 'GET').toUpperCase();
  const body = options.body;
  const db = load();
  const inside = () => { if (!db.unlocked) throw new ApiError(403, 'Enter the grown-up passcode first.'); };
  const guides = async () => (await ctx.api('/api/characters')).map((c) => ({ motion: 'still', ...c, review: db.reviews[c.id] || c.review || 'approved' }));
  let m;

  if (path === '/api/app/settings') return { talk_enabled: db.talk_enabled, attention: false };
  if (path === '/api/admin/status') return { unlocked: db.unlocked, default_passcode: db.unlocked ? db.passcode === DEFAULT_PASSCODE : null, alerts: db.unlocked ? 0 : null };
  if (path === '/api/admin/alerts') { inside(); return []; } // the mock never judges what a child says
  if (path === '/api/admin/unlock') {
    if (String(body.passcode).trim() !== db.passcode) throw new ApiError(401, 'That passcode is not right.');
    db.unlocked = true; save(db);
    return { unlocked: true, default_passcode: db.passcode === DEFAULT_PASSCODE, alerts: 0 };
  }
  if (path === '/api/admin/lock') { db.unlocked = false; save(db); return { unlocked: false, default_passcode: null }; }
  if (path === '/api/admin/passcode') {
    inside();
    if (String(body.current).trim() !== db.passcode) throw new ApiError(401, 'That passcode is not right.');
    if (!/^\d{6}$/.test(String(body.new).trim())) throw new ApiError(422, 'The passcode must be exactly 6 digits.');
    db.passcode = String(body.new).trim(); save(db);
    return { ok: true };
  }
  if (path === '/api/admin/settings') {
    inside();
    if (method === 'PATCH') { db.talk_enabled = Boolean(body.talk_enabled); save(db); }
    return { talk_enabled: db.talk_enabled };
  }
  if (path === '/api/admin/characters') { inside(); return guides(); }
  if ((m = path.match(/^\/api\/admin\/characters\/([^/]+)\/(approve|decline)$/))) {
    inside();
    db.reviews[m[1]] = m[2] === 'approve' ? 'approved' : 'declined'; save(db);
    const found = (await guides()).find((c) => c.id === m[1]);
    if (!found) throw new ApiError(404, 'Guide not found.');
    return found;
  }
  if (path === '/api/requests' && method === 'POST') {
    const photo = body.get('photo');
    const request = {
      id: `req_mock_${Date.now().toString(36)}`, photo_url: await fileToDataUrl(photo),
      note: String(body.get('note') || '').trim().slice(0, 120), status: 'pending', created_at: new Date().toISOString(),
    };
    db.requests.unshift(request);
    db.requests = db.requests.slice(0, 4); // data URLs are large; keep the mock small
    save(db);
    return childView(request);
  }
  if (path === '/api/requests') return db.requests.filter((r) => r.status !== 'declined').map(childView);
  if (path === '/api/admin/requests') {
    inside();
    return db.requests.map((r) => ({ ...childView(r), scan_id: null, objects_found: 0, scan_status: 'draft', draft_lesson_id: null }));
  }
  if ((m = path.match(/^\/api\/admin\/requests\/([^/]+)\/decline$/))) {
    inside();
    const request = db.requests.find((r) => r.id === m[1]);
    if (!request) throw new ApiError(404, 'Not found.');
    request.status = 'declined'; save(db);
    return { ...childView(request), scan_id: null, objects_found: 0, scan_status: 'draft', draft_lesson_id: null };
  }
  if (path === '/api/talk') {
    if (!db.talk_enabled) throw new ApiError(403, 'Talking with the guide is turned off by a grown-up.');
    return {
      heard: String(body.get('text') || ''), reply: 'I can talk with you when the real HomeSteps server is connected.',
      gesture: 'idle', target: null, audio_url: null, source: 'browser',
    };
  }
  return ctx.api(path, options);
}

export function xapi(ctx) {
  return ctx.isMock ? (path, options = {}) => mock(ctx, path, options) : ctx.api;
}

/** True for a guide a child may use. Guides from before reviews existed, and the local
    mock's, carry no `review` field and count as ready. */
export const isReady = (guide) => Boolean(guide) && (guide.review === undefined || guide.review === 'approved');
