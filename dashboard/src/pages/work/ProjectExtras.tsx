// SPDX-License-Identifier: Apache-2.0
// Work: the parts of one project the list screen did not reach (#1232, S6): its people, its sections, deleting it,
// and the detail of one task with its comments and its history. Every call goes through @onemind/sdk's client.
// Only the person who made a project adds people to it or deletes it; the gateway says so with a 403 and the words
// here repeat that plainly. Nothing shows an internal id: people appear by name, sections by name.
import { useRef, useState, type FormEvent } from 'react';
import { ApiError } from '../../api/types';
import { OneMindError, type components, type OneMind } from '@onemind/sdk';
import { Button, Dialog } from '@onemind/ui';
import { usePoll } from '../../lib/hooks';
import { viaSdk } from '../../lib/gateway';
import { uuidv4 } from '../../lib/uuid';
import { OfferBrandContent } from '../spaces/BrandContent';

type Project = components['schemas']['Project'];
type Task = components['schemas']['Task'];
type Section = components['schemas']['Section'];
type Comment = components['schemas']['Comment'];
type Activity = components['schemas']['Activity'];
type Person = components['schemas']['UserInfo'];

const enc = encodeURIComponent;
const when = (iso: string) => new Date(iso).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });

function why(e: unknown, fallback: string): string {
  if (e instanceof OneMindError || e instanceof ApiError) {
    if (e.reason === 'creator_fixed') return 'The person who made the project cannot be removed from it.';
    if (e.status === 403) return 'Only the person who made this can do that.';
    if (e.status === 404) return 'That is no longer there. Reload and try again.';
  }
  return fallback;
}

/** Names for the people on this box. Only an owner may list them; for anyone else every name falls back to a plain word. */
export function usePeopleNames(client: OneMind, selfId?: string) {
  const people = usePoll(async () => {
    try {
      return await viaSdk(() => client.call<Person[]>({ method: 'GET', path: '/v1/users' }));
    } catch {
      return [] as Person[];
    }
  }, 0);
  const list = Array.isArray(people.data) ? people.data : [];
  const name = (id: string) => (id === selfId ? 'You' : list.find((p) => p.id === id)?.display_name ?? 'Someone in your household');
  return { list, name };
}

/** Run one change: one busy flag, one plain-words problem. */
function useAct() {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  async function act(job: () => Promise<void>, fallback: string) {
    if (busy) return false;
    setBusy(true); setProblem('');
    try { await job(); return true; } catch (e) { setProblem(why(e, fallback)); return false; } finally { setBusy(false); }
  }
  return { busy, problem, act, clear: () => setProblem('') };
}

/** Who is in the project: add a person from the household, or take one out (anyone may leave). */
export function ProjectPeople({ client, project, memberIds, selfId, names, onChanged }: {
  client: OneMind; project: Project; memberIds: string[]; selfId?: string;
  names: ReturnType<typeof usePeopleNames>; onChanged: () => Promise<void> | void;
}) {
  const { busy, problem, act } = useAct();
  const [pick, setPick] = useState('');
  const candidates = names.list.filter((p) => !p.disabled && !memberIds.includes(p.id));
  const add = (event: FormEvent) => {
    event.preventDefault();
    if (!pick) return;
    void act(async () => {
      await viaSdk(() => client.call<unknown>({ method: 'PUT', path: `/v1/work/projects/${enc(project.id)}/members/${enc(pick)}` }));
      setPick(''); await onChanged();
    }, 'That person could not be added. You can retry.');
  };
  const remove = (id: string) => void act(async () => {
    await viaSdk(() => client.call<unknown>({ method: 'DELETE', path: `/v1/work/projects/${enc(project.id)}/members/${enc(id)}` }));
    await onChanged();
  }, 'That person could not be removed. You can retry.');
  return (
    <section aria-label="People in this project" className="dash-stack">
      <h3>People</h3>
      {memberIds.length === 0 ? <p>Only you can see this project.</p> : (
        <ul>{memberIds.map((id) => (
          <li key={id}>{names.name(id)}
            {id === selfId
              ? <> <Button type="button" size="sm" variant="ghost" disabled={busy} onClick={() => remove(id)} aria-label={`Leave ${project.name}`}>Leave</Button></>
              : <> <Button type="button" size="sm" variant="ghost" disabled={busy} onClick={() => remove(id)} aria-label={`Remove ${names.name(id)} from ${project.name}`}>Remove</Button></>}
          </li>
        ))}</ul>
      )}
      {candidates.length > 0 && (
        <form className="dash-actions" onSubmit={add}>
          <label>Add a person <select value={pick} onChange={(e) => setPick(e.target.value)}>
            <option value="">Choose someone</option>
            {candidates.map((p) => <option key={p.id} value={p.id}>{p.display_name}</option>)}
          </select></label>
          <Button type="submit" disabled={busy || !pick}>Add person</Button>
        </form>
      )}
      {problem && <p role="alert">{problem}</p>}
    </section>
  );
}

/** The project's sections: list, add, rename, delete. Deleting one keeps its tasks, outside any section. */
export function ProjectSections({ client, project, sections, onChanged }: {
  client: OneMind; project: Project; sections: Section[]; onChanged: () => Promise<void> | void;
}) {
  const { busy, problem, act } = useAct();
  const [name, setName] = useState('');
  const [editing, setEditing] = useState<string>();
  const [draft, setDraft] = useState('');
  const [removing, setRemoving] = useState<Section>();
  const key = useRef<{ name: string; id: string }>(undefined);
  const create = (event: FormEvent) => {
    event.preventDefault();
    const clean = name.trim();
    if (!clean) return;
    if (key.current?.name !== clean) key.current = { name: clean, id: uuidv4() };
    const id = key.current.id;
    void act(async () => {
      await viaSdk(() => client.call<Section>({ method: 'POST', path: `/v1/work/projects/${enc(project.id)}/sections`, body: { name: clean }, headers: { 'Idempotency-Key': id } }));
      key.current = undefined; setName(''); await onChanged();
    }, 'The section could not be added. You can retry.');
  };
  const rename = (event: FormEvent, section: Section) => {
    event.preventDefault();
    const clean = draft.trim();
    if (!clean) return;
    void act(async () => {
      await viaSdk(() => client.call<Section>({ method: 'PATCH', path: `/v1/work/projects/${enc(project.id)}/sections/${enc(section.id)}`, body: { name: clean } }));
      setEditing(undefined); await onChanged();
    }, 'The section could not be renamed. You can retry.');
  };
  const remove = () => {
    const target = removing;
    if (!target) return;
    void act(async () => {
      await viaSdk(() => client.call<unknown>({ method: 'DELETE', path: `/v1/work/projects/${enc(project.id)}/sections/${enc(target.id)}` }));
      setRemoving(undefined); await onChanged();
    }, 'The section could not be deleted. You can retry.').then((ok) => { if (!ok) setRemoving(undefined); });
  };
  return (
    <section aria-label="Sections" className="dash-stack">
      <h3>Sections</h3>
      <OfferBrandContent project={project} />
      {sections.length === 0 ? <p>No sections yet. Sections group the tasks of a project, such as To buy and To do.</p> : (
        <ul>{sections.map((s) => (
          <li key={s.id}>
            {editing === s.id ? (
              <form className="dash-actions" onSubmit={(e) => rename(e, s)}>
                <label>Section name <input value={draft} maxLength={160} required onChange={(e) => setDraft(e.target.value)} /></label>
                <Button type="submit" disabled={busy || !draft.trim()}>Save section</Button>
                <Button type="button" onClick={() => setEditing(undefined)}>Cancel</Button>
              </form>
            ) : (
              <>{s.name}{' '}
                <Button type="button" size="sm" variant="ghost" disabled={busy} aria-label={`Rename section ${s.name}`} onClick={() => { setEditing(s.id); setDraft(s.name); }}>Rename</Button>{' '}
                <Button type="button" size="sm" variant="ghost" disabled={busy} aria-label={`Delete section ${s.name}`} onClick={() => setRemoving(s)}>Delete</Button></>
            )}
          </li>
        ))}</ul>
      )}
      <form className="dash-actions" onSubmit={create}>
        <label>New section <input value={name} maxLength={160} onChange={(e) => setName(e.target.value)} /></label>
        <Button type="submit" disabled={busy || !name.trim()}>Add section</Button>
      </form>
      {problem && <p role="alert">{problem}</p>}
      <Dialog open={!!removing} role="alertdialog" title={`Delete the section "${removing?.name ?? ''}"?`} onClose={() => { if (!busy) setRemoving(undefined); }}
        actions={<Button disabled={busy} onClick={remove}>{busy ? 'Deleting…' : 'Yes, delete the section'}</Button>}>
        <p>Its tasks stay in the project, outside any section.</p>
      </Dialog>
    </section>
  );
}

/** Delete the whole project, after asking. Everything in it goes, for everyone in it. */
export function DeleteProject({ client, project, onDeleted }: { client: OneMind; project: Project; onDeleted: () => Promise<void> | void }) {
  const [open, setOpen] = useState(false);
  const { busy, problem, act, clear } = useAct();
  const remove = () => void act(async () => {
    await viaSdk(() => client.call<unknown>({ method: 'DELETE', path: `/v1/work/projects/${enc(project.id)}` }));
    setOpen(false); await onDeleted();
  }, 'The project could not be deleted. You can retry.');
  return <>
    <Button type="button" variant="ghost" onClick={() => { clear(); setOpen(true); }} aria-label={`Delete project ${project.name}`}>Delete project</Button>
    <Dialog open={open} role="alertdialog" title={`Delete the project "${project.name}"?`} onClose={() => { if (!busy) setOpen(false); }}
      actions={<Button disabled={busy} onClick={remove}>{busy ? 'Deleting…' : 'Yes, delete the project'}</Button>}>
      <p>Its tasks, comments and history are removed for everyone in the project. This cannot be undone.</p>
      {problem && <p role="alert">{problem}</p>}
    </Dialog>
  </>;
}

const KIND: Record<Activity['kind'], string> = { created: 'created the task', updated: 'changed', completed: 'finished the task', reopened: 'reopened the task' };
const FIELD: Record<string, string> = {
  title: 'the title', body: 'the notes', status: 'the status', priority: 'the priority', labels: 'the labels', assignee: 'who it is for',
  due_at: 'the due date', section_id: 'the section', repeat: 'the repeat', dependencies: 'what it waits for',
};
const STATUS = { todo: 'To do', in_progress: 'In progress', done: 'Done' } as const;

/** One task in full: the notes, the comments (add, and delete your own) and the history of changes. */
export function TaskDetails({ client, project, taskId, sections, selfId, names, onClose }: {
  client: OneMind; project: Project; taskId: string; sections: Section[]; selfId?: string;
  names: ReturnType<typeof usePeopleNames>; onClose: () => void;
}) {
  const task = usePoll(() => viaSdk(() => client.call<Task>({ method: 'GET', path: `/v1/work/projects/${enc(project.id)}/tasks/${enc(taskId)}` })), 0);
  const comments = usePoll(() => viaSdk(() => client.call<Comment[]>({ method: 'GET', path: `/v1/work/projects/${enc(project.id)}/tasks/${enc(taskId)}/comments` })), 15_000);
  const activity = usePoll(() => viaSdk(() => client.call<Activity[]>({ method: 'GET', path: `/v1/work/projects/${enc(project.id)}/tasks/${enc(taskId)}/activity` })), 0);
  const { busy, problem, act } = useAct();
  const [text, setText] = useState('');
  const key = useRef<{ text: string; id: string }>(undefined);
  const t = task.data;
  const send = (event: FormEvent) => {
    event.preventDefault();
    const body = text.trim();
    if (!body) return;
    if (key.current?.text !== body) key.current = { text: body, id: uuidv4() };
    const id = key.current.id;
    void act(async () => {
      await viaSdk(() => client.call<Comment>({ method: 'POST', path: `/v1/work/projects/${enc(project.id)}/tasks/${enc(taskId)}/comments`, body: { body }, headers: { 'Idempotency-Key': id } }));
      key.current = undefined; setText(''); await comments.reload(); await activity.reload();
    }, 'The comment could not be saved. You can retry.');
  };
  const drop = (c: Comment) => void act(async () => {
    await viaSdk(() => client.call<unknown>({ method: 'DELETE', path: `/v1/work/projects/${enc(project.id)}/tasks/${enc(taskId)}/comments/${enc(c.id)}` }));
    await comments.reload();
  }, 'The comment could not be deleted. You can retry.');
  return (
    <section aria-label="Task details" className="dash-stack">
      <div className="dash-actions"><h3>{t?.title ?? 'Task'}</h3><Button type="button" onClick={onClose}>Close details</Button></div>
      {task.loading && !t && <p role="status">Loading the task…</p>}
      {task.error && <p role="status">The gateway could not load this task.</p>}
      {t && (
        <ul aria-label="Task facts">
          <li>Status: {STATUS[t.status ?? 'todo']}</li>
          {t.priority !== undefined && t.priority < 4 && <li>Priority: p{t.priority}</li>}
          {t.due_at && <li>Due {when(t.due_at)}</li>}
          {t.assignee && <li>For {names.name(t.assignee.id)}</li>}
          {t.section_id && <li>Section: {sections.find((s) => s.id === t.section_id)?.name ?? 'a section that no longer exists'}</li>}
          {t.labels && t.labels.length > 0 && <li>Labels: {t.labels.map((l) => `@${l}`).join(' ')}</li>}
          {t.repeat && <li>Repeats every {t.repeat.interval && t.repeat.interval > 1 ? `${t.repeat.interval} ` : ''}{t.repeat.every}</li>}
          {t.dependencies.length > 0 && <li>Waits for {t.dependencies.length} other {t.dependencies.length === 1 ? 'task' : 'tasks'}</li>}
          {t.body ? <li>Notes: {t.body}</li> : <li>No notes.</li>}
        </ul>
      )}
      <h4>Comments</h4>
      {comments.loading && !comments.data && <p role="status">Loading comments…</p>}
      {comments.error && <p role="status">The gateway could not load the comments.</p>}
      {comments.data?.length === 0 && <p>No comments yet.</p>}
      {comments.data && comments.data.length > 0 && (
        <ul aria-label="Comments">{comments.data.map((c) => (
          <li key={c.id}><strong>{names.name(c.author_id)}</strong> · {when(c.created_at)}<br />{c.body}
            {c.author_id === selfId && <> <Button type="button" size="sm" variant="ghost" disabled={busy} aria-label={`Delete your comment: ${c.body.slice(0, 30)}`} onClick={() => drop(c)}>Delete</Button></>}
          </li>
        ))}</ul>
      )}
      <form className="dash-form" onSubmit={send}>
        <label>Add a comment <textarea value={text} rows={2} maxLength={5000} onChange={(e) => setText(e.target.value)} /></label>
        <Button type="submit" disabled={busy || !text.trim()}>Add comment</Button>
      </form>
      {problem && <p role="alert">{problem}</p>}
      <h4>History</h4>
      {activity.loading && !activity.data && <p role="status">Loading the history…</p>}
      {activity.error && <p role="status">The gateway could not load the history.</p>}
      {activity.data?.length === 0 && <p>No changes recorded yet.</p>}
      {activity.data && activity.data.length > 0 && (
        <ul aria-label="History">{activity.data.map((a) => (
          <li key={a.id}>{when(a.at)} · {names.name(a.actor_id)} {KIND[a.kind]}{a.kind === 'updated' && a.fields.length > 0 ? ` ${a.fields.map((f) => FIELD[f] ?? f).join(', ')}` : ''}</li>
        ))}</ul>
      )}
    </section>
  );
}
