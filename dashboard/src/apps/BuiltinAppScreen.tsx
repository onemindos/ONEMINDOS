// SPDX-License-Identifier: Apache-2.0
import { useId, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { uuid4 } from '@onemind/sdk';
import { Link, useNavigate } from 'react-router';
import { Button, Card, Dialog, EmptyState, PageHeader } from '@onemind/ui';
import { usePoll } from '../lib/hooks';
import { Load, useBusy, useRun } from '../pages/parts';
import { useSignedIn } from '../session';
import { href } from '../shell/routes';
import {
  createRecord, deleteRecord, getRecord, listRecords, recordHistory, requestRecordChange, updateRecord, useBuiltinClient,
  type BuiltinApp, type BuiltinRecord, type RecordInput,
} from './registry';

type Client = ReturnType<typeof useBuiltinClient>;

export function BuiltinAppScreen({ app, recordId }: { app: BuiltinApp; recordId?: string }) {
  const client = useBuiltinClient();
  const navigate = useNavigate();
  const { account, principal } = useSignedIn();
  const who = account ?? principal;
  const [draft, setDraft] = useState(false);
  const canCreate = who?.kind === 'person' && who.role !== 'guest';
  if (app.state !== 'records') return <>
    <PageHeader title={app.name} />
    <EmptyState icon="apps" title={`${app.name} is unavailable on this hub`}>
      {app.description}
    </EmptyState>
  </>;
  return <div className="dash-stack">
    <PageHeader title={app.name} />
    {recordId ? <RecordDetails key={recordId} app={app} client={client} id={recordId} /> : <>
      {canCreate && <div><Button disabled={draft} onClick={() => setDraft(true)}>New record</Button></div>}
      {draft && <RecordEditor app={app} client={client} onCancel={() => setDraft(false)} onSave={(saved) => {
        setDraft(false);
        navigate(`${app.route}/records/${encodeURIComponent(saved.id)}`);
      }} />}
      <RecordList app={app} client={client} />
    </>}
  </div>;
}

function RecordList({ app, client }: { app: BuiltinApp; client: Client }) {
  const [q, setQ] = useState('');
  return <>
    <form className="dash-search" role="search" aria-label={`Search ${app.name}`} onSubmit={(e) => {
      e.preventDefault();
      setQ(String(new FormData(e.currentTarget).get('q') ?? '').trim());
    }}>
      <input aria-label="Search records" className="om-input" name="q" type="search" maxLength={200} />
      <Button type="submit">Search</Button>
    </form>
    <RecordPages key={q} load={(cursor) => listRecords(client, app.id, q, cursor)} label={`${app.name} records`}>
      {(records) => records.length
        ? <ul>{records.map((record) => <li key={record.id}>
          <Link to={`${app.route}/records/${encodeURIComponent(record.id)}`}>{record.title}</Link>
        </li>)}</ul>
        : <p role="status">{q ? 'No matching records.' : 'No records yet.'}</p>}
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

function RecordDetails({ app, client, id }: { app: BuiltinApp; client: Client; id: string }) {
  const res = usePoll(() => getRecord(client, app.id, id), 0);
  const { account, principal } = useSignedIn();
  const person = account ?? principal;
  const [editing, setEditing] = useState(false);
  const [history, setHistory] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const request = useRef<{ version: number; key: string } | undefined>(undefined);
  const [busy, withBusy] = useBusy();
  const run = useRun();
  const navigate = useNavigate();
  return <>
    <Link to={app.route}>All records</Link>
    <Load res={res} what="Record">{(record) => {
      const canEdit = person?.kind === 'person' && person.role !== 'guest' && person.id === record.author;
      return editing
        ? <RecordEditor app={app} client={client} record={record} onCancel={() => { setEditing(false); void res.reload(); }}
          onSave={() => { setEditing(false); void res.reload(); }} />
        : <Card title={record.title} as="section">
          <p style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{record.body}</p>
          {!!record.tags?.length && <p>Tags · {record.tags.join(', ')}</p>}
          {record.place_id && <p>Place · {record.place_id}</p>}
          {record.node_id && <p>Node · {record.node_id}</p>}
          <div className="dash-row">
            {canEdit && <Button onClick={() => setEditing(true)}>Edit record</Button>}
            <Button aria-expanded={history} onClick={() => setHistory(!history)}>{history ? 'Hide history' : 'Show history'}</Button>
            {canEdit && <Button variant="danger" onClick={() => setDeleting(true)}>Delete record</Button>}
          </div>
          {history && <RecordHistory app={app} client={client} id={id} />}
          {deleting && <Dialog open title="Delete record?" onClose={() => { if (!busy) setDeleting(false); }} actions={<>
            <Button disabled={busy} onClick={() => setDeleting(false)}>Cancel</Button>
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
                navigate(app.route);
              }, 'Could not delete record');
            })}>Delete</Button>
          </>}>
            <p>{record.title} will leave the app’s record list.</p>
          </Dialog>}
        </Card>;
    }}</Load>
  </>;
}

function RecordHistory({ app, client, id }: { app: BuiltinApp; client: Client; id: string }) {
  return <RecordPages load={(cursor) => recordHistory(client, app.id, id, cursor)} label="Record history">
    {(history) => <ol>{history.map((record) => <li key={record.version}>
      <details><summary>Version {record.version} · {new Date(record.updated_at).toLocaleString()}</summary>
        <p>{record.title}</p><p style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{record.body}</p>
      </details>
    </li>)}</ol>}
  </RecordPages>;
}

function RecordEditor({ app, client, record, onCancel, onSave }: {
  app: BuiltinApp;
  client: Client;
  record?: BuiltinRecord;
  onCancel: () => void;
  onSave: (record: BuiltinRecord) => void;
}) {
  const label = useId();
  const run = useRun();
  const [busy, withBusy] = useBusy();
  const attempt = useRef<{ input: string; key: string } | undefined>(undefined);
  const save = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const text = (field: string) => String(data.get(field) ?? '').trim();
    const payload: RecordInput = {
      kind: text('kind'), title: text('title'), body: String(data.get('body') ?? ''),
      place_id: text('place') || null, node_id: text('node') || null,
      tags: text('tags').split(',').map((tag) => tag.trim()).filter(Boolean),
      shared_roles: app.roles.filter((role) => data.getAll('shared').includes(role)),
      shared_agents: text('agents').split(',').map((agent) => agent.trim()).filter(Boolean),
    };
    const input = JSON.stringify(payload);
    if (attempt.current?.input !== input) attempt.current = { input, key: uuid4() };
    const key = attempt.current.key;
    void withBusy(async () => {
      const saved = await run(
        () => record ? updateRecord(client, app.id, record.id, { ...payload, version: record.version })
          : createRecord(client, app.id, payload, key),
        'Could not save record',
      );
      if (saved) onSave(saved);
    });
  };
  return <Card title={record ? 'Edit record' : 'New record'} as="section">
    <form className="dash-form" onSubmit={save}>
      <label htmlFor={`${label}-kind`}>Kind</label>
      <select id={`${label}-kind`} className="om-input" name="kind" defaultValue={record?.kind} required>
        {app.kinds.map((kind) => <option key={kind} value={kind}>{kind}</option>)}
      </select>
      <label htmlFor={`${label}-title`}>Title</label>
      <input id={`${label}-title`} className="om-input" name="title" maxLength={200} defaultValue={record?.title} required />
      <label htmlFor={`${label}-body`}>{app.id === 'notes' ? 'Markdown' : 'Body'}</label>
      <textarea id={`${label}-body`} className="om-input" name="body" rows={6} maxLength={65_536} defaultValue={record?.body} />
      <label htmlFor={`${label}-place`}>Place ID</label>
      <input id={`${label}-place`} className="om-input" name="place" maxLength={100} defaultValue={record?.place_id ?? ''} />
      <label htmlFor={`${label}-node`}>Node ID</label>
      <input id={`${label}-node`} className="om-input" name="node" maxLength={100} defaultValue={record?.node_id ?? ''} />
      <label htmlFor={`${label}-tags`}>Tags (comma separated)</label>
      <input id={`${label}-tags`} className="om-input" name="tags" defaultValue={record?.tags?.join(', ')} />
      <fieldset>
        <legend>Share with roles</legend>
        {app.roles.map((role) => <label key={role}>
          <input name="shared" type="checkbox" value={role} defaultChecked={record?.shared_roles?.includes(role)} /> {role}{' '}
        </label>)}
      </fieldset>
      <label htmlFor={`${label}-agents`}>Share with agent IDs (comma separated)</label>
      <input id={`${label}-agents`} className="om-input" name="agents" defaultValue={record?.shared_agents?.join(', ')} />
      <div className="dash-row">
        <Button disabled={busy} onClick={onCancel}>Cancel</Button>
        <Button variant="primary" type="submit" busy={busy}>Save record</Button>
      </div>
    </form>
  </Card>;
}
