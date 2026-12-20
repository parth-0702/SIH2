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
type StoredPhoto = { original: Blob; enhanced?: Blob };
type PhotoFiles = Partial<Record<'right' | 'left', StoredPhoto>>;
type StoredCapture = Pick<QueuedCapture, 'id' | 'owner' | 'createdAt'> & {
  version: 2;
  payload: ArrayBuffer;
  nonce: Uint8Array<ArrayBuffer>;
  photos: PhotoFiles;
};
type QueueRecord = QueuedCapture | StoredCapture;
type Shot = NonNullable<Capture['right']>;
type StoredShot = Omit<Shot, 'file' | 'enhanced'> & { file: string; enhanced?: string };
type StoredCaptureDetails = Omit<Capture, 'right' | 'left'> & Partial<Record<'right' | 'left', StoredShot>>;
type PrivateCapture = Pick<QueuedCapture, 'form' | 'issue'> & { capture: StoredCaptureDetails };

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
    typeof path !== 'string' || !/^(assets\/[\w.-]+\.(js|css)|alerts\/(te|hi|en)\/[\w-]+\.mp3)$/.test(path))) {
    throw new Error('The offline asset list is invalid.');
  }
  await queueKey();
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
    const request = indexedDB.open('netra-offline-capture', 2);
    request.onupgradeneeded = event => {
      if (event.oldVersion === 0) {
        request.result.createObjectStore('captures', {keyPath: 'id'}).createIndex('owner', 'owner');
      }
      request.result.createObjectStore('keys');
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
    request.onblocked = () => reject(new Error('Close other capture tabs before updating offline storage.'));
  });
}

async function transact<T>(mode: IDBTransactionMode, run: (store: IDBObjectStore) => IDBRequest<T>, name = 'captures'): Promise<T> {
  const db = await openQueue();
  try {
    return await new Promise<T>((resolve, reject) => {
      const transaction = db.transaction(name, mode);
      const request = run(transaction.objectStore(name));
      transaction.oncomplete = () => resolve(request.result);
      transaction.onabort = () => reject(transaction.error ?? new Error('Could not save the offline capture.'));
    });
  } finally {
    db.close();
  }
}

async function queueKey(): Promise<CryptoKey> {
  const get = () => transact<CryptoKey | undefined>('readonly', store => store.get('capture-v2'), 'keys');
  const existing = await get();
  if (existing) return existing;
  const key = await crypto.subtle.generateKey({name: 'AES-GCM', length: 256}, false, ['encrypt', 'decrypt']);
  try {
    await transact('readwrite', store => store.add(key, 'capture-v2'), 'keys');
    return key;
  } catch (error) {
    const concurrent = await get();
    if (concurrent) return concurrent;
    throw error;
  }
}

const eyeSides = ['right', 'left'] as const;
const encoder = new TextEncoder();
const decoder = new TextDecoder();
const binding = (item: Pick<QueuedCapture, 'id' | 'owner'>) =>
  encoder.encode(JSON.stringify(['netra-capture-v2', item.id, item.owner]));

async function protectCapture(item: QueuedCapture, key: CryptoKey): Promise<StoredCapture> {
  const {id, owner, createdAt, form, issue} = item;
  const photos: PhotoFiles = {};
  const {right, left, ...settings} = item.capture;
  const capture: StoredCaptureDetails = settings;
  for (const side of eyeSides) {
    const shot = side === 'right' ? right : left;
    if (!shot) continue;
    const {file, enhanced} = shot;
    photos[side] = {original: file.slice(0, file.size, file.type),
      enhanced: enhanced?.slice(0, enhanced.size, enhanced.type)};
    // Only file names are written to the encrypted JSON. Images stay in anonymous blobs.
    capture[side] = {...shot, file: file.name, enhanced: enhanced?.name};
  }
  const nonce = crypto.getRandomValues(new Uint8Array(12));
  const payload = await crypto.subtle.encrypt({name: 'AES-GCM', iv: nonce, additionalData: binding(item)},
    key, encoder.encode(JSON.stringify({form, capture, issue})));
  return {id, owner, createdAt, version: 2, nonce, payload, photos};
}

async function openCapture(item: StoredCapture, key: CryptoKey): Promise<QueuedCapture> {
  const raw = await crypto.subtle.decrypt({name: 'AES-GCM', iv: item.nonce, additionalData: binding(item)}, key, item.payload);
  const {form, capture: {right, left, ...settings}, issue} = JSON.parse(decoder.decode(raw)) as PrivateCapture;
  const capture: Capture = settings;
  for (const side of eyeSides) {
    const shot = side === 'right' ? right : left;
    const files = item.photos[side];
    if (!shot || !files) continue;
    capture[side] = {...shot, file: new File([files.original], shot.file, {type: files.original.type}),
      enhanced: files.enhanced && new File([files.enhanced], shot.enhanced ?? 'enhanced.png', {type: files.enhanced.type})};
  }
  return {id: item.id, owner: item.owner, createdAt: item.createdAt, form, capture, issue};
}

export async function saveCapture(item: QueuedCapture) {
  const stored = await protectCapture(item, await queueKey());
  return transact('readwrite', store => store.put(stored));
}
export const deleteCapture = (id: string) => transact('readwrite', store => store.delete(id));

// Draft records use a separate namespace and never enter the submission queue.
// Reuse the existing browser key and storage without upgrading the offline DB.
const draftRecordKey = (key: string) => 'workspace-draft-v1:' + key;
export const deleteWorkspaceDraft = (key: string) =>
  transact('readwrite', store => store.delete(draftRecordKey(key)), 'keys');

export type ScreeningDraft = {
  form: Intake;
  capture: Capture;
  submissionId: string;
  editing?: Pick<QueuedCapture, 'id' | 'createdAt'>;
};

export async function saveScreeningDraft(key: string, owner: number, draft: ScreeningDraft) {
  const {form, capture, submissionId, editing} = draft;
  const stored = await protectCapture({
    id: draftRecordKey(key), owner, form, capture, createdAt: Date.now(),
  }, await queueKey());
  await transact('readwrite', store => store.put({stored, submissionId, editing}, draftRecordKey(key)), 'keys');
}

export async function loadScreeningDraft(key: string, owner: number): Promise<ScreeningDraft | null> {
  const row = await transact<{
    stored: StoredCapture;
    submissionId: string;
    editing: ScreeningDraft['editing'];
  } | undefined>('readonly', store => store.get(draftRecordKey(key)), 'keys');
  if (!row || row.stored.owner !== owner || row.stored.id !== draftRecordKey(key)) return null;
  const {form, capture} = await openCapture(row.stored, await queueKey());
  return {form: {...emptyIntake, ...form}, capture, submissionId: row.submissionId, editing: row.editing};
}

export async function saveReviewDraft(key: string, snapshot: string) {
  const nonce = crypto.getRandomValues(new Uint8Array(12));
  const payload = await crypto.subtle.encrypt({
    name: 'AES-GCM', iv: nonce, additionalData: encoder.encode(draftRecordKey(key)),
  }, await queueKey(), encoder.encode(snapshot));
  await transact('readwrite', store => store.put({nonce, payload}, draftRecordKey(key)), 'keys');
}

export async function loadReviewDraft<T>(key: string): Promise<T | null> {
  const row = await transact<Pick<StoredCapture, 'nonce' | 'payload'> | undefined>(
    'readonly', store => store.get(draftRecordKey(key)), 'keys');
  if (!row) return null;
  const raw = await crypto.subtle.decrypt({
    name: 'AES-GCM', iv: row.nonce, additionalData: encoder.encode(draftRecordKey(key)),
  }, await queueKey(), row.payload);
  return JSON.parse(decoder.decode(raw)) as T;
}
export async function queuedCaptures(owner: number): Promise<QueuedCapture[]> {
  const rows = await transact<QueueRecord[]>('readonly', store => store.index('owner').getAll(owner));
  if (!rows.length) return [];
  const key = await queueKey();
  const result = await Promise.all(rows.map(async row => {
    if ('version' in row) return openCapture(row, key);
    const protectedRow = await protectCapture(row, key);
    let replacement: QueueRecord | undefined;
    await transact('readwrite', store => {
      const request = store.get(row.id);
      request.onsuccess = () => {
        replacement = request.result;
        if (replacement && !('version' in replacement)) store.put(protectedRow);
      };
      return request;
    });
    if (!replacement) return null;
    return 'version' in replacement ? openCapture(replacement, key) : row;
  }));
  return result.filter(row => row !== null).sort((a, b) => a.createdAt - b.createdAt);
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
