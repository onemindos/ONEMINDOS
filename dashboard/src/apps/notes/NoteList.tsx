// SPDX-License-Identifier: Apache-2.0
// The middle column: the notes of the chosen place to look, grouped by day, and changes to several at once.
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { Link } from 'react-router';
import { Button, Dialog } from '@onemind/ui';
import { usePoll } from '../../lib/hooks';
import { Load, useBusy, useRun } from '../../pages/parts';
import { useSignedIn } from '../../session';
import {
  changeRecords, listDeletedRecords, listRecords, useBuiltinClient, type BuiltinApp, type BuiltinRecord, type ChangeAnswer, type ManyChanges, type RecordOrder,
} from '../registry';
import { plainLine } from './writing';

export interface Look { where: 'all' | 'shared' | 'deleted'; q: string; tag: string; place: string }
export const EVERYTHING: Look = { where: 'all', q: '', tag: '', place: '' };

const AT_ONCE = 100; // The most changes the hub takes in one request.

/** Notes in the hub's order, a page at a time; `more` adds the next page. */
function useNotes(app: BuiltinApp, { where, q, tag, place }: Look, order: RecordOrder) {
  const client = useBuiltinClient();
  const pages = useRef(1);
  const res = usePoll(async () => {
    const notes: BuiltinRecord[] = [];
    let next: string | undefined;
    for (let page = 0; page < pages.current && (page === 0 || next); page++) {
      const got = where === 'deleted' ? await listDeletedRecords(client, app.id, q, next, order)
        : await listRecords(client, app.id, q, next, { tag, place, order, sharedWithMe: where === 'shared' });
      notes.push(...got.records);
      next = got.next;
    }
    return { notes, next };
  }, 0);
  return { ...res, more: () => { pages.current += 1; return res.reload(); } };
}

const midnight = (at: Date) => new Date(at.getFullYear(), at.getMonth(), at.getDate()).getTime();
function dayGroup(iso: string, now: Date): string {
  const at = new Date(iso);
  const days = Math.round((midnight(now) - midnight(at)) / 86_400_000);
  if (days <= 0) return 'Today';
  if (days === 1) return 'Yesterday';
  if (days <= 7) return 'Previous 7 days';
  if (days <= 30) return 'Previous 30 days';
  return at.toLocaleDateString(undefined, { month: 'long', ...(at.getFullYear() === now.getFullYear() ? {} : { year: 'numeric' }) });
}

/** Mark the words that were searched for. */
function Found({ text, words }: { text: string; words: string[] }): ReactNode {
  if (!words.length) return text;
  const parts = text.split(new RegExp(`(${words.map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'giu'));
  return parts.map((part, i) => (i % 2 ? <mark key={i} className="notes-found">{part}</mark> : part));
}

/** One line of the text: the first, or the first that holds a searched word. */
function lineOf(body: string, words: string[]): string | undefined {
  const lines = body.split('\n').map(plainLine).filter(Boolean);
  for (const plain of words.length ? lines : []) {
    const at = Math.min(...words.map((word) => plain.toLowerCase().indexOf(word.toLowerCase())).filter((n) => n >= 0));
    if (Number.isFinite(at)) return at > 24 ? `…${plain.slice(at - 16)}` : plain;
  }
  return lines[0];
}

export function NoteList({ app, look, order, revision, openId, choosing, onOpenDeleted, onChanged, blocked, empty }: {
  app: BuiltinApp; look: Look; order: RecordOrder;
  /** Counts up when a note changed, so that the list is asked for again. */
  revision: number;
  openId?: string;
  choosing: boolean;
  onOpenDeleted: (note: BuiltinRecord) => void;
  onChanged: (ids: string[], change: 'delete' | 'add_tag') => void;
  /** Whether the open note has changes that are not saved. */
  blocked: () => boolean;
  empty: ReactNode;
}) {
  const client = useBuiltinClient();
  const { account, principal } = useSignedIn();
  const me = (account ?? principal)?.id;
  const res = useNotes(app, look, order);
  const { reload } = res;
  const seen = useRef(revision);
  useEffect(() => {
    if (seen.current === revision) return;
    seen.current = revision;
    void reload();
  }, [revision, reload]);

  const [picked, setPicked] = useState<string[]>([]);
  const [tag, setTag] = useState('');
  const [asking, setAsking] = useState(false);
  const [said, setSaid] = useState('');
  const [busy, withBusy] = useBusy();
  const run = useRun();
  useEffect(() => { setPicked([]); setSaid(''); }, [choosing]);

  const words = look.q.split(/\s+/).filter(Boolean);
  const chosen = (res.data?.notes ?? []).filter((note) => picked.includes(note.id));
  const change = (kind: 'delete' | 'add_tag') => {
    setAsking(false);
    if (chosen.some((note) => note.id === openId) && blocked()) { setSaid('The open note has changes that are not saved. Save or undo them first.'); return; }
    void withBusy(async () => {
      const answers: ChangeAnswer[] = [];
      const all: ManyChanges = chosen.map((note) => (kind === 'delete' ? { change: kind, record_id: note.id, version: note.version }
        : { change: kind, record_id: note.id, version: note.version, tag: tag.trim() }));
      for (let at = 0; at < all.length; at += AT_ONCE) {
        const got = await run(() => changeRecords(client, app.id, all.slice(at, at + AT_ONCE)), 'Could not change the notes');
        if (!got) break;
        answers.push(...got);
      }
      const done = answers.filter((answer) => answer.ok).map((answer) => answer.record_id);
      const refused = answers.filter((answer) => !answer.ok);
      const unanswered = all.length - answers.length;
      setSaid([
        kind === 'delete' ? `${done.length} of ${all.length} notes deleted.` : `${done.length} of ${all.length} notes have the tag “${tag.trim()}”.`,
        refused.length ? `${refused.length} refused: ${[...new Set(refused.map((answer) => answer.message ?? answer.error ?? 'no reason given'))].join('; ')}.` : '',
        unanswered ? `${unanswered} without an answer from the hub.` : '',
      ].filter(Boolean).join(' '));
      setPicked((ids) => ids.filter((id) => !done.includes(id)));
      if (kind === 'add_tag' && done.length === all.length) setTag('');
      // Without an answer it is not known what went through, so the list is asked for again in any case.
      onChanged(done, kind);
    });
  };

  const walk = (e: KeyboardEvent<HTMLElement>) => {
    if ((e.key !== 'ArrowDown' && e.key !== 'ArrowUp') || !(e.target as Element).matches('.notes-row-title')) return;
    const rows = [...e.currentTarget.querySelectorAll<HTMLElement>('.notes-row-title')];
    e.preventDefault();
    rows[rows.indexOf(e.target as HTMLElement) + (e.key === 'ArrowDown' ? 1 : -1)]?.focus();
  };

  return <>
    {choosing && <div className="notes-many" role="group" aria-label="Change the chosen notes">
      <span>{chosen.length} chosen</span>
      <form className="notes-bar" onSubmit={(e) => { e.preventDefault(); if (tag.trim() && chosen.length) change('add_tag'); }}>
        <input className="notes-field" aria-label="Tag for the chosen notes" placeholder="Tag" maxLength={64} value={tag} onChange={(e) => setTag(e.target.value)} />
        <Button size="sm" type="submit" busy={busy} disabled={!chosen.length || !tag.trim()}>Add tag</Button>
        <Button size="sm" variant="danger" disabled={busy || !chosen.length} onClick={() => setAsking(true)}>Delete</Button>
      </form>
      {said && <p className="om-hint" role="status">{said}</p>}
    </div>}
    {asking && <Dialog open title={chosen.length === 1 ? 'Delete 1 note?' : `Delete ${chosen.length} notes?`} onClose={() => setAsking(false)} actions={<>
      <Button onClick={() => setAsking(false)}>Cancel</Button>
      <Button variant="danger" onClick={() => change('delete')}>Delete</Button>
    </>}>
      <p>They will leave the app’s note list. Recently deleted keeps them, and you can bring them back from there.</p>
    </Dialog>}
    <Load res={res} what="notes">{({ notes, next }) => {
      const now = new Date();
      const when = (note: BuiltinRecord) => (order === 'created' ? note.created_at : note.updated_at);
      const groups: { name: string; notes: BuiltinRecord[] }[] = [];
      for (const note of notes) {
        const name = order === 'title' ? '' : dayGroup(when(note), now);
        const last = groups.at(-1);
        if (last?.name === name) last.notes.push(note);
        else groups.push({ name, notes: [note] });
      }
      return <div className="notes-groups" onKeyDown={walk}>
        {look.q && notes.length > 0 && <p className="om-hint" role="status">{next ? `More than ${notes.length} notes match` : notes.length === 1 ? '1 note matches' : `${notes.length} notes match`}</p>}
        {!notes.length && empty}
        {groups.map((group) => <section key={group.name} aria-label={group.name || 'By title'}>
          {group.name && <h3 className="notes-group">{group.name}</h3>}
          <ul className="notes-list">{group.notes.map((note) => {
            const at = new Date(when(note));
            const mine = note.author === me;
            return <li key={note.id} className="notes-row" data-open={note.id === openId || undefined}>
              {choosing && <input type="checkbox" className="notes-pick" aria-label={`Choose ${note.title}`} checked={picked.includes(note.id)} disabled={!mine || busy}
                title={mine ? undefined : 'Only the person who wrote it can change it'}
                onChange={(e) => setPicked(e.target.checked ? [...picked, note.id] : picked.filter((id) => id !== note.id))} />}
              <span className="notes-row-main">
                {look.where === 'deleted'
                  ? <button type="button" className="notes-row-title" aria-current={note.id === openId ? 'true' : undefined} onClick={() => onOpenDeleted(note)}><Found text={note.title} words={words} /></button>
                  : <Link className="notes-row-title" aria-current={note.id === openId ? 'true' : undefined} to={`${app.route}/records/${encodeURIComponent(note.id)}`}><Found text={note.title} words={words} /></Link>}
                <span className="notes-row-line">
                  <time dateTime={when(note)}>{group.name === 'Today' ? at.toLocaleTimeString(undefined, { timeStyle: 'short' }) : at.toLocaleDateString(undefined, { dateStyle: 'short' })}</time>
                  {' '}{note.tags?.includes('recording') && 'Recording · '}<Found text={lineOf(note.body ?? '', words) ?? 'No text yet'} words={words} />
                </span>
              </span>
            </li>;
          })}</ul>
        </section>)}
        {res.error && <p className="om-hint" role="status">Could not refresh the list. <Button size="sm" variant="ghost" onClick={() => void reload()}>Retry</Button></p>}
        {next && <Button size="sm" onClick={() => void res.more()}>Show more notes</Button>}
      </div>;
    }}</Load>
  </>;
}
