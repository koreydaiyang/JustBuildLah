/* HomeSteps deterministic local mock API — strictly localhost ?mock=1 only.
   Implements Shared Integration Contract v2.0 endpoints, schemas, and invariants
   using /static/fixtures/sample.json in an isolated namespace. */

import { ApiError } from './api.js';

const STORAGE_KEY = 'homesteps-mock-v2';

const DEFAULT_SETTINGS = {
  reading_level: 'pre_reader',
  language: 'en',
  sensory_mode: 'calm',
  audio_enabled: true,
  support_level: 'full',
  interest: '',
};

const UNSAFE_PATTERN = /\b(microwave|stove|oven|cook|cooking|boil|boiling|steam|steaming|kettle|hot\s+water|fire|flame|lighter|knife|knives|blade|razor|scissors|sharp|medicine|medication|pill|pills|bleach|chemical|detergent|poison|electric|outlet|socket|plug|wire|unsupervised|street|road|cross\s+the\s+road|bus|train|travel)\b/i;

let db = null;
let initPromise = null;
let idSeq = 100;

function nowIso() {
  return new Date().toISOString();
}

function nextId(prefix) {
  idSeq += 1;
  return `${prefix}_mock_${Date.now().toString(36)}_${idSeq}`;
}

function clone(val) {
  return JSON.parse(JSON.stringify(val));
}

function delay(ms = 140) {
  return new Promise((r) => setTimeout(r, ms));
}

function persist() {
  if (!db) return;
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify({
      scans: db.scans,
      lessons: db.lessons,
      characters: db.characters,
      sessions: db.sessions,
    }));
  } catch {
    // Ignore quota errors in local mock persistence.
  }
}

async function ensureDb() {
  if (db) return db;
  if (!initPromise) {
    initPromise = (async () => {
      let fixture = null;
      try {
        const res = await fetch('/static/fixtures/sample.json');
        if (res.ok) fixture = await res.json();
      } catch {
        fixture = null;
      }

      const empty = { scans: {}, lessons: {}, characters: {}, sessions: {} };
      let restored = null;
      try {
        const raw = sessionStorage.getItem(STORAGE_KEY);
        if (raw) restored = JSON.parse(raw);
      } catch {
        restored = null;
      }

      db = restored && restored.scans && restored.lessons && restored.characters && restored.sessions
        ? restored
        : empty;

      if (fixture) {
        if (fixture.scan && !db.scans[fixture.scan.id]) db.scans[fixture.scan.id] = clone(fixture.scan);
        if (fixture.lesson && !db.lessons[fixture.lesson.id]) db.lessons[fixture.lesson.id] = clone(fixture.lesson);
        if (fixture.character && !db.characters[fixture.character.id]) db.characters[fixture.character.id] = clone(fixture.character);
      }
      persist();
      return db;
    })();
  }
  return initPromise;
}

export function resetMockState() {
  db = null;
  initPromise = null;
  try { sessionStorage.removeItem(STORAGE_KEY); } catch {}
}

function fileToDataUrl(file) {
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(typeof reader.result === 'string' ? reader.result : URL.createObjectURL(file));
    reader.onerror = () => resolve(URL.createObjectURL(file));
    reader.readAsDataURL(file);
  });
}

function isValidBbox(box) {
  if (box === null || box === undefined) return true;
  if (!Array.isArray(box) || box.length !== 4) return false;
  const [x, y, w, h] = box;
  if (![x, y, w, h].every((n) => typeof n === 'number' && Number.isFinite(n))) return false;
  return x >= 0 && y >= 0 && w > 0 && h > 0 && x + w <= 1.0001 && y + h <= 1.0001;
}

function buildGroundedSteps(scan, goal, settings) {
  const confirmed = scan.objects.filter((o) => o.confirmed);
  const byPhoto = new Map(scan.photos.map((p) => [p.id, p]));
  const pickPhoto = (obj) => byPhoto.get(obj.photo_id) || scan.photos[0];
  const zh = settings.language === 'zh';

  const lowerGoal = goal.toLowerCase();
  const bag = confirmed.find((o) => /bag|backpack|satchel/i.test(o.label));
  const notebook = confirmed.find((o) => /notebook|book|folder/i.test(o.label));
  const bottle = confirmed.find((o) => /bottle|flask|cup/i.test(o.label));

  const steps = [];

  if (bag && (notebook || bottle) && /bag|pack|school/i.test(lowerGoal)) {
    const bagPhoto = pickPhoto(bag);
    steps.push({
      id: nextId('s'),
      title: zh ? '打开书包' : 'Open the bag',
      instruction: zh ? `打开你的${bag.label}。` : `Open your ${bag.label}.`,
      narration: zh ? `打开你的${bag.label}。` : `Open your ${bag.label}.`,
      hint: zh ? `看看桌上的${bag.label}。` : `Look at the ${bag.label} in the photo.`,
      completion_criteria: zh ? '书包已打开。' : 'The bag is open.',
      object_ids: [bag.id],
      photo_id: bagPhoto.id,
      photo_url: bagPhoto.url,
      adult_required: false,
    });
    if (notebook) {
      const p = pickPhoto(notebook);
      const ids = p.id === bag.photo_id ? [notebook.id, bag.id] : [notebook.id];
      steps.push({
        id: nextId('s'),
        title: zh ? '放入笔记本' : 'Pack the notebook',
        instruction: zh ? `把${notebook.label}放进包里。` : `Put your ${notebook.label} in the bag.`,
        narration: zh ? `把${notebook.label}放进${bag.label}里。` : `Put your ${notebook.label} in the ${bag.label}.`,
        hint: zh ? `找到${notebook.label}。` : `Look for the ${notebook.label}.`,
        completion_criteria: zh ? '笔记本已放入书包。' : 'The notebook is inside the bag.',
        object_ids: ids,
        photo_id: p.id,
        photo_url: p.url,
        adult_required: false,
      });
    }
    if (bottle) {
      const p = pickPhoto(bottle);
      const ids = p.id === bag.photo_id ? [bottle.id, bag.id] : [bottle.id];
      steps.push({
        id: nextId('s'),
        title: zh ? '放入水壶' : 'Pack the bottle',
        instruction: zh ? `把${bottle.label}放进包里。` : `Put your ${bottle.label} in the bag.`,
        narration: zh ? `把${bottle.label}放进${bag.label}里。` : `Put your ${bottle.label} in the ${bag.label}.`,
        hint: zh ? `找到${bottle.label}，确认盖紧。` : `Look for the ${bottle.label} and check the cap is closed.`,
        completion_criteria: zh ? '盖紧的水壶已放入书包。' : 'The closed bottle is inside the bag.',
        object_ids: ids,
        photo_id: p.id,
        photo_url: p.url,
        adult_required: false,
      });
    }
    const extra = confirmed.filter((o) => ![bag.id, notebook?.id, bottle?.id].includes(o.id)).slice(0, 1);
    for (const item of extra) {
      const p = pickPhoto(item);
      const ids = p.id === bag.photo_id ? [item.id, bag.id] : [item.id];
      steps.push({
        id: nextId('s'),
        title: zh ? `放好${item.label}` : `Pack ${item.label}`,
        instruction: zh ? `把${item.label}放进包里。` : `Put your ${item.label} in the bag.`,
        narration: zh ? `把${item.label}放进包里。` : `Put your ${item.label} in the bag.`,
        hint: zh ? `看看照片里的${item.label}。` : `Find the ${item.label} in the photo.`,
        completion_criteria: zh ? `${item.label}已放入包里。` : `The ${item.label} is inside the bag.`,
        object_ids: ids,
        photo_id: p.id,
        photo_url: p.url,
        adult_required: false,
      });
    }
    steps.push({
      id: nextId('s'),
      title: zh ? '拉好拉链并检查' : 'Close and check the bag',
      instruction: zh ? '拉好书包，请大人一起检查。' : 'Close your bag. A grown-up checks it.',
      narration: zh ? '拉好书包。大人会一起检查。' : 'Close your bag. Then a grown-up checks it.',
      hint: zh ? '慢慢拉上书包拉链。' : 'Zip the bag closed slowly.',
      completion_criteria: zh ? '书包已拉好并由大人确认。' : 'The bag is closed and a grown-up has checked.',
      object_ids: [bag.id],
      photo_id: bagPhoto.id,
      photo_url: bagPhoto.url,
      adult_required: true,
    });
    return steps.slice(0, 6);
  }

  // Generic safe grounded draft from any confirmed objects (3–6 steps)
  const items = confirmed.slice(0, 4);
  const first = items[0];
  const firstPhoto = pickPhoto(first);

  steps.push({
    id: nextId('s'),
    title: zh ? `找到${first.label}` : `Find ${first.label}`,
    instruction: zh ? `先找到${first.label}。` : `Find the ${first.label}.`,
    narration: zh ? `我们先一起找到${first.label}。` : `First, look for the ${first.label}.`,
    hint: zh ? `看看照片中的${first.label}。` : `Look at the ${first.label} in the photo.`,
    completion_criteria: zh ? `已找到${first.label}。` : `You can see and reach the ${first.label}.`,
    object_ids: [first.id],
    photo_id: firstPhoto.id,
    photo_url: firstPhoto.url,
    adult_required: false,
  });

  if (items.length >= 2) {
    for (let i = 1; i < items.length; i += 1) {
      const obj = items[i];
      const p = pickPhoto(obj);
      steps.push({
        id: nextId('s'),
        title: zh ? `整理${obj.label}` : `Place ${obj.label}`,
        instruction: zh ? `拿好${obj.label}并放到合适位置。` : `Pick up the ${obj.label} and put it in place.`,
        narration: zh ? `拿好${obj.label}，慢慢放好。` : `Pick up the ${obj.label} and put it in its place.`,
        hint: zh ? `照片里可以看到${obj.label}。` : `Look for the ${obj.label} in the photo.`,
        completion_criteria: zh ? `${obj.label}已放好。` : `The ${obj.label} is in its place.`,
        object_ids: [obj.id],
        photo_id: p.id,
        photo_url: p.url,
        adult_required: false,
      });
    }
  } else {
    steps.push({
      id: nextId('s'),
      title: zh ? `摆放${first.label}` : `Arrange ${first.label}`,
      instruction: zh ? `把${first.label}整理放好。` : `Put the ${first.label} neatly in place.`,
      narration: zh ? `慢慢把${first.label}放好。` : `Place the ${first.label} neatly where it belongs.`,
      hint: zh ? `轻轻放好${first.label}。` : `Take your time placing the ${first.label}.`,
      completion_criteria: zh ? `${first.label}已整理好。` : `The ${first.label} is neatly placed.`,
      object_ids: [first.id],
      photo_id: firstPhoto.id,
      photo_url: firstPhoto.url,
      adult_required: false,
    });
  }

  steps.push({
    id: nextId('s'),
    title: zh ? '与大人一起检查' : 'Check with a grown-up',
    instruction: zh ? '看一看整理好的地方，请大人确认。' : 'Look at your space. A grown-up checks it.',
    narration: zh ? '看看你的桌面，请大人一起检查。' : 'Look at your finished space. A grown-up checks it with you.',
    hint: zh ? '完成后可以叫大人来看一看。' : 'Show a grown-up when you are ready.',
    completion_criteria: zh ? '大人已确认完成。' : 'A grown-up has checked the finished area.',
    object_ids: [first.id],
    photo_id: firstPhoto.id,
    photo_url: firstPhoto.url,
    adult_required: true,
  });

  return steps.slice(0, 6);
}

function isScanUsedByPublishedLesson(scanId) {
  return Object.values(db.lessons).some((l) => l.scan_id === scanId && l.status === 'published');
}

export async function mockApi(rawPath, options = {}) {
  await ensureDb();
  const method = (options.method || 'GET').toUpperCase();
  const url = new URL(rawPath, window.location.origin);
  const path = url.pathname;
  const query = url.searchParams;
  const body = options.body;

  // Health & demo unlock
  if (method === 'GET' && path === '/healthz') {
    return { status: 'ok' };
  }
  if (method === 'GET' && path === '/api/health') {
    return { ok: true, demo_mode: true };
  }
  if (method === 'POST' && path === '/api/demo/unlock') {
    await delay(100);
    if (!body || !String(body.code || '').trim()) {
      throw new ApiError(422, 'Please enter a demo access code.');
    }
    return { ok: true };
  }

  // POST /api/home/scans
  if (method === 'POST' && path === '/api/home/scans') {
    await delay(350);
    if (!(body instanceof FormData)) {
      throw new ApiError(422, 'Scan upload requires multipart form data.');
    }
    const zone = String(body.get('zone') || '').trim();
    if (!zone) throw new ApiError(422, 'Please enter a zone name (e.g. School bag area).');

    const files = body.getAll('photos').filter((f) => f instanceof File || (f && typeof f === 'object' && f.size >= 0));
    if (files.length < 1 || files.length > 5) {
      throw new ApiError(422, 'Please upload between 1 and 5 photos.');
    }

    const scanId = nextId('scan');
    const photos = [];
    let isSampleDesk = false;

    for (let i = 0; i < files.length; i += 1) {
      const f = files[i];
      const pid = `p${i + 1}`;
      if (f.name === 'sample-desk.svg') {
        isSampleDesk = true;
        photos.push({ id: pid, url: '/static/fixtures/desk.svg', label: 'Desk and school bag (sample)' });
      } else {
        const dataUrl = await fileToDataUrl(f);
        photos.push({ id: pid, url: dataUrl, label: i === 0 ? `${zone} (wide)` : `${zone} (close-up ${i})` });
      }
    }

    // Honest local mock: only return preset boxes for the bundled sample desk SVG.
    // For arbitrary user photos, return empty unconfirmed inventory so parent enters real visible objects.
    const objects = isSampleDesk
      ? [
          { id: 'o1', label: 'blue school bag', photo_id: 'p1', bbox: [0.08, 0.15, 0.32, 0.65], confirmed: false },
          { id: 'o2', label: 'yellow notebook', photo_id: 'p1', bbox: [0.48, 0.30, 0.18, 0.32], confirmed: false },
          { id: 'o3', label: 'green water bottle', photo_id: 'p1', bbox: [0.75, 0.20, 0.12, 0.50], confirmed: false },
        ]
      : [];

    const scan = {
      id: scanId,
      zone,
      photos,
      objects,
      status: 'draft',
      created_at: nowIso(),
    };
    db.scans[scanId] = scan;
    persist();
    return clone(scan);
  }

  // GET / PATCH /api/home/scans/{id}
  const scanMatch = path.match(/^\/api\/home\/scans\/([^/]+)$/);
  if (scanMatch) {
    const id = decodeURIComponent(scanMatch[1]);
    const scan = db.scans[id];
    if (!scan) throw new ApiError(404, `Scan "${id}" not found.`);

    if (method === 'GET') {
      return clone(scan);
    }
    if (method === 'PATCH') {
      await delay(140);
      if (isScanUsedByPublishedLesson(id)) {
        throw new ApiError(409, 'This scan is used by a published lesson and cannot be modified.');
      }
      const nextStatus = body?.status;
      if (nextStatus !== 'draft' && nextStatus !== 'confirmed') {
        throw new ApiError(422, 'Scan status must be "draft" or "confirmed".');
      }
      const photoIds = new Set(scan.photos.map((p) => p.id));
      const rawObjects = Array.isArray(body?.objects) ? body.objects : [];
      const seen = new Set();
      const cleaned = [];

      for (const obj of rawObjects) {
        const label = String(obj.label || '').trim();
        if (!label) throw new ApiError(422, 'Every object must have a non-empty label.');
        if (!photoIds.has(obj.photo_id)) {
          throw new ApiError(422, `Object "${label}" references an unknown photo.`);
        }
        const box = obj.bbox ?? null;
        if (!isValidBbox(box)) {
          throw new ApiError(422, `Object "${label}" has invalid normalized bounding box coordinates.`);
        }
        let oid = String(obj.id || '').trim();
        if (!oid || seen.has(oid)) oid = nextId('o');
        seen.add(oid);
        cleaned.push({
          id: oid,
          label,
          photo_id: obj.photo_id,
          bbox: box,
          confirmed: Boolean(obj.confirmed),
        });
      }

      if (nextStatus === 'confirmed') {
        if (cleaned.length === 0) {
          throw new ApiError(422, 'Please add at least one visible object before confirming.');
        }
        if (!cleaned.every((o) => o.confirmed)) {
          throw new ApiError(422, 'Confirm or remove every object before confirming the scan.');
        }
      }

      scan.objects = cleaned;
      scan.status = nextStatus;
      persist();
      return clone(scan);
    }
  }

  // POST / GET /api/lessons
  if (path === '/api/lessons') {
    if (method === 'GET') {
      const statusFilter = query.get('status');
      let list = Object.values(db.lessons);
      if (statusFilter) list = list.filter((l) => l.status === statusFilter);
      list.sort((a, b) => (b.created_at || '').localeCompare(a.created_at || ''));
      return clone(list);
    }
    if (method === 'POST') {
      await delay(380);
      const scanId = body?.scan_id;
      const scan = db.scans[scanId];
      if (!scan) throw new ApiError(404, 'Scan not found.');
      if (scan.status !== 'confirmed' || !scan.objects.some((o) => o.confirmed)) {
        throw new ApiError(409, 'Confirm at least one visible object in the scan before creating a lesson.');
      }
      const goal = String(body?.goal || '').trim();
      if (!goal) throw new ApiError(422, 'Please enter a daily-living goal.');
      if (UNSAFE_PATTERN.test(goal)) {
        throw new ApiError(
          422,
          'HomeSteps MVP only supports low-risk daily living tasks. Heat, sharp tools, medicine, chemicals, electricity, and unsupervised travel are not supported.',
        );
      }

      const settings = { ...DEFAULT_SETTINGS, ...(body?.settings || {}) };
      const steps = buildGroundedSteps(scan, goal, settings);
      const lessonId = nextId('lesson');
      const lesson = {
        id: lessonId,
        scan_id: scan.id,
        title: goal.length > 60 ? goal.slice(0, 60) : goal,
        goal,
        settings,
        status: 'draft',
        steps,
        created_at: nowIso(),
      };
      db.lessons[lessonId] = lesson;
      persist();
      return clone(lesson);
    }
  }

  // POST /api/lessons/{id}/publish
  const publishMatch = path.match(/^\/api\/lessons\/([^/]+)\/publish$/);
  if (publishMatch && method === 'POST') {
    await delay(160);
    const id = decodeURIComponent(publishMatch[1]);
    const lesson = db.lessons[id];
    if (!lesson) throw new ApiError(404, 'Lesson not found.');
    if (lesson.status === 'published') return clone(lesson);
    if (body?.adult_confirmed !== true) {
      throw new ApiError(422, 'Adult review confirmation is required before publishing.');
    }
    if (!Array.isArray(lesson.steps) || lesson.steps.length < 3 || lesson.steps.length > 6) {
      throw new ApiError(422, 'Lesson must have between 3 and 6 steps.');
    }
    lesson.status = 'published';
    persist();
    return clone(lesson);
  }

  // GET / PATCH /api/lessons/{id}
  const lessonMatch = path.match(/^\/api\/lessons\/([^/]+)$/);
  if (lessonMatch) {
    const id = decodeURIComponent(lessonMatch[1]);
    const lesson = db.lessons[id];
    if (!lesson) throw new ApiError(404, `Lesson "${id}" not found.`);

    if (method === 'GET') return clone(lesson);

    if (method === 'PATCH') {
      await delay(150);
      if (lesson.status === 'published') {
        throw new ApiError(409, 'Published lessons cannot be edited. Create a new lesson to make changes.');
      }
      const scan = db.scans[lesson.scan_id];
      if (!scan) throw new ApiError(404, 'Source scan not found.');
      const photoMap = new Map(scan.photos.map((p) => [p.id, p]));
      const confirmedObjMap = new Map(scan.objects.filter((o) => o.confirmed).map((o) => [o.id, o]));

      const title = String(body?.title ?? lesson.title).trim();
      const goal = String(body?.goal ?? lesson.goal).trim();
      if (!title || !goal) throw new ApiError(422, 'Lesson title and goal are required.');
      if (UNSAFE_PATTERN.test(goal) || UNSAFE_PATTERN.test(title)) {
        throw new ApiError(422, 'Unsafe tasks are not supported in HomeSteps MVP.');
      }

      const rawSteps = Array.isArray(body?.steps) ? body.steps : lesson.steps;
      if (rawSteps.length < 3 || rawSteps.length > 6) {
        throw new ApiError(422, 'A lesson must contain between 3 and 6 steps.');
      }

      const updatedSteps = rawSteps.map((st, idx) => {
        const photo = photoMap.get(st.photo_id) || scan.photos[0];
        if (!photo) throw new ApiError(422, `Step ${idx + 1} references an invalid photo.`);
        const objIds = Array.isArray(st.object_ids) ? st.object_ids.filter((oid) => confirmedObjMap.has(oid)) : [];
        const stepText = `${st.title || ''} ${st.instruction || ''} ${st.narration || ''}`;
        if (UNSAFE_PATTERN.test(stepText)) {
          throw new ApiError(422, `Step ${idx + 1} contains unsafe instructions.`);
        }
        const instruction = String(st.instruction || '').trim();
        const criteria = String(st.completion_criteria || '').trim();
        if (!instruction || !criteria) {
          throw new ApiError(422, `Step ${idx + 1} needs both an instruction and completion criteria.`);
        }
        return {
          id: st.id || nextId('s'),
          title: String(st.title || `Step ${idx + 1}`).trim(),
          instruction,
          narration: String(st.narration || instruction).trim(),
          hint: String(st.hint || '').trim() || instruction,
          completion_criteria: criteria,
          object_ids: objIds,
          photo_id: photo.id,
          photo_url: photo.url,
          adult_required: Boolean(st.adult_required),
        };
      });

      lesson.title = title;
      lesson.goal = goal;
      lesson.settings = { ...DEFAULT_SETTINGS, ...(body?.settings || lesson.settings) };
      lesson.steps = updatedSteps;
      persist();
      return clone(lesson);
    }
  }

  // POST / GET /api/characters
  if (path === '/api/characters') {
    if (method === 'GET') {
      const list = Object.values(db.characters);
      list.sort((a, b) => (b.created_at || '').localeCompare(a.created_at || ''));
      return clone(list);
    }
    if (method === 'POST') {
      await delay(420);
      if (!(body instanceof FormData)) {
        throw new ApiError(422, 'Character creation requires multipart form data with a doodle image.');
      }
      const doodle = body.get('doodle');
      if (!doodle || typeof doodle === 'string') {
        throw new ApiError(422, 'Please draw or upload a character doodle first.');
      }
      const name = String(body.get('name') || '').trim() || 'My Guide';
      const dataUrl = await fileToDataUrl(doodle);
      const id = nextId('char');
      const character = {
        id,
        name,
        species: 'hand-drawn guide',
        visual_description: 'Custom drawing uploaded in local mock mode.',
        personality: 'calm and patient',
        catchphrase: 'One step at a time.',
        voice_name: 'Kore',
        doodle_url: dataUrl,
        avatar_url: dataUrl,
        expressions: { happy: null, thinking: null, pointing: null, calm: null },
        loops: { wave: null, talk: null, celebrate: null },
        asset_status: 'original_doodle',
        created_at: nowIso(),
      };
      db.characters[id] = character;
      persist();
      return clone(character);
    }
  }

  const charMatch = path.match(/^\/api\/characters\/([^/]+)$/);
  if (charMatch && method === 'GET') {
    const id = decodeURIComponent(charMatch[1]);
    const ch = db.characters[id];
    if (!ch) throw new ApiError(404, `Character "${id}" not found.`);
    return clone(ch);
  }

  // POST / GET /api/sessions
  if (path === '/api/sessions') {
    if (method === 'GET') {
      const lessonFilter = query.get('lesson_id');
      let list = Object.values(db.sessions);
      if (lessonFilter) list = list.filter((s) => s.lesson_id === lessonFilter);
      list.sort((a, b) => (b.created_at || '').localeCompare(a.created_at || ''));
      return clone(list);
    }
    if (method === 'POST') {
      await delay(120);
      const lesson = db.lessons[body?.lesson_id];
      if (!lesson) throw new ApiError(404, 'Lesson not found.');
      if (lesson.status !== 'published') {
        throw new ApiError(409, 'Only published lessons can be practised.');
      }
      const character = db.characters[body?.character_id];
      if (!character) throw new ApiError(404, 'Selected guide not found.');

      const id = nextId('sess');
      const now = nowIso();
      const session = {
        id,
        lesson_id: lesson.id,
        character_id: character.id,
        current_step_index: 0,
        status: 'active',
        results: [],
        current_hints_used: 0,
        created_at: now,
        updated_at: now,
      };
      db.sessions[id] = session;
      persist();
      return clone(session);
    }
  }

  // POST /api/sessions/{id}/action
  const actionMatch = path.match(/^\/api\/sessions\/([^/]+)\/action$/);
  if (actionMatch && method === 'POST') {
    await delay(100);
    const id = decodeURIComponent(actionMatch[1]);
    const session = db.sessions[id];
    if (!session) throw new ApiError(404, 'Session not found.');
    const lesson = db.lessons[session.lesson_id];
    if (!lesson) throw new ApiError(404, 'Lesson not found.');

    const action = body?.action;
    const stepId = body?.step_id ?? null;
    const adultConfirmed = Boolean(body?.adult_confirmed);

    if (session.status === 'finished') {
      throw new ApiError(409, 'This practice session is already finished.');
    }

    if (action === 'resume') {
      if (session.status !== 'paused') throw new ApiError(409, 'Session is not paused.');
      session.status = 'active';
      session.updated_at = nowIso();
      persist();
      return clone(session);
    }

    if (session.status === 'paused') {
      throw new ApiError(409, 'Session is paused. Resume before continuing.');
    }

    if (action === 'pause') {
      session.status = 'paused';
      session.updated_at = nowIso();
      persist();
      return clone(session);
    }

    const currentStep = lesson.steps[session.current_step_index];
    if (!currentStep) throw new ApiError(409, 'No active step remaining.');
    if (!stepId || stepId !== currentStep.id) {
      throw new ApiError(409, 'This step has already moved on. Refreshing current step.');
    }

    if (action === 'hint') {
      session.current_hints_used += 1;
      session.updated_at = nowIso();
      persist();
      return clone(session);
    }

    if (action === 'skip') {
      if (currentStep.adult_required) {
        throw new ApiError(409, 'Steps that need a grown-up cannot be skipped. You can pause or stop instead.');
      }
      session.results.push({
        step_id: currentStep.id,
        status: 'skipped',
        hints_used: session.current_hints_used,
        adult_confirmed: false,
        completion_source: 'skipped',
        at: nowIso(),
      });
      session.current_hints_used = 0;
      session.current_step_index += 1;
      if (session.current_step_index >= lesson.steps.length) {
        session.status = 'finished';
      }
      session.updated_at = nowIso();
      persist();
      return clone(session);
    }

    if (action === 'complete') {
      if (currentStep.adult_required && !adultConfirmed) {
        throw new ApiError(422, 'Please ask a grown-up to check and tick the confirmation box first.');
      }
      session.results.push({
        step_id: currentStep.id,
        status: 'completed',
        hints_used: session.current_hints_used,
        adult_confirmed: adultConfirmed,
        completion_source: adultConfirmed ? 'adult_confirmed' : 'self_report',
        at: nowIso(),
      });
      session.current_hints_used = 0;
      session.current_step_index += 1;
      if (session.current_step_index >= lesson.steps.length) {
        session.status = 'finished';
      }
      session.updated_at = nowIso();
      persist();
      return clone(session);
    }

    throw new ApiError(422, `Unsupported session action "${action}".`);
  }

  // GET /api/sessions/{id}
  const sessMatch = path.match(/^\/api\/sessions\/([^/]+)$/);
  if (sessMatch && method === 'GET') {
    const id = decodeURIComponent(sessMatch[1]);
    const session = db.sessions[id];
    if (!session) throw new ApiError(404, 'Session not found.');
    return clone(session);
  }

  // POST /api/narration
  if (method === 'POST' && path === '/api/narration') {
    await delay(100);
    const lesson = db.lessons[body?.lesson_id];
    if (!lesson) throw new ApiError(404, 'Lesson not found.');
    if (lesson.status !== 'published') throw new ApiError(409, 'Lesson is not published.');
    if (!lesson.settings?.audio_enabled) {
      throw new ApiError(409, 'Spoken guide is turned off for this lesson.');
    }
    const character = db.characters[body?.character_id];
    if (!character) throw new ApiError(404, 'Character not found.');
    const step = lesson.steps.find((s) => s.id === body?.step_id);
    if (!step) throw new ApiError(404, 'Step not found.');
    const kind = body?.kind;
    if (kind !== 'instruction' && kind !== 'hint') {
      throw new ApiError(422, 'Narration kind must be "instruction" or "hint".');
    }
    const text = kind === 'hint' ? step.hint : step.narration;
    return {
      audio_url: null,
      text,
      source: 'browser',
    };
  }

  throw new ApiError(404, `Mock endpoint not implemented: ${method} ${path}`);
}
