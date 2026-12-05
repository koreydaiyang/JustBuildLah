/* HomeSteps API transport — relative URLs, real fetch by default,
   explicit localhost-only ?mock=1 switch for independent frontend development. */

import { mockApi } from './mock.js';

export class ApiError extends Error {
  constructor(status, detail, raw = null) {
    super(detail || `Request failed (${status})`);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail || `Request failed (${status})`;
    this.raw = raw;
  }
  get isUnauthorized() { return this.status === 401; }
  get isNotFound() { return this.status === 404; }
  get isConflict() { return this.status === 409; }
  get isValidation() { return this.status === 422; }
  get isUnavailable() { return this.status === 503; }
}

let unauthorizedHandler = null;

export function setUnauthorizedHandler(fn) {
  unauthorizedHandler = fn;
}

/**
 * Mock mode is strictly limited to localhost / 127.0.0.1 with explicit ?mock=1.
 * Deployed origins can never activate mock mode via query string.
 */
export function isMockMode() {
  const host = window.location.hostname;
  const isLocal = host === 'localhost' || host === '127.0.0.1';
  if (!isLocal) return false;
  const params = new URLSearchParams(window.location.search);
  return params.get('mock') === '1';
}

function normaliseDetail(payload, fallbackStatus) {
  if (!payload) return `Request failed (HTTP ${fallbackStatus})`;
  if (typeof payload === 'string') return payload;
  if (typeof payload.detail === 'string') return payload.detail;
  if (Array.isArray(payload.detail)) {
    const msgs = payload.detail.map((item) => {
      if (typeof item === 'string') return item;
      const loc = Array.isArray(item.loc) ? item.loc.filter((p) => p !== 'body').join('.') : '';
      return loc ? `${loc}: ${item.msg || 'invalid value'}` : (item.msg || 'Invalid input');
    });
    return msgs.join('; ') || `Validation failed (HTTP ${fallbackStatus})`;
  }
  if (typeof payload.message === 'string') return payload.message;
  return `Request failed (HTTP ${fallbackStatus})`;
}

/**
 * Single API entrypoint matching Shared Integration Contract v2.0.
 * Accepts plain JSON object body OR FormData. Always uses relative URLs.
 */
export async function api(path, options = {}) {
  const method = (options.method || 'GET').toUpperCase();

  if (isMockMode()) {
    return mockApi(path, { ...options, method });
  }

  const headers = new Headers(options.headers || {});
  let body = options.body;

  if (body !== undefined && body !== null && !(body instanceof FormData) && typeof body === 'object') {
    headers.set('Content-Type', 'application/json');
    body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(path, {
      method,
      headers,
      body,
      credentials: 'same-origin',
      signal: options.signal,
    });
  } catch (err) {
    if (err && err.name === 'AbortError') throw err;
    throw new ApiError(0, 'Could not reach the HomeSteps server. Please check your connection and try again.');
  }

  const contentType = response.headers.get('content-type') || '';
  let payload = null;
  if (contentType.includes('application/json')) {
    try { payload = await response.json(); } catch { payload = null; }
  } else {
    try { payload = await response.text(); } catch { payload = null; }
  }

  if (!response.ok) {
    const detail = normaliseDetail(payload, response.status);
    const error = new ApiError(response.status, detail, payload);
    if (error.isUnauthorized && typeof unauthorizedHandler === 'function' && !options.skipGate) {
      unauthorizedHandler(error, { path, method });
    }
    throw error;
  }

  return payload;
}

export async function unlockDemo(code) {
  return api('/api/demo/unlock', {
    method: 'POST',
    body: { code },
    skipGate: true,
  });
}

export async function checkHealth() {
  try {
    return await api('/api/health', { skipGate: true });
  } catch {
    return null;
  }
}
