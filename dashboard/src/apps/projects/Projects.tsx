// SPDX-License-Identifier: Apache-2.0
import { useContext, useEffect, useRef, useState, type FormEvent } from 'react';
import { nextCursor, type components, type OneMind } from '@onemind/sdk';
import { Link, useSearchParams } from 'react-router';
import { Button, Card } from '@onemind/ui';
import { ApiError } from '../../api/types';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { uuidv4 } from '../../lib/uuid';
import { useSignedIn } from '../../session';
import { SpacePlaceContext } from '../../shell/spaces/spacePlace';
import { DeleteProject, ProjectPeople, ProjectSections, TaskDetails, usePeopleNames } from '../../pages/work/ProjectExtras';

type Project = components['schemas']['Project'];
type ProjectBody = components['schemas']['ProjectBody'];
type Change = components['schemas']['ProjectChangeBody'];
type Task = components['schemas']['Task'];
type Capture = components['schemas']['CaptureBody'];
type TaskChange = components['schemas']['ChangeBody'];
type Site = components['schemas']['GeoSite'];
type Section = components['schemas']['Section'];

const AI_ACCESS = { none: 'cannot see this project', read: 'can read this project', work: 'can read and change this project' } as const;
const STATUSES = { todo: 'To do', in_progress: 'In progress', done: 'Done' } as const;

function localTime(iso?: string | null) {
  if (!iso) return '';
  const date = new Date(iso);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

function useSave() {
  const attempt = useRef<{ request: string; key: string }>(null);
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState('');
  const headers = (body: object) => {
    const request = JSON.stringify(body);
    if (attempt.current?.request !== request) attempt.current = { request, key: uuidv4() };
    return { 'Idempotency-Key': attempt.current.key };
  };
  async function save(work: () => Promise<void>) {
    if (saving) return;
    setSaving(true);
    setProblem('');
    try {
      await work();
      attempt.current = null;
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : 'The change could not be saved.');
    } finally {
      setSaving(false);
    }
  }
  return { saving, problem, headers, save };
}

export function ProjectsScreen() {
  const { token, person, principal, mock } = useSignedIn();
  const client = useGateway(token);
  const spacePlace = useContext(SpacePlaceContext);
  const [params] = useSearchParams();
  const siteId = spacePlace === undefined ? params.get('site') || null : spacePlace;
  return <div key={person} className="dash-stack">
    {mock ? <Card title="Projects"><p>Connect to a hub to open Projects.</p></Card>
      : <Projects key={siteId ?? ''} client={client} personId={principal?.id} siteId={siteId} />}
  </div>;
}

export function Projects({ client, personId, siteId }: { client: OneMind; personId?: string; siteId?: string | null }) {
  const { account, principal } = useSignedIn();
  const actor = account ?? principal;
  const [selected, setSelected] = useState('');
  const [creating, setCreating] = useState(false);
  const projects = usePoll(() => viaSdk(() => client.call<Project[]>({ method: 'GET', path: '/v1/work/projects' })), 10_000);
  const sites = usePoll(() => viaSdk(() => client.call<Site[]>({ method: 'GET', path: '/v1/sites' })), siteId ? 60_000 : 0);
  const create = useSave();
  const site = siteId && !sites.error ? sites.data?.find(place => place.id === siteId) : undefined;
  const allProjects = Array.isArray(projects.data) ? projects.data : [];
  const rows = site ? allProjects.filter(project => project.place_id === site.id) : allProjects;
  const project = rows.find((row) => row.id === selected) ?? rows[0];
  if (projects.error?.status === 403) return siteId === undefined ? null : <Card title="Projects">
    <p role="status">Projects are unavailable for this account.</p>
  </Card>;
  if (siteId && !site) return <Card title="Projects">
    <p role="status">{sites.loading ? 'Checking the Space place…' : 'This Space place is unavailable.'}</p>
  </Card>;
  const unassigned = siteId !== undefined ? allProjects.filter(row => !row.place_id).length : 0;
  function createProject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const body: ProjectBody = { name: String(data.get('name') ?? '').trim(), ai_access: 'none', place_id: String(data.get('place') ?? '') || null };
    if (!body.name) return;
    void create.save(async () => {
      const made = await viaSdk(() => client.call<Project>({ method: 'POST', path: '/v1/work/projects', body, headers: create.headers(body) }));
      setSelected(made.id);
      setCreating(false);
      await projects.reload();
    });
  }
  return (
    <Card title={site ? `Projects at ${site.name}` : 'Projects'}>
      {siteId === null && <p className="om-hint">All places</p>}
      {unassigned > 0 && <p className="om-hint">{unassigned === 1 ? '1 project has' : `${unassigned} projects have`} no assigned place.</p>}
      {actor?.kind === 'person' && actor.role === 'owner' && <Link to="/connect/todoist">Import from Todoist</Link>}
      {projects.loading && <p role="status">Loading projects…</p>}
      {projects.error && <p role="status">The gateway could not load projects.</p>}
      {site && projects.data && !projects.error && !rows.length && <p>No projects are assigned to this place.</p>}
      <div className="dash-actions">
        {rows.length > 0 && <label>Project <select value={project?.id} onChange={(event) => setSelected(event.target.value)}>
          {rows.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
        </select></label>}
        <Button type="button" onClick={() => setCreating((value) => !value)}>{creating ? 'Cancel new project' : 'New project'}</Button>
      </div>
      {creating && <form className="dash-form" onSubmit={createProject}>
        <label>Project name <input name="name" maxLength={160} required /></label>
        <PlaceField sites={sites.data} place={site?.id} />
        <Button type="submit" disabled={create.saving}>Create project</Button>
        {create.problem && <p role="alert">{create.problem}</p>}
      </form>}
      {project && <ProjectDetails key={project.id} client={client} project={project} sites={sites.data} personId={personId} siteId={site?.id} reload={projects.reload}
        afterDelete={async () => { setSelected(''); await projects.reload(); }} />}
    </Card>
  );
}

function PlaceField({ sites, place }: { sites?: Site[]; place?: string | null }) {
  if (!sites?.length && !place) return null;
  return <label>Place <select name="place" defaultValue={place ?? ''}>
    <option value="">No place</option>
    {place && !sites?.some((site) => site.id === place) && <option value={place}>{place}</option>}
    {sites?.map((site) => <option key={site.id} value={site.id}>{site.name}</option>)}
  </select></label>;
}

function ProjectDetails({ client, project: listed, sites, personId, siteId, reload, afterDelete }: {
  client: OneMind; project: Project; sites?: Site[]; personId?: string; siteId?: string; reload: () => Promise<void>; afterDelete: () => Promise<void>;
}) {
  // The project read on its own, so the name, place and AI access shown here are the box's latest, not the list's.
  const latest = usePoll(() => viaSdk(() => client.call<Project>({ method: 'GET', path: `/v1/work/projects/${encodeURIComponent(listed.id)}` })), 10_000);
  const project = latest.data?.id === listed.id ? latest.data : listed;
  const [editProject, setEditProject] = useState(false);
  const [editTask, setEditTask] = useState<string>();
  const [detail, setDetail] = useState<string>();
  const [cursor, setCursor] = useState('');
  const change = useSave();
  const path = `/v1/work/projects/${encodeURIComponent(project.id)}`;
  const members = usePoll(() => viaSdk(() => client.call<string[]>({ method: 'GET', path: `/v1/work/projects/${encodeURIComponent(project.id)}/members` })), 10_000);
  const sections = usePoll(() => viaSdk(() => client.call<Section[]>({ method: 'GET', path: `/v1/work/projects/${encodeURIComponent(project.id)}/sections` })), 0);
  const sectionRows = Array.isArray(sections.data) ? sections.data : [];
  const names = usePeopleNames(client, personId);
  const tasks = usePoll(async () => {
    const query = new URLSearchParams({ project_id: project.id });
    if (cursor) query.set('cursor', cursor);
    const page = await viaSdk(() => client.callWithHeaders<Task[]>({ method: 'GET', path: `/v1/work/tasks?${query}` }));
    return { cursor, rows: page.body, next: nextCursor(page.headers) };
  }, 10_000);
  const reloadTasks = tasks.reload;
  useEffect(() => { void reloadTasks(); }, [cursor, reloadTasks]);
  const page = tasks.data?.cursor === cursor ? tasks.data : undefined;
  const people = members.data ?? [];
  const selectedTask = page?.rows.find((row) => row.id === editTask);
  const place = sites?.find((site) => site.id === project.place_id)?.name ?? project.place_id;
  if (siteId && project.place_id !== siteId) return <p role="status">This project moved to another place.</p>;
  function updateProject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const body: Change = { name: String(data.get('name') ?? '').trim() };
    if (data.has('place')) body.place_id = String(data.get('place') ?? '') || null;
    if (!body.name) return;
    void change.save(async () => {
      await viaSdk(() => client.call<Project>({ method: 'PATCH', path: `/v1/work/projects/${encodeURIComponent(project.id)}`, body }));
      setEditProject(false);
      await reload();
    });
  }
  const movePage = (value: string) => { setCursor(value); setEditTask(undefined); };
  return <section className="dash-stack" aria-label={project.name}>
    {place && <p>Place {place}</p>}
    <p>AI helpers: {AI_ACCESS[project.ai_access ?? 'none']}</p>
    <div className="dash-actions">
      <Button type="button" onClick={() => setEditProject((value) => !value)}>{editProject ? 'Cancel project edit' : 'Edit project'}</Button>
      <Button type="button" onClick={() => setEditTask('')}>New task</Button>
      <DeleteProject client={client} project={project} onDeleted={afterDelete} />
    </div>
    {editProject && <form className="dash-form" onSubmit={updateProject}>
      <label>Project name <input name="name" defaultValue={project.name} maxLength={160} required /></label>
      <PlaceField sites={sites} place={project.place_id} />
      <Button type="submit" disabled={change.saving}>Save project</Button>
      {change.problem && <p role="alert">{change.problem}</p>}
    </form>}
    {editTask !== undefined && (editTask === '' || selectedTask) && <TaskEditor key={editTask} client={client} project={project.id} path={path}
      task={selectedTask} people={people} personId={personId} names={names.name} sections={sectionRows} close={() => setEditTask(undefined)} reload={tasks.reload} />}
    {detail && <TaskDetails key={detail} client={client} project={project} taskId={detail} sections={sectionRows} selfId={personId} names={names} onClose={() => setDetail(undefined)} />}
    {!page && !tasks.error && <p role="status">Loading project tasks…</p>}
    {tasks.error && <p role="status">The gateway could not load project tasks.</p>}
    {page?.rows.length === 0 && <p>No tasks in this project.</p>}
    {page?.rows.length ? <ul>{page.rows.map((task) => (
      <li key={task.id}>
        <strong>{task.title}</strong> · {STATUSES[task.status]}
        {task.due_at && <> · Due {new Date(task.due_at).toLocaleString()}</>}
        {task.assignee && <> · Assigned to {task.assignee.id === personId ? 'you' : names.name(task.assignee.id)}</>}
        {task.section_id && <> · {sectionRows.find((section) => section.id === task.section_id)?.name ?? 'Section'}</>}
        {' '}<Button type="button" aria-label={`Edit ${task.title}`} onClick={() => setEditTask(task.id)}>Edit</Button>
        {' '}<Button type="button" aria-label={`Details of ${task.title}`} onClick={() => setDetail(task.id)}>Details</Button>
      </li>
    ))}</ul> : null}
    <ProjectPeople client={client} project={project} memberIds={people} selfId={personId} names={names} onChanged={members.reload} />
    <ProjectSections client={client} project={project} sections={sectionRows} onChanged={sections.reload} />
    {page?.next && <Button type="button" onClick={() => movePage(page.next ?? '')}>Next page</Button>}
    {cursor && <Button type="button" onClick={() => movePage('')}>First page</Button>}
  </section>;
}

function TaskEditor({ client, project, path, task: current, people, personId, names, sections, close, reload }: {
  client: OneMind; project: string; path: string; task?: Task; people: string[]; personId?: string;
  names: (id: string) => string; sections: Section[];
  close: () => void; reload: () => Promise<void>;
}) {
  // Hold the revision that populated the form until the editor closes.
  const [task] = useState(current);
  const change = useSave();
  const available = [...new Set([...people, ...(task?.assignee ? [task.assignee.id] : [])])];
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const title = String(fields.get('title') ?? '').trim();
    const status = String(fields.get('status')) as keyof typeof STATUSES;
    const assignee = String(fields.get('assignee') ?? '');
    const due = String(fields.get('due') ?? '');
    const section = fields.has('section') ? (String(fields.get('section') ?? '') || null) : undefined;
    if (!title || !Object.hasOwn(STATUSES, status)) return;
    const due_at = due === localTime(task?.due_at) ? task?.due_at ?? null : due ? new Date(due).toISOString() : null;
    const body = { title, status, assignee: assignee ? { id: assignee, kind: 'person' } as const : null, due_at, ...(section !== undefined ? { section_id: section } : {}) };
    void change.save(async () => {
      if (task) {
        const patch: TaskChange = body;
        await viaSdk(() => client.call<Task>({ method: 'PATCH', path: `${path}/tasks/${encodeURIComponent(task.id)}`, body: patch,
          headers: { 'If-Match': String(task.revision) } }));
      } else {
        const capture: Capture = { ...body, project_id: project, body: '', labels: [], priority: 4 };
        await viaSdk(() => client.call<Task>({ method: 'POST', path: '/v1/work/capture', body: capture, headers: change.headers(capture) }));
      }
      close();
      await reload();
    });
  }
  return <form className="dash-form" onSubmit={submit}>
    <label>Task title <input name="title" defaultValue={task?.title} maxLength={160} required /></label>
    <label>Status <select name="status" defaultValue={task?.status ?? 'todo'}>
      {Object.entries(STATUSES).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
    </select></label>
    <label>Due date and time <input type="datetime-local" name="due" defaultValue={localTime(task?.due_at)} /></label>
    <label>Assignee <select name="assignee" defaultValue={task?.assignee?.id ?? ''}>
      <option value="">Unassigned</option>
      {available.map((id) => <option key={id} value={id}>{id === personId ? 'You' : names(id)}</option>)}
    </select></label>
    {sections.length > 0 && <label>Section <select name="section" defaultValue={task?.section_id ?? ''}>
      <option value="">No section</option>
      {sections.map((section) => <option key={section.id} value={section.id}>{section.name}</option>)}
    </select></label>}
    <div className="dash-actions">
      <Button type="submit" disabled={change.saving}>{task ? 'Save task' : 'Create task'}</Button>
      <Button type="button" onClick={close}>Cancel</Button>
    </div>
    {change.problem && <p role="alert">{change.problem}</p>}
  </form>;
}
