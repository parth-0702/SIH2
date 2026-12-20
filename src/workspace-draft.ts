import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { deleteWorkspaceDraft } from './offline-capture';

const pending = new Map<string, Promise<unknown>>();

export function queueDraftOperation<T>(key: string, operation: () => Promise<T>): Promise<T> {
  const next = (pending.get(key) ?? Promise.resolve()).catch(() => {}).then(operation);
  pending.set(key, next);
  void next.finally(() => { if (pending.get(key) === next) pending.delete(key); }).catch(() => {});
  return next;
}

export function useDraftAutosave<T>(
  key: string | null, snapshot: T | null, save: (key: string, data: T) => Promise<void>,
) {
  const previous = useRef<{key: string; snapshot: T | null} | null>(null);
  const [status, setStatus] = useState<'saving' | 'saved' | 'error' | ''>('');
  useLayoutEffect(() => {
    if (!key) return;
    const changed = previous.current?.key === key && previous.current.snapshot !== snapshot;
    previous.current = {key, snapshot};
    if (!changed) return;
    let active = true;
    setStatus(snapshot === null ? '' : 'saving');
    void queueDraftOperation(key, () => snapshot === null ? deleteWorkspaceDraft(key).then(() => {}) : save(key, snapshot))
      .then(() => { if (active) setStatus(snapshot === null ? '' : 'saved'); })
      .catch(() => { if (active) setStatus('error'); });
    return () => { active = false; };
  }, [key, snapshot, save]);
  return status;
}

export function useDraftRestore<T>(key: string | null, load: (key: string) => Promise<T | null>) {
  const [result, setResult] = useState<{key: string; data: T | null; error: boolean}>();
  useEffect(() => {
    if (!key) return;
    let active = true;
    void queueDraftOperation(key, () => load(key))
      .then(data => { if (active) setResult({key, data, error: false}); })
      .catch(() => { if (active) setResult({key, data: null, error: true}); });
    return () => { active = false; };
  }, [key, load]);
  return result?.key === key ? result : undefined;
}

export function draftMessage(status: ReturnType<typeof useDraftAutosave>, restored: boolean, error = false) {
  if (status === 'error') return 'Could not save this draft on this device.';
  if (status === 'saving') return 'Saving draft…';
  if (status === 'saved') return 'Draft saved on this device.';
  if (error) return 'Could not restore the previous draft.';
  return restored ? 'Draft restored.' : '';
}
