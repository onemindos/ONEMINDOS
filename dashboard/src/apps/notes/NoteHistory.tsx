// SPDX-License-Identifier: Apache-2.0
// What a note said before, beside the note, and the way back to it.
import { useEffect, useRef } from 'react';
import { Button } from '@onemind/ui';
import { usePoll } from '../../lib/hooks';
import { Load, useBusy, useRun } from '../../pages/parts';
import { recordHistory, restoreRecord, useBuiltinClient, type BuiltinApp, type BuiltinRecord } from '../registry';
import { NoteText } from './NoteText';

const STEP = 50;

export function NoteHistory({ app, record, canRestore, unsaved, onRestored, onClose }: {
  app: BuiltinApp; record: BuiltinRecord; canRestore: boolean; unsaved: boolean; onRestored: (record: BuiltinRecord) => void; onClose: () => void;
}) {
  const client = useBuiltinClient();
  const run = useRun();
  const [busy, withBusy] = useBusy();
  // The hub gives versions after a number, the oldest first. Starting a step before the newest shows the latest ones first.
  const from = useRef(Math.max(0, record.version - STEP));
  const res = usePoll(async () => {
    const rows: BuiltinRecord[] = [];
    const start = from.current;
    let next: string | undefined = String(start);
    while (next) {
      const got: { records: BuiltinRecord[]; next?: string } = await recordHistory(client, app.id, record.id, next);
      rows.push(...got.records);
      next = got.next;
    }
    return { rows, older: start > 0 };
  }, 0);
  const { reload } = res;
  const seen = useRef(record.version);
  useEffect(() => {
    if (seen.current === record.version) return;
    seen.current = record.version;
    void reload();
  }, [record.version, reload]);
  return <aside className="notes-history" aria-label="Earlier versions">
    <div className="notes-bar"><h3>Earlier versions</h3><Button size="sm" variant="ghost" onClick={onClose}>Close</Button></div>
    <Load res={res} what="earlier versions">{({ rows, older }) => {
      const earlier = rows.filter((row) => row.version < record.version).reverse();
      return <>
        {earlier.length ? <ol>{earlier.map((row) => <li key={row.version}>
          <details>
            <summary>{new Date(row.updated_at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}{row.deleted ? ' · Deleted' : ''}</summary>
            <p className="notes-history-title">{row.title}</p>
            <NoteText body={row.body ?? ''} tags={row.tags} />
            {canRestore && !row.deleted && <Button size="sm" busy={busy} disabled={unsaved} onClick={() => void withBusy(async () => {
              const back = await run(() => restoreRecord(client, app.id, record.id, { version: record.version, from_version: row.version }), 'Could not bring this version back');
              if (back) onRestored(back);
            })}>Bring this version back</Button>}
          </details>
        </li>)}</ol> : <p className="om-hint">This note has not been changed yet.</p>}
        {canRestore && unsaved && earlier.length > 0 && <p className="om-hint">Save or undo your changes before you bring a version back.</p>}
        {res.error && <p className="om-hint" role="status">Could not refresh the earlier versions.</p>}
        {older && <Button size="sm" onClick={() => { from.current = Math.max(0, from.current - STEP); void reload(); }}>Show older versions</Button>}
      </>;
    }}</Load>
  </aside>;
}
