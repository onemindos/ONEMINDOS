// SPDX-License-Identifier: Apache-2.0
// Shared by the owner detail screens (agents, plugins, bridges, sources, custom apps, alerts, push devices, join
// codes): run one change, say in plain words what happened, and explain a refused identity check.
import { useCallback, useState } from 'react';
import { ApiError } from '../api/types';

export function opMessage(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.reason === 'step_up_required') return 'The identity check did not finish, so nothing changed. Try again and confirm when asked.';
    if (e.status === 403 || e.code === 'permission_denied') return 'Only an owner can do this.';
    if (e.code === 'network') return 'The box did not answer. Nothing changed; try again.';
    if (e.status === 404 || e.code === 'not_found') return 'The box no longer has this item.';
    return e.message;
  }
  return e instanceof Error ? e.message : String(e);
}

export type Note = { tone: 'ok' | 'bad'; text: string };

/** One change at a time: `run(job, doneText)` sets busy, then a note that says what happened. */
export function useOp() {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note>();
  const run = useCallback(async <T,>(job: () => Promise<T>, done: string): Promise<T | undefined> => {
    setBusy(true);
    setNote(undefined);
    try {
      const out = await job();
      setNote({ tone: 'ok', text: done });
      return out;
    } catch (e) {
      setNote({ tone: 'bad', text: opMessage(e) });
      return undefined;
    } finally {
      setBusy(false);
    }
  }, []);
  return { busy, note, run, clear: () => setNote(undefined) };
}

export function NoteLine({ note }: { note: Note | undefined }) {
  return note ? <p role={note.tone === 'bad' ? 'alert' : 'status'} className={`om-note om-tone-${note.tone}`}>{note.text}</p> : null;
}

/** An agent's id is `agent:<name>`; people see the name. */
export const agentName = (id: string) => id.replace(/^agent:/, '');

/** A public key shown as its first and last characters; the full key is never put on the screen. */
export function maskKey(key: string): string {
  return key.length <= 12 ? '••••' : `${key.slice(0, 4)}••••${key.slice(-4)}`;
}
