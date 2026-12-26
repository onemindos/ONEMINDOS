// SPDX-License-Identifier: Apache-2.0
import { useId, useRef, useState, type ComponentType, type FormEvent, type ReactNode, type RefObject } from 'react';
import { uuid4 } from '@onemind/sdk';
import { Link, useNavigate } from 'react-router';
import { Button, Card, Dialog, EmptyState, PageHeader, type IconName } from '@onemind/ui';
import { usePoll } from '../lib/hooks';
import { Load, useBusy, useRun } from '../pages/parts';
import { useSignedIn } from '../session';
import { href } from '../shell/routes';
import { recordingNoteAttachment } from './recorder/attachment';
import './records.css';
import {
  createRecord, deleteRecord, getRecord, listRecords, recordHistory, requestRecordChange, updateRecord, useBuiltinClient,
  type BuiltinApp, type BuiltinRecord, type RecordInput,
} from './registry';

type Client = ReturnType<typeof useBuiltinClient>;

/** What an app that lays out its own list and open record is given. */
export interface BuiltinLayoutProps {
  app: BuiltinApp;
  recordId?: string;
  presentation: BuiltinRecordPresentation;
  canCreate: boolean;
}

export interface BuiltinRecordPresentation {
  label?: string;
  /** Draws the whole app instead of the shared list, form and record page. */
  Layout?: ComponentType<BuiltinLayoutProps>;
  readOnly?: boolean;
  titleLabel?: string;
  /** The list. `onNew` opens the app's own create form; it is absent when the person may not create. */
  List?: ComponentType<{ app: BuiltinApp; onNew?: () => void }>;
  /** One line under each title in the list, in plain words (a preview, a phone number, a count). */
  subtitle?: (record: BuiltinRecord) => string | undefined;
  /** A small badge on the right of a list row. */
  badge?: (record: BuiltinRecord) => string | undefined;
  /** Shown instead of a bare "No records yet": why it is empty and one clear first action. */
  empty?: { icon?: IconName; title: string; hint: string; action: string };
  /** `grid` draws the list as cards side by side (boards, contacts); the default is one row per record. */
  layout?: 'rows' | 'grid';
  Screen?: ComponentType<{ app: BuiltinApp }>;
  Body?: ComponentType<{ record: BuiltinRecord }>;
  HistoryBody?: ComponentType<{ record: BuiltinRecord }>;
  BodyField?: ComponentType<{ id: string; record?: BuiltinRecord }>;
  encodeBody?: (fields: FormData) => string;
  Place?: ComponentType<{ placeId: string }>;
  PlaceField?: ComponentType<{ id: string; value?: string | null; label?: string }>;
  filterByPlaceAndTag?: boolean;
  Detail?: ComponentType<{ record: BuiltinRecord; canEdit: boolean }>;
}

interface ScreenProps { app: BuiltinApp; recordId?: string; presentation?: BuiltinRecordPresentation; header?: boolean }

export function BuiltinAppScreen({ app, recordId, presentation = {}, header = true }: ScreenProps) {
  const { List, Screen, label = 'record' } = presentation;
  const client = useBuiltinClient();
  const navigate = useNavigate();
  const { account, principal } = useSignedIn();
  const who = account ?? principal;
  const [draft, setDraft] = useState(false);
  const canCreate = !presentation.readOnly && who?.kind === 'person' && who.role !== 'guest';
  if (Screen) return <Screen app={app} />;
  if (app.state !== 'records') return <>
    <PageHeader title={app.name} />
    <EmptyState icon="apps" title={`${app.name} is unavailable on this hub`}>
      {app.description}
    </EmptyState>
  </>;
  if (presentation.Layout) return <presentation.Layout app={app} recordId={recordId} presentation={presentation} canCreate={canCreate} />;
  return <div className="dash-stack">
    {header && <PageHeader title={app.name} />}
    {recordId ? <RecordDetails key={recordId} app={app} client={client} id={recordId} presentation={presentation} /> : <>
      {canCreate && <div><Button disabled={draft} onClick={() => setDraft(true)}>New {label}</Button></div>}
      {draft && <RecordEditor app={app} client={client} presentation={presentation} onCancel={() => setDraft(false)} onSave={(saved) => {
        setDraft(false);
        navigate(`${app.route}/records/${encodeURIComponent(saved.id)}`);
      }} />}
      {List ? <List app={app} onNew={canCreate ? () => setDraft(true) : undefined} />
        : <BuiltinRecordList app={app} presentation={presentation} onNew={canCreate ? () => setDraft(true) : undefined} />}
    </>}
  </div>;
}

export function BuiltinRecordList({ app, label: given, presentation = {}, onNew }: {
  app: BuiltinApp; label?: string; presentation?: BuiltinRecordPresentation; onNew?: () => void;
}) {
  const client = useBuiltinClient();
  const { filterByPlaceAndTag, PlaceField } = presentation;
  const label = presentation.label ?? given ?? 'record';
  const [{ q, place, tag }, setSearch] = useState({ q: '', place: '', tag: '' });
  const placeId = useId();
  return <>
    <form className="dash-search" role="search" aria-label={`Search ${app.name}`} onSubmit={(e) => {
      e.preventDefault();
      const fields = new FormData(e.currentTarget);
      setSearch({ q: String(fields.get('q') ?? '').trim(), place: String(fields.get('place') ?? ''),
        tag: String(fields.get('tag') ?? '').trim() });
    }}>
      <input aria-label={`Search ${label}s`} className="om-input" name="q" type="search" maxLength={200} />
      {filterByPlaceAndTag && <>
        {PlaceField && <PlaceField id={placeId} label="Filter by place" />}
        <input aria-label="Filter by tag" className="om-input" name="tag" type="search" maxLength={64} />
      </>}
      <Button type="submit">Search</Button>
    </form>
    <RecordPages key={JSON.stringify([q, place, tag])} load={(cursor) => listRecords(client, app.id, q, cursor, { place, tag })} label={`${app.name} ${label}s`}>
      {(records) => records.length
        ? <ul className={`builtin-rows${presentation.layout === 'grid' ? ' builtin-grid' : ''}`}>{records.map((record) => <li key={record.id} className="builtin-row">
          <span className="builtin-row-main">
            <Link className="builtin-row-link" to={`${app.route}/records/${encodeURIComponent(record.id)}`}>{record.title}</Link>
            {presentation.subtitle?.(record) && <span className="builtin-row-sub">{presentation.subtitle(record)}</span>}
          </span>
          <span className="builtin-row-side">
            {presentation.badge?.(record) && <span className="builtin-row-badge">{presentation.badge(record)}</span>}
            <time dateTime={record.updated_at}>{new Date(record.updated_at).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })}</time>
          </span>
        </li>)}</ul>
        : q || place || tag ? <p role="status">No matching {label}s. Try a different word or clear the filters.</p>
          : <EmptyState icon={presentation.empty?.icon ?? 'apps'} title={presentation.empty?.title ?? `No ${label}s yet`}
            action={onNew && <Button variant="primary" onClick={onNew}>{presentation.empty?.action ?? `New ${label}`}</Button>}>
            {presentation.empty?.hint ?? `Your ${label}s will appear here once you add one.`}
          </EmptyState>}
    </RecordPages>
  </>;
}

type PageLoader = (cursor?: string) => Promise<{ records: BuiltinRecord[]; next?: string }>;

function RecordPages(props: { load: PageLoader; label: string; children: (rows: BuiltinRecord[]) => ReactNode }) {
  const [cursors, setCursors] = useState<string[]>([]);
  const cursor = cursors.at(-1);
  return <RecordPage key={cursor ?? ''} {...props} cursor={cursor}
    back={cursor ? () => setCursors(cursors.slice(0, -1)) : undefined}
    forward={(next) => setCursors([...cursors, next])} />;
}

function RecordPage({ load, label, children, cursor, back, forward }: {
  load: PageLoader; label: string; children: (rows: BuiltinRecord[]) => ReactNode;
  cursor?: string; back?: () => void; forward: (next: string) => void;
}) {
  const res = usePoll(() => load(cursor), 0);
  return <Load res={res} what={label}>{({ records, next }) => <>
    {children(records)}
    {(back || next) && <div className="dash-row">
      <Button disabled={!back} onClick={back}>Previous page</Button>
      <Button disabled={!next} onClick={() => { if (next) forward(next); }}>Next page</Button>
    </div>}
  </>}</Load>;
}

function PlainBody({ record }: { record: BuiltinRecord }) {
  const audio = record.kind === 'note' && record.tags?.includes('recording') ? recordingNoteAttachment(record.body) : undefined;
  return <p style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>
    {audio ? <>{audio.text}<a href={audio.href} target="_self">Play recording</a></> : record.body}
  </p>;
}

function RecordDetails({ app, client, id, presentation }: {
  app: BuiltinApp; client: Client; id: string; presentation: BuiltinRecordPresentation;
}) {
  const { Body = PlainBody, HistoryBody = Body, Detail, Place, label = 'record' } = presentation;
  const res = usePoll(() => getRecord(client, app.id, id), 0);
  const { account, principal } = useSignedIn();
  const person = account ?? principal;
  const [editing, setEditing] = useState(false);
  const [history, setHistory] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const deleteRequest = useRef<DeleteRequest>(undefined);
  const navigate = useNavigate();
  return <>
    <Link to={app.route}>All {label}s</Link>
    <Load res={res} what={label}>{(record) => {
      const canEdit = !presentation.readOnly && person?.kind === 'person' && person.role !== 'guest' && person.id === record.author;
      return editing
        ? <RecordEditor app={app} client={client} record={record} presentation={presentation} onCancel={() => { setEditing(false); void res.reload(); }}
          onSave={() => { setEditing(false); void res.reload(); }} />
        : <Card title={record.title} as="section">
          <Body record={record} />
          {Detail && <Detail record={record} canEdit={canEdit} />}
          {!!record.tags?.length && <p>Tags · {record.tags.join(', ')}</p>}
          {record.place_id && Place && <Place placeId={record.place_id} />}
          {(record.node_id || (record.place_id && !Place)) && <details>
            <summary>Advanced details</summary>
            {record.place_id && !Place && <p>Place · {record.place_id}</p>}
            {record.node_id && <p>Device · {record.node_id}</p>}
          </details>}
          <div className="dash-row">
            {canEdit && <Button onClick={() => setEditing(true)}>Edit {label}</Button>}
            <Button aria-expanded={history} onClick={() => setHistory(!history)}>{history ? 'Hide history' : 'Show history'}</Button>
            {canEdit && <Button variant="danger" onClick={() => setDeleting(true)}>Delete {label}</Button>}
          </div>
          {history && <RecordHistory app={app} client={client} id={id} Body={HistoryBody} />}
          {deleting && <DeleteRecordDialog app={app} client={client} record={record} request={deleteRequest} label={label} onClose={() => setDeleting(false)} onDeleted={() => navigate(app.route)} />}
        </Card>;
    }}</Load>
  </>;
}

/** The request to Approvals. The page keeps it, so a second try after a lost answer and Cancel is still the same request. */
export type DeleteRequest = { version: number; key: string } | undefined;

/** Ask before deleting; an owner may send the request to Approvals instead. */
export function DeleteRecordDialog({ app, client, record, request, label, onClose, onDeleted }: {
  app: BuiltinApp; client: Client; record: BuiltinRecord; request: RefObject<DeleteRequest>; label: string; onClose: () => void; onDeleted: () => void;
}) {
  const { account, principal } = useSignedIn();
  const person = account ?? principal;
  const [busy, withBusy] = useBusy();
  const run = useRun();
  const navigate = useNavigate();
  return <Dialog open title={`Delete ${label}?`} onClose={() => { if (!busy) onClose(); }} actions={<>
    <Button disabled={busy} onClick={onClose}>Cancel</Button>
    {person?.role === 'owner' && <Button disabled={busy} onClick={() => void withBusy(async () => {
      if (request.current?.version !== record.version) request.current = { version: record.version, key: uuid4() };
      const { key } = request.current;
      const action = await run(() => requestRecordChange(client, app.id, {
        change: 'delete', record_id: record.id, version: record.version,
      }, key), 'Could not request deletion');
      if (action) navigate(href.approval(action.id));
    })}>Send to Approvals</Button>}
    <Button variant="danger" busy={busy} onClick={() => void withBusy(async () => {
      await run(async () => {
        await deleteRecord(client, app.id, record.id, record.version);
        onDeleted();
      }, `Could not delete ${label}`);
    })}>Delete</Button>
  </>}>
    <p>{record.title} will leave the app’s {label} list.</p>
  </Dialog>;
}

function RecordHistory({ app, client, id, Body }: {
  app: BuiltinApp; client: Client; id: string; Body: ComponentType<{ record: BuiltinRecord }>;
}) {
  return <RecordPages load={(cursor) => recordHistory(client, app.id, id, cursor)} label="Record history">
    {(history) => <ol>{history.map((record) => <li key={record.version}>
      <details><summary>Version {record.version} · {new Date(record.updated_at).toLocaleString()}</summary>
        <p>{record.title}</p><Body record={record} />
      </details>
    </li>)}</ol>}
  </RecordPages>;
}

/** Save an item: a new one once, however often the button is pressed, and an open one only over the version it was opened at. */
export function useRecordSave(app: BuiltinApp, client: Client, noun: string, record?: BuiltinRecord) {
  const run = useRun();
  const [busy, withBusy] = useBusy();
  const attempt = useRef<{ input: string; key: string } | undefined>(undefined);
  const save = async (read: () => RecordInput) => {
    let saved: BuiltinRecord | undefined;
    await withBusy(async () => {
      saved = await run(async () => {
        const payload = read();
        const input = JSON.stringify(payload);
        if (attempt.current?.input !== input) attempt.current = { input, key: uuid4() };
        return record ? updateRecord(client, app.id, record.id, { ...payload, version: record.version })
          : createRecord(client, app.id, payload, attempt.current.key);
      }, `Could not save ${noun}`);
    });
    return saved;
  };
  return [busy, save] as const;
}

function RecordEditor({ app, client, record, presentation, onCancel, onSave }: {
  app: BuiltinApp;
  client: Client;
  record?: BuiltinRecord;
  presentation: BuiltinRecordPresentation;
  onCancel: () => void;
  onSave: (record: BuiltinRecord) => void;
}) {
  const label = useId();
  const { BodyField, PlaceField, encodeBody, label: noun = 'record' } = presentation;
  const [busy, saveRecord] = useRecordSave(app, client, noun, record);
  const save = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const text = (field: string) => String(data.get(field) ?? '').trim();
    void saveRecord(() => ({
      kind: text('kind'), title: text('title'), body: encodeBody ? encodeBody(data) : String(data.get('body') ?? ''),
      place_id: text('place') || null, node_id: text('node') || null,
      tags: text('tags').split(',').map((tag) => tag.trim()).filter(Boolean),
      shared_roles: app.roles.filter((role) => data.getAll('shared').includes(role)),
      shared_agents: text('agents').split(',').map((agent) => agent.trim()).filter(Boolean),
    })).then((saved) => { if (saved) onSave(saved); });
  };
  return <Card title={record ? `Edit ${noun}` : `New ${noun}`} as="section">
    <form className="dash-form" onSubmit={save}>
      {app.kinds.length > 1 ? <>
        <label htmlFor={`${label}-kind`}>Kind</label>
        <select id={`${label}-kind`} className="om-input" name="kind" defaultValue={record?.kind} required>
          {app.kinds.map((kind) => <option key={kind} value={kind}>{kind}</option>)}
        </select>
      </> : <input type="hidden" name="kind" value={app.kinds[0] ?? ''} />}
      <label htmlFor={`${label}-title`}>{presentation?.titleLabel ?? "Title"}</label>
      <input id={`${label}-title`} className="om-input" name="title" maxLength={200} defaultValue={record?.title} required />
      {BodyField ? <BodyField id={`${label}-body`} record={record} /> : <>
        <label htmlFor={`${label}-body`}>{app.id === 'notes' ? 'Markdown' : 'Body'}</label>
        <textarea id={`${label}-body`} className="om-input" name="body" rows={6} maxLength={65_536} defaultValue={record?.body} />
      </>}
      <details className="builtin-advanced" open={!!(record?.place_id || record?.node_id || record?.tags?.length || record?.shared_roles?.length || record?.shared_agents?.length)}>
        <summary>Advanced: place, tags and sharing</summary>
        {PlaceField ? <PlaceField id={`${label}-place`} value={record?.place_id} /> : <>
          <label htmlFor={`${label}-place`}>Place</label>
          <input id={`${label}-place`} className="om-input" name="place" maxLength={100} defaultValue={record?.place_id ?? ''} />
        </>}
        <label htmlFor={`${label}-node`}>Device</label>
        <input id={`${label}-node`} className="om-input" name="node" maxLength={100} defaultValue={record?.node_id ?? ''} />
        <label htmlFor={`${label}-tags`}>Tags (comma separated)</label>
        <input id={`${label}-tags`} className="om-input" name="tags" defaultValue={record?.tags?.join(', ')} />
        <fieldset>
          <legend>Share with roles</legend>
          {app.roles.map((role) => <label key={role}>
            <input name="shared" type="checkbox" value={role} defaultChecked={record?.shared_roles?.includes(role)} /> {role}{' '}
          </label>)}
        </fieldset>
        <label htmlFor={`${label}-agents`}>Share with AI agents (agent IDs, comma separated)</label>
        <input id={`${label}-agents`} className="om-input" name="agents" defaultValue={record?.shared_agents?.join(', ')} />
      </details>
      <div className="dash-row">
        <Button disabled={busy} onClick={onCancel}>Cancel</Button>
        <Button variant="primary" type="submit" busy={busy}>Save {noun}</Button>
      </div>
    </form>
  </Card>;
}
