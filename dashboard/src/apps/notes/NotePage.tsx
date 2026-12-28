// SPDX-License-Identifier: Apache-2.0
// One note as a page: a quiet row of tools, the date, the title and the text, all written in place.
import { AddToHomeButton } from '../../screens/home/AddToHome';
import { useEffect, useImperativeHandle, useLayoutEffect, useRef, useState, type ClipboardEvent, type DragEvent, type KeyboardEvent, type MouseEvent, type RefObject } from 'react';
import type { components } from '@onemind/sdk';
import { Button, Icon, useToast } from '@onemind/ui';
import { Bold, Copy, Download, Heading, History, Italic, Link2, List, ListChecks, ListOrdered, Quote, Users, type LucideIcon } from 'lucide-react';
import { useSignedIn } from '../../session';
import { DeleteRecordDialog, useRecordSave, type DeleteRequest } from '../BuiltinAppScreen';
import { useBuiltinClient, type BuiltinApp, type BuiltinRecord, type RecordInput } from '../registry';
import { Attachments, download, type FileDoor } from './Attachments';
import { Chips } from './Chips';
import { forget, keep, keptText } from './kept';
import { isKey, tip } from './keys';
import { NoteHistory } from './NoteHistory';
import { NoteText } from './NoteText';
import { countWords, mark, nextItem, tick, type Change, type Mark } from './writing';

export type Site = components['schemas']['GeoSite'];
type Fields = Required<RecordInput>;

/** What the layout asks before the page goes away. `drop` gives the changes up, so nothing asks about them or keeps them. */
export interface NoteHandle { readonly unsaved: boolean; save: () => Promise<BuiltinRecord | undefined>; drop: () => void }

const BAR: { kind: Mark; label: string; icon: LucideIcon; key?: 'notes-bold' | 'notes-italic' }[] = [
  { kind: 'heading', label: 'Heading', icon: Heading },
  { kind: 'bold', label: 'Bold', icon: Bold, key: 'notes-bold' },
  { kind: 'italic', label: 'Italic', icon: Italic, key: 'notes-italic' },
  { kind: 'bullets', label: 'Bulleted list', icon: List },
  { kind: 'numbers', label: 'Numbered list', icon: ListOrdered },
  { kind: 'checks', label: 'Checklist', icon: ListChecks },
  { kind: 'quote', label: 'Quote', icon: Quote },
  { kind: 'link', label: 'Link', icon: Link2 },
];

function Tool({ label, title = label, icon: Glyph, ...rest }: { label: string; title?: string; icon: LucideIcon; onClick: () => void; 'aria-expanded'?: boolean }) {
  return <button type="button" className="notes-tool" aria-label={label} title={title} {...rest}><Glyph size={18} aria-hidden="true" /></button>;
}

/** One kind of line end, the one a text field counts by. A note from the API, the command line or an agent can have another. */
const fieldsOf = (app: BuiltinApp, record?: BuiltinRecord): Fields => ({
  kind: record?.kind ?? app.kinds[0] ?? 'note', title: record?.title ?? '', body: (record?.body ?? '').replace(/\r\n?/g, '\n'),
  place_id: record?.place_id ?? null, node_id: record?.node_id ?? null, tags: record?.tags ?? [],
  shared_roles: record?.shared_roles ?? [], shared_agents: record?.shared_agents ?? [],
});
const moment = (iso: string) => new Date(iso).toLocaleString(undefined, { dateStyle: 'long', timeStyle: 'short' });

export function NotePage({ app, record, canEdit, sites, tagNames, handle, onSaved, onUndo, onDeleted, onRestored, onBringBack }: {
  app: BuiltinApp;
  /** Absent for a new note. */
  record?: BuiltinRecord;
  canEdit: boolean;
  sites: Site[];
  tagNames: string[];
  handle?: RefObject<NoteHandle | null>;
  onSaved?: (record: BuiltinRecord) => void;
  onUndo?: () => void;
  onDeleted?: () => void;
  onRestored?: (record: BuiltinRecord) => void;
  /** Given for a deleted note, which can only be read and brought back. */
  onBringBack?: () => void;
}) {
  const client = useBuiltinClient();
  const toast = useToast();
  const { account, principal } = useSignedIn();
  const me = (account ?? principal)?.id ?? '';
  const id = record?.id;
  // Text that was kept goes on from the version it was written over, so a newer one is never written over unseen.
  const [kept, setKept] = useState(() => (canEdit ? keptText(me, id) : undefined));
  const [fields, setFields] = useState<Fields>(() => kept?.fields ?? fieldsOf(app, record));
  const [stored, setStored] = useState(() => JSON.stringify(fieldsOf(app, kept?.record ?? record)));
  const [wasSaved, setWasSaved] = useState(false);
  const [reading, setReading] = useState(!canEdit || (!!record?.body && !kept));
  const [open, setOpen] = useState<'history' | 'sharing' | undefined>();
  const [deleting, setDeleting] = useState(false);
  const deleteRequest = useRef<DeleteRequest>(undefined);
  const [busy, saveRecord] = useRecordSave(app, client, 'note', kept?.record ?? record);
  const form = useRef<HTMLFormElement>(null);
  const title = useRef<HTMLInputElement>(null);
  const area = useRef<HTMLTextAreaElement>(null);
  const door = useRef<FileDoor>(null);
  const [over, setOver] = useState(false); // A file is held over the note.
  const select = useRef<[number, number] | undefined>(undefined);
  const dropped = useRef(false);
  const set = (change: Partial<Fields>) => { dropped.current = false; setFields((now) => ({ ...now, ...change })); };
  const drop = () => { dropped.current = true; };
  const unsaved = canEdit && JSON.stringify(fields) !== stored;

  const store = async (wanted: Fields) => {
    const saved = await saveRecord(() => wanted);
    if (saved) { setStored(JSON.stringify(wanted)); setKept(undefined); setWasSaved(true); }
    return saved;
  };
  const save = async () => {
    if (busy) return undefined;
    if (form.current?.reportValidity()) return store(fields);
    toast.show({ tone: 'warn', title: 'Give the note a title first' });
    return undefined;
  };
  const saveHere = async () => {
    const saved = await save();
    if (!saved) return;
    if (!record) drop(); // The page of the saved note takes over.
    onSaved?.(saved);
  };
  useImperativeHandle(handle, () => ({ get unsaved() { return unsaved && !dropped.current; }, save, drop }));
  const left = useRef<() => void>(undefined);
  left.current = () => { if (unsaved && !dropped.current) keep(me, { fields, record: kept?.record ?? record }); };
  useEffect(() => { forget(me, id); return () => left.current?.(); }, [me, id]);

  // The cursor goes where a writing tool or the change to writing wants it.
  useLayoutEffect(() => {
    if (!select.current || !area.current) return;
    area.current.focus();
    area.current.setSelectionRange(...select.current);
    select.current = undefined;
  }, [fields.body, reading]);

  const write = () => { select.current = [fields.body.length, fields.body.length]; setReading(false); };
  const apply = (change: Change) => {
    const el = area.current;
    if (!el) return;
    el.focus();
    el.setSelectionRange(change.from, change.to);
    // Typed for the person, so the browser's own undo takes it back.
    const typed = typeof document.execCommand === 'function'
      && (change.insert ? document.execCommand('insertText', false, change.insert) : document.execCommand('delete'));
    if (typed) el.setSelectionRange(change.start, change.end);
    else {
      select.current = [change.start, change.end];
      set({ body: fields.body.slice(0, change.from) + change.insert + fields.body.slice(change.to) });
    }
  };
  const put = (kind: Mark) => { if (area.current) apply(mark(fields.body, area.current.selectionStart, area.current.selectionEnd, kind)); };
  const keys = (e: KeyboardEvent) => {
    if (!canEdit || e.nativeEvent.isComposing) return;
    const writing = e.target === area.current;
    if (isKey('notes-save', e.nativeEvent)) { e.preventDefault(); void saveHere(); }
    else if (writing && isKey('notes-bold', e.nativeEvent)) { e.preventDefault(); put('bold'); }
    else if (writing && isKey('notes-italic', e.nativeEvent)) { e.preventDefault(); put('italic'); }
    else if (e.target === title.current && e.key === 'Enter') {
      e.preventDefault(); // On to the text, as on paper; saving is Ctrl/⌘ Enter or the button.
      if (area.current) area.current.focus(); else write();
    } else if (writing && e.key === 'Enter' && !e.shiftKey && !e.altKey && area.current!.selectionStart === area.current!.selectionEnd) {
      const next = nextItem(fields.body, area.current!.selectionStart);
      if (next) { e.preventDefault(); apply(next); }
    }
  };
  const tickLine = (line: number) => {
    if (busy) return;
    const wanted = { ...fields, body: tick(fields.body, line) };
    setFields(wanted);
    // A tick alone is saved at once. With other changes open it waits for their "Save note".
    if (!unsaved) void store(wanted).then((saved) => { if (saved) onSaved?.(saved); });
  };
  const startWriting = (e: MouseEvent) => {
    if (!(e.target as Element).closest('a, input') && !window.getSelection()?.toString()) write();
  };
  const take = (files: File[]) => {
    if (!files.length) return;
    if (door.current && canEdit) door.current.add(files);
    else toast.show({ tone: 'warn', title: 'The file was not added', body: !canEdit ? 'Only the person who wrote this note can add files to it.' : record ? 'The files of this note are still loading. Try again in a moment.' : 'Save the note first, then add the file.' });
  };
  const paste = (e: ClipboardEvent) => {
    const files = [...e.clipboardData.files];
    // Text copied from a document brings a picture of itself along; then the text is meant.
    const text = e.clipboardData.types.includes('text/plain') && e.clipboardData.types.some((type) => type === 'text/html' || type === 'text/rtf');
    if (!files.length || text) return;
    e.preventDefault();
    take(files);
  };
  const holds = (e: DragEvent) => e.dataTransfer.types.includes('Files');
  const plain = `${fields.title}\n\n${fields.body}`;
  const copy = () => {
    const refused = () => toast.show({ tone: 'bad', title: 'Could not copy', body: 'The browser refused the clipboard.' });
    if (!navigator.clipboard) refused();
    else void navigator.clipboard.writeText(plain).then(() => toast.show({ tone: 'ok', title: 'Note copied as text' }), refused);
  };
  const creating = busy && !record; // What is written or chosen while a new note is being made would stay behind.
  const placeName = sites.find((site) => site.id === fields.place_id)?.name ?? fields.place_id;

  return <div className="notes-sheet" data-history={open === 'history' || undefined} data-over={(over && canEdit) || undefined} onPaste={paste}
    onDragOver={(e) => { if (holds(e)) { e.preventDefault(); e.dataTransfer.dropEffect = canEdit ? 'copy' : 'none'; setOver(true); } }}
    onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOver(false); }}
    onDrop={(e) => { setOver(false); if (holds(e)) { e.preventDefault(); take([...e.dataTransfer.files]); } }}>
    <div className="notes-paper">
      <form ref={form} className="notes-form" aria-label={record ? 'Note' : 'New note'} onKeyDown={keys} onSubmit={(e) => { e.preventDefault(); void saveHere(); }}>
        <div className="notes-bar notes-tools">
          {canEdit && (reading ? <Button size="sm" onClick={write}>Write</Button> : <>
            <span role="group" aria-label="Writing tools" className="notes-toolset">
              {BAR.map(({ kind, label, icon, key }) => <Tool key={kind} label={label} title={key ? tip(label, key) : label} icon={icon} onClick={() => put(kind)} />)}
            </span>
            <Button size="sm" onClick={() => setReading(true)}>Read</Button>
          </>)}
          <span className="notes-toolset notes-toolset-end">
            {record && !onBringBack && <Tool label="Earlier versions" icon={History} aria-expanded={open === 'history'} onClick={() => setOpen(open === 'history' ? undefined : 'history')} />}
            {canEdit && <Tool label="Sharing and device" icon={Users} aria-expanded={open === 'sharing'} onClick={() => setOpen(open === 'sharing' ? undefined : 'sharing')} />}
            {record && !onBringBack && <AddToHomeButton target={{ kind: 'note', id: record.id }} />}
            {record && <Tool label="Copy as text" icon={Copy} onClick={copy} />}
            {record && <Tool label="Download" title="Download as a Markdown file" icon={Download}
              onClick={() => download(`${fields.title.replace(/[\\/:*?"<>|\p{Cc}]+/gu, ' ').trim() || 'Note'}.md`, plain, 'text/markdown')} />}
            {canEdit && record && <button type="button" className="notes-tool" aria-label="Delete note" title="Delete note" onClick={() => setDeleting(true)}><Icon name="trash" size={18} /></button>}
          </span>
          {onBringBack && <Button size="sm" variant="primary" onClick={onBringBack}>Bring back</Button>}
          {canEdit && <span className="notes-toolset">
            <span className="om-hint" role="status">{busy ? '' : unsaved ? (kept ? 'Kept for you, not saved yet' : 'Not saved yet') : wasSaved ? 'Saved' : ''}</span>
            {(unsaved || !record) && <Button size="sm" disabled={busy} onClick={() => { drop(); onUndo?.(); }}>{record ? 'Undo changes' : 'Cancel'}</Button>}
            <Button size="sm" variant="primary" type="submit" busy={busy} disabled={!unsaved} title={tip('Save note', 'notes-save')}>Save note</Button>
          </span>}
        </div>

        <fieldset className="notes-about" role="presentation" disabled={creating}>
        {open === 'sharing' && <div className="notes-sharing">
          <fieldset>
            <legend>Share with roles</legend>
            {app.roles.map((role) => <label key={role}>
              <input type="checkbox" checked={fields.shared_roles.includes(role)}
                onChange={(e) => set({ shared_roles: app.roles.filter((one) => (one === role ? e.target.checked : fields.shared_roles.includes(one))) })} /> {role}
            </label>)}
          </fieldset>
          <div className="notes-bar"><span>AI agents</span><Chips label="Shared with AI agents" noun="an agent ID" values={fields.shared_agents} maxLength={100} onChange={(shared_agents) => set({ shared_agents })} /></div>
          <label className="notes-bar">Device <input className="notes-field" maxLength={100} value={fields.node_id ?? ''} onChange={(e) => set({ node_id: e.target.value || null })} /></label>
        </div>}

        {(canEdit || fields.tags.length > 0 || fields.place_id) && <div className="notes-bar">
          {canEdit ? <>
            <Chips label="Tags" noun="a tag" values={fields.tags} maxLength={64} suggestions={tagNames} onChange={(tags) => set({ tags })} />
            <select className="notes-field" aria-label="Place" value={fields.place_id ?? ''} onChange={(e) => set({ place_id: e.target.value || null })}>
              <option value="">No place</option>
              {fields.place_id && !sites.some((site) => site.id === fields.place_id) && <option value={fields.place_id}>{fields.place_id}</option>}
              {sites.map((site) => <option key={site.id} value={site.id}>{site.name}</option>)}
            </select>
          </> : <>
            {fields.tags.map((tag) => <span key={tag} className="notes-chip">{tag}</span>)}
            {placeName && <span className="om-hint">Place · {placeName}</span>}
          </>}
        </div>}
        </fieldset>

        {record && <time className="notes-date" dateTime={record.updated_at}>{moment(record.updated_at)}</time>}
        {canEdit ? <input ref={title} className="notes-title" aria-label="Title" placeholder="Title" maxLength={200} required readOnly={creating} autoFocus={!record}
          value={fields.title} onChange={(e) => set({ title: e.target.value })} />
          : <h2 className="notes-title">{fields.title}</h2>}
        {reading ? <div className={canEdit ? 'notes-text notes-text-open' : 'notes-text'} onClick={canEdit ? startWriting : undefined}>
          {fields.body ? <NoteText body={fields.body} tags={fields.tags} onTick={canEdit ? tickLine : undefined} /> : <p className="om-hint">No text yet.</p>}
        </div> : <textarea ref={area} className="notes-text notes-writing" aria-label="Text" placeholder="Write here" rows={14} maxLength={65_536} readOnly={creating}
          value={fields.body} onChange={(e) => set({ body: e.target.value })} />}
      </form>
      {record && !onBringBack ? <Attachments record={record} canEdit={canEdit} door={door} />
        : !record && <p className="om-hint">Files and pictures can be added once the note is saved.</p>}
      <p className="notes-foot">
        <span>{countWords(fields.body)} {countWords(fields.body) === 1 ? 'word' : 'words'}</span>
        {record && <><span>Created {moment(record.created_at)}</span><span>{record.deleted ? 'Deleted' : 'Changed'} {moment(record.updated_at)}</span></>}
        {record && !canEdit && !onBringBack && <span>Written by {record.author}</span>}
      </p>
    </div>
    {record && open === 'history' && <NoteHistory app={app} record={record} canRestore={canEdit} unsaved={unsaved}
      onRestored={(row) => onRestored?.(row)} onClose={() => setOpen(undefined)} />}
    {record && deleting && <DeleteRecordDialog app={app} client={client} record={record} request={deleteRequest} label="note" onClose={() => setDeleting(false)} onDeleted={() => { drop(); onDeleted?.(); }} />}
  </div>;
}
