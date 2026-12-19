import { api, ApiError, type User } from './api';
import { appendCapture, type Capture } from './components/EyeCapture';

export const emptyIntake = {
  screening_patient_id: '', patient_name: '', patient_mobile: '', patient_place: '',
  patient_age: '', diabetes_duration: '', place_token: '', consent: false, patient_email: '', email_consent: false,
};
export type Intake = typeof emptyIntake;
export type QueuedCapture = {
  id: string;
  owner: number;
  form: Intake;
  capture: Capture;
  createdAt: number;
  issue?: string;
};

const cacheName = 'netra-capture';
const sessionKey = 'netra-offline-staff';
const optIn = (id: number) => 'netra-offline-capture-' + id;
const currentToken = () => localStorage.getItem('netra_jwt');

export function offlineEnabled(id: number) {
  return localStorage.getItem(optIn(id)) === 'ready';
}

async function fingerprint(token: string) {
  const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(token));
  return Array.from(new Uint8Array(bytes)).join(',');
}

export async function rememberOfflineStaff(user: User, token: string) {
  if (user.role !== 'health_worker' || !offlineEnabled(user.id)) return;
  const binding = await fingerprint(token);
  if (token === currentToken()) localStorage.setItem(sessionKey, JSON.stringify({user, binding}));
}

export function forgetOfflineStaff() {
  localStorage.removeItem(sessionKey);
}

export async function offlineStaff(token: string): Promise<User | null> {
  try {
    const saved = JSON.parse(localStorage.getItem(sessionKey) ?? 'null') as {user: User; binding: string} | null;
    const payload = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')));
    if (!saved || saved.user.role !== 'health_worker' || !offlineEnabled(saved.user.id) ||
        payload.role !== 'health_worker' || String(payload.sub) !== String(saved.user.id) ||
        !Number.isFinite(payload.exp) || payload.exp * 1000 <= Date.now() ||
        saved.binding !== await fingerprint(token)) return null;
    if (!(await (await caches.open(cacheName)).match('/index.html'))) return null;
    return token === currentToken() ? saved.user : null;
  } catch {
    return null;
  }
}

export async function enableOfflineCapture(user: User) {
  const token = currentToken();
  if (!token || !('serviceWorker' in navigator) || !('caches' in window) || !('indexedDB' in window)) {
    throw new Error('Offline capture requires a signed-in session and a browser using HTTPS or localhost.');
  }
  const response = await fetch('/capture-assets.json', {cache: 'no-store'});
  if (!response.ok || !response.headers.get('content-type')?.includes('json')) {
    throw new Error('Could not download the offline files. Check your connection and try again.');
  }
  const {assets, shell} = await response.json() as {assets: unknown; shell: unknown};
  if ((shell !== '/index.html' && shell !== '/capture-shell.html') ||
    !Array.isArray(assets) || !assets.length || assets.some(path =>
    typeof path !== 'string' || !/^assets\/[\w.-]+\.(js|css)$/.test(path))) {
    throw new Error('The offline asset list is invalid.');
  }
  const db = await openQueue();
  db.close();
  await navigator.serviceWorker.register('/capture-worker.js', {updateViaCache: 'none'});
  await Promise.race([
    navigator.serviceWorker.ready,
    new Promise((_, reject) => setTimeout(() => reject(new Error('Offline setup could not start the service worker.')), 15000)),
  ]);
  const cache = await caches.open(cacheName);
  const shellResponse = await fetch(shell, {cache: 'no-store'});
  if (!shellResponse.ok) throw new Error('Could not download the offline capture screen. Try again.');
  await cache.addAll([...assets.map(path => '/' + path), '/brand/netra-logo-light.svg',
    '/brand/netra-logo-dark.svg', '/brand/netra-symbol.svg', '/favicon.svg', '/manifest.webmanifest']);
  // Load the actual quality-check module before telling the worker setup is complete.
  const {assessCapture} = await import('./capture-quality');
  if (typeof assessCapture !== 'function') throw new Error('The quality checks could not load.');
  if (token !== currentToken()) throw new Error('Your session changed. Sign in and try again.');
  await cache.put('/index.html', shellResponse);
  localStorage.setItem(optIn(user.id), 'ready');
  await rememberOfflineStaff(user, token);
  void navigator.storage?.persist?.().catch(() => {});
}

function openQueue(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open('netra-offline-capture', 1);
    request.onupgradeneeded = () => {
      request.result.createObjectStore('captures', {keyPath: 'id'}).createIndex('owner', 'owner');
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function transact<T>(mode: IDBTransactionMode, run: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await openQueue();
  try {
    return await new Promise<T>((resolve, reject) => {
      const transaction = db.transaction('captures', mode);
      const request = run(transaction.objectStore('captures'));
      transaction.oncomplete = () => resolve(request.result);
      transaction.onabort = () => reject(transaction.error ?? new Error('Could not save the offline capture.'));
    });
  } finally {
    db.close();
  }
}

export const saveCapture = (item: QueuedCapture) => transact('readwrite', store => store.put(item));
export const deleteCapture = (id: string) => transact('readwrite', store => store.delete(id));
export async function queuedCaptures(owner: number): Promise<QueuedCapture[]> {
  const rows = await transact('readonly', store => store.index('owner').getAll(owner));
  return rows.sort((a, b) => a.createdAt - b.createdAt);
}

export function submitCapture(item: QueuedCapture) {
  const data = new FormData();
  Object.entries(item.form).forEach(([key, value]) => data.set(key, String(value)));
  data.set('patient_email_consent', String(item.form.email_consent));
  data.set('submission_id', item.id);
  appendCapture(data, item.capture);
  return api.hw.submit(data);
}

export function canRetry(error: unknown) {
  return error instanceof ApiError && (error.status === 0 || error.status === 408 ||
    error.status === 429 || error.status >= 500);
}

export async function syncCapture(item: QueuedCapture, token: string) {
  const submit = () => {
    if (currentToken() !== token) throw new ApiError(401, 'Sign in again to sync this capture.');
    return submitCapture(item);
  };
  if (item.form.place_token) {
    try {
      return await submit();
    } catch (error) {
      if (!(error instanceof ApiError) ||
        (error.body as {code?: string} | undefined)?.code !== 'place_verification_required') throw error;
    }
  }
  if (currentToken() !== token) throw new ApiError(401, 'Sign in again to sync this capture.');
  const {results} = await api.hw.geocode(item.form.patient_place);
  const exact = results.filter(match =>
    match.display_name.trim().toLowerCase() === item.form.patient_place.trim().toLowerCase());
  const match = exact.length === 1 ? exact[0] : results.length === 1 ? results[0] : null;
  if (!match) throw new Error('Verify the patient’s village before syncing.');
  item.form = {...item.form, place_token: match.token, patient_place: match.display_name};
  await saveCapture(item);
  return submit();
}
