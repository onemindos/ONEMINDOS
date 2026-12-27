// SPDX-License-Identifier: Apache-2.0
// Notes in three columns: where to look, the notes, and the open note, which is written in place.
import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type RefObject } from 'react';
import { Link, useLocation, useNavigate } from 'react-router';
import { Button, Dialog, EmptyState, Icon } from '@onemind/ui';
import { ListChecks } from 'lucide-react';
import { usePoll, type Polled } from '../../lib/hooks';
import { Load, useBusy, useRun } from '../../pages/parts';
import { useSignedIn } from '../../session';
import { typingIn } from '../../shell/keys/typing';
import { useBeforeClose } from '../../shell/wm/beforeClose';
import type { BuiltinLayoutProps } from '../BuiltinAppScreen';
import { countRecords, getRecord, restoreRecord, useBuiltinClient, type BuiltinApp, type BuiltinRecord, type RecordCounts, type RecordOrder } from '../registry';
import { keptNotes, keptText } from './kept';
import { isKey, tip } from './keys';
import { EVERYTHING, NoteList, type Look } from './NoteList';
import { NotePage, type NoteHandle, type Site } from './NotePage';
import { useSites } from './sites';
import './notes.css';

/** The hub treats upper and lower case as one tag, so they are one choice here too. */
const sameTag = (a: string, b: string) => a.toLowerCase() === b.toLowerCase();
const WHERE = { all: 'All notes', shared: 'Shared with me', deleted: 'Recently deleted' } as const;

function WhereToLook({ counts, sites, look, onLook, title }: { counts: Polled<RecordCounts>; sites: ReturnType<typeof useSites>; look: Look; onLook: (look: Look) => void; title: string }) {
  const [open, setOpen] = useState(false);
  const { data, error } = counts;
  const name = (id: string) => sites.data?.find((site) => site.id === id)?.name ?? id;
  // The chosen one stays in view when its last note is gone.
  const tags = [...(data?.tags ?? []), ...(look.tag && !data?.tags.some((tag) => sameTag(tag.id, look.tag)) ? [{ id: look.tag, count: 0 }] : [])];
  const places = [...(data?.places ?? []), ...(look.place && !data?.places.some((place) => place.id === look.place) ? [{ id: look.place, count: 0 }] : [])]
    .sort((a, b) => name(a.id).localeCompare(name(b.id)));
  const choice = (label: string, count: number | null | undefined, on: boolean, next: Look) => <button type="button" className="notes-choice" aria-pressed={on}
    onClick={() => { setOpen(false); onLook(next); }}><span>{label}</span>{typeof count === 'number' && <span className="notes-count">{count}</span>}</button>;
  const plain = !look.tag && !look.place;
  return <nav className="notes-left" aria-label="Where to look" data-open={open || undefined}>
    <Button size="sm" className="notes-left-toggle" icon="menu" aria-expanded={open} onClick={() => setOpen(!open)}>{title}</Button>
    <div className="notes-choices">
      <ul>
        <li>{choice(WHERE.all, data?.all, plain && look.where === 'all', EVERYTHING)}</li>
        <li>{choice(WHERE.shared, data?.shared_with_me, look.where === 'shared', { ...EVERYTHING, where: 'shared' })}</li>
      </ul>
      {tags.length > 0 && <section aria-label="Tags">
        <h2 className="notes-group">Tags</h2>
        <ul>{tags.map(({ id, count }) => {
          const on = sameTag(id, look.tag);
          return <li key={id.toLowerCase()}>{choice(id, count, on, { ...look, where: 'all', tag: on ? '' : id })}</li>;
        })}</ul>
      </section>}
      {places.length > 0 && <section aria-label="Places">
        <h2 className="notes-group">Places</h2>
        <ul>{places.map(({ id, count }) => {
          const on = id === look.place;
          return <li key={id}>{choice(name(id), count, on, { ...look, where: 'all', place: on ? '' : id })}</li>;
        })}</ul>
      </section>}
      {error && <p className="om-hint" role="status">{data ? 'Could not refresh the numbers, tags and places.' : 'Could not load the numbers, tags and places.'} <Button size="sm" variant="ghost" onClick={() => void counts.reload()}>Retry</Button></p>}
      {sites.failed && <p className="om-hint" role="status">Could not load places. <Button size="sm" variant="ghost" onClick={() => void sites.reload()}>Retry</Button></p>}
      <ul>
        <li>{choice(WHERE.deleted, data?.deleted, look.where === 'deleted', { ...EVERYTHING, where: 'deleted' })}</li>
      </ul>
    </div>
  </nav>;
}

/** What waits for the answer to "Save your changes?". `stay` puts the address back when it has already changed. */
interface Leaving { go: () => void; stay?: () => void }

interface PageProps { app: BuiltinApp; sites: Site[]; tagNames: string[]; handle: RefObject<NoteHandle | null> }

/** The note with this address: written in place by the person who wrote it, read by everyone it is shared with. */
function OpenNote({ id, readOnly, onChanged, onDeleted, ...page }: PageProps & { id: string; readOnly?: boolean; onChanged: () => void; onDeleted: () => void }) {
  const client = useBuiltinClient();
  const { account, principal } = useSignedIn();
  const person = account ?? principal;
  const res = usePoll(() => getRecord(client, page.app.id, id), 0);
  const [saved, setSaved] = useState<BuiltinRecord>();
  // Counts up when the page must show what the hub holds, not what was typed.
  const [fresh, setFresh] = useState(0);
  return <Load res={res} what="note">{(loaded) => {
    const record = saved && saved.version > loaded.version ? saved : loaded;
    return <NotePage key={fresh} {...page} record={record}
      canEdit={!readOnly && person?.kind === 'person' && person.role !== 'guest' && person.id === record.author}
      onSaved={(row) => { setSaved(row); onChanged(); }}
      onUndo={() => void res.reload().then(() => setFresh((n) => n + 1))}
      onRestored={(row) => { setSaved(row); setFresh((n) => n + 1); onChanged(); }}
      onDeleted={onDeleted} />;
  }}</Load>;
}

/** The hub says who is signed in a moment after the page opens. Notes starts again then, to find that person's waiting text. */
export function NotesLayout(props: BuiltinLayoutProps) {
  const { account, principal } = useSignedIn();
  return <Columns key={(account ?? principal)?.id ?? ''} {...props} />;
}

function Columns({ app, recordId, presentation, canCreate }: BuiltinLayoutProps) {
  const client = useBuiltinClient();
  const navigate = useNavigate();
  const run = useRun();
  const [busy, withBusy] = useBusy();
  const { account, principal } = useSignedIn();
  const me = (account ?? principal)?.id ?? '';
  // Which new note is open; 0 for none. One that was cut off opens again by itself.
  const [draft, setDraft] = useState(() => (canCreate && !recordId && keptText(me) ? 1 : 0));
  const [shown, setShown] = useState(recordId); // The note on the page. It follows the address, after the question.
  const [gone, setGone] = useState<BuiltinRecord>(); // The open deleted note. It has no address.
  const [look, setLook] = useState(EVERYTHING);
  const [text, setText] = useState('');
  const [order, setOrder] = useState<RecordOrder>('changed');
  const [choosing, setChoosing] = useState(false);
  const [revision, setRevision] = useState(0);
  const [tagged, setTagged] = useState(0);
  const [leaving, setLeaving] = useState<Leaving>();
  const [saving, whileSaving] = useBusy();
  const handle = useRef<NoteHandle>(null);
  const search = useRef<HTMLInputElement>(null);
  const middle = useRef<HTMLElement>(null);
  const right = useRef<HTMLElement>(null);
  const sites = useSites();
  const counts = usePoll(() => countRecords(client, app.id), 0);

  const open = !!shown || !!draft || !!gone;
  const refresh = () => { setRevision((n) => n + 1); void counts.reload(); };
  const address = (id: string) => `${app.route}/records/${encodeURIComponent(id)}`;
  /** Do this now, or after asking what to do with changes that are not saved. */
  const leave = (go: () => void) => { if (handle.current?.unsaved) setLeaving({ go }); else go(); };
  const close = () => { setDraft(0); setGone(undefined); navigate(app.route); };
  const newNote = () => leave(() => { setGone(undefined); setDraft((n) => n + 1); navigate(app.route); });
  // "New note" from the menu bar: /apps/notes?new=1. The new note takes the question out of the address.
  const { search: asked } = useLocation();
  const wantsNew = canCreate && !recordId && new URLSearchParams(asked).has('new');
  // eslint-disable-next-line react-hooks/exhaustive-deps -- once for each time it is asked
  useEffect(() => { if (wantsNew) newNote(); }, [wantsNew]);
  const lookAt = (next: Look) => {
    setLook(next);
    setText(next.q);
    if (next.where !== 'deleted') setGone(undefined);
    else setChoosing(false);
  };

  // The address can change from anywhere: a note in the list, Back in the window or the browser, a link in another app.
  // The open note stays on the page until its text is saved or given up.
  useLayoutEffect(() => {
    if (recordId === shown) { setLeaving((now) => (now?.stay ? undefined : now)); return; }
    const go = () => { setShown(recordId); if (recordId) { setDraft(0); setGone(undefined); } };
    if (handle.current?.unsaved) setLeaving({ go, stay: () => navigate(shown ? address(shown) : app.route) });
    else go();
  // eslint-disable-next-line react-hooks/exhaustive-deps -- only a new address asks
  }, [recordId, shown]);
  useBeforeClose((shut) => { if (handle.current?.unsaved) { setLeaving({ go: shut }); return true; } return false; });
  useEffect(() => {
    const ask = (e: BeforeUnloadEvent) => { if (handle.current?.unsaved) e.preventDefault(); };
    window.addEventListener('beforeunload', ask);
    return () => window.removeEventListener('beforeunload', ask);
  }, []);
  // In a small window one column shows at a time; the focus follows it.
  const wasOpen = useRef(open);
  useEffect(() => {
    if (wasOpen.current === open) return;
    wasOpen.current = open;
    if (open && !middle.current?.offsetParent && !right.current?.contains(document.activeElement)) right.current?.focus();
    if (!open && !right.current?.offsetParent) middle.current?.focus();
  }, [open]);

  const keys = (e: KeyboardEvent<HTMLElement>) => {
    // Dialogs stand outside this window, but React still reports their keys here.
    if (e.defaultPrevented || !e.currentTarget.contains(e.target as Node) || typingIn(e.target)) return;
    if (canCreate && isKey('notes-new', e.nativeEvent)) { e.preventDefault(); newNote(); }
    else if (isKey('notes-find', e.nativeEvent)) { e.preventDefault(); search.current?.focus(); }
  };
  const stay = () => { setLeaving(undefined); leaving?.stay?.(); };
  const goOn = () => { handle.current?.drop(); setLeaving(undefined); leaving?.go(); };

  const title = [look.tag, look.place && (sites.data?.find((site) => site.id === look.place)?.name ?? look.place)].filter(Boolean).join(', ') || WHERE[look.where];
  const page: PageProps = { app, sites: sites.data ?? [], tagNames: counts.data?.tags.map((tag) => tag.id) ?? [], handle };
  const narrowed = look.q || look.tag || look.place;
  const empty = narrowed ? <><p role="status">No matching notes. Try a different word or look in all notes.</p><Button size="sm" onClick={() => lookAt(EVERYTHING)}>Show all notes</Button></>
    : look.where === 'shared' ? <p role="status">Nobody has shared a note with you yet.</p>
      : look.where === 'deleted' ? <p role="status">No deleted notes.</p>
        : <EmptyState icon={presentation.empty?.icon} title={presentation.empty?.title ?? 'No notes yet'}
          action={canCreate && <Button variant="primary" onClick={newNote}>{presentation.empty?.action ?? 'New note'}</Button>}>{presentation.empty?.hint}</EmptyState>;

  return <div className="notes" tabIndex={-1} onKeyDown={keys}>
    <h1 className="om-visually-hidden">{app.name}</h1>
    <div className="notes-columns" data-open={open || undefined}>
      <WhereToLook counts={counts} sites={sites} look={look} onLook={lookAt} title={title} />
      <section ref={middle} tabIndex={-1} className="notes-middle" aria-label="Notes list">
        <div className="notes-bar">
          <h2 className="notes-heading">{title}</h2>
          {canCreate && <Button size="sm" variant="primary" icon="plus" title={tip('New note', 'notes-new')} onClick={newNote}>New note</Button>}
        </div>
        <form className="notes-search" role="search" aria-label={`Search ${app.name}`} onSubmit={(e) => { e.preventDefault(); setLook({ ...look, q: text.trim() }); }}>
          <input ref={search} className="notes-field" aria-label="Search notes" placeholder="Search" title={tip('Search notes', 'notes-find')} type="search" maxLength={200} value={text}
            onChange={(e) => { setText(e.target.value); if (!e.target.value) setLook({ ...look, q: '' }); }} />
          <button type="submit" className="notes-tool" aria-label="Search" title="Search"><Icon name="search" size={18} /></button>
        </form>
        <div className="notes-bar">
          <select className="notes-field" aria-label="Order of the list" value={order} onChange={(e) => setOrder(e.target.value as RecordOrder)}>
            <option value="changed">{look.where === 'deleted' ? 'Last deleted' : 'Last changed'}</option>
            <option value="created">Created</option>
            <option value="title">Title</option>
          </select>
          {canCreate && look.where !== 'deleted' && <button type="button" className="notes-tool" aria-pressed={choosing} aria-label="Choose several notes" title="Choose several notes"
            onClick={() => setChoosing(!choosing)}><ListChecks size={18} aria-hidden="true" /></button>}
        </div>
        {keptNotes(me).filter((note) => note.id !== shown).map((note) => <p key={note.id} className="om-hint" role="status">
          “{note.title}” has changes that are not saved. <Link to={address(note.id)}>Open it</Link></p>)}
        <NoteList key={JSON.stringify([look, order])} app={app} look={look} order={order} revision={revision} openId={shown ?? gone?.id} choosing={choosing}
          onOpenDeleted={(note) => leave(() => { setDraft(0); setGone(note); navigate(app.route); })}
          onChanged={(ids, change) => {
            refresh();
            if (!shown || !ids.includes(shown)) return;
            if (change === 'delete') close();
            else setTagged((n) => n + 1);
          }}
          blocked={() => !!handle.current?.unsaved} empty={empty} />
      </section>
      <section ref={right} tabIndex={-1} className="notes-right" aria-label="Open note">
        <Button size="sm" variant="ghost" className="notes-back" onClick={() => leave(close)}><Icon name="chevron" className="dsk-flip" size={18} />Back to the list</Button>
        {shown ? <OpenNote key={`${shown} ${tagged}`} {...page} id={shown} readOnly={presentation.readOnly} onChanged={refresh} onDeleted={() => { close(); refresh(); }} />
          : gone ? <NotePage key={gone.id} {...page} record={gone} canEdit={false} onBringBack={() => { if (!busy) void withBusy(async () => {
            const back = await run(() => restoreRecord(client, app.id, gone.id, { version: gone.version }), 'Could not bring the note back');
            if (!back) return;
            lookAt(EVERYTHING);
            refresh();
            navigate(address(back.id));
          }); }} />
            : draft ? <NotePage key={draft} {...page} canEdit onUndo={() => setDraft(0)} onSaved={(row) => { refresh(); navigate(address(row.id)); }} />
              : <p className="om-hint notes-none">Choose a note to open it here.</p>}
      </section>
    </div>
    {leaving && <Dialog open title="Save your changes?" onClose={() => { if (!saving) stay(); }} actions={<>
      <Button disabled={saving} onClick={stay}>Keep writing</Button>
      <Button variant="danger" disabled={saving} onClick={goOn}>Do not save</Button>
      <Button variant="primary" busy={saving} onClick={() => void whileSaving(async () => {
        if (await handle.current?.save()) { refresh(); goOn(); } else stay();
      })}>Save note</Button>
    </>}>
      <p>The open note has changes that are not saved yet.</p>
    </Dialog>}
  </div>;
}
