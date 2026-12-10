// SPDX-License-Identifier: Apache-2.0
import { useContext, useMemo, useState } from 'react';
import { nextCursor, type components } from '@onemind/sdk';
import { Button, Card, PageHeader } from '@onemind/ui';
import { Link, useNavigate } from 'react-router';
import { FilesApi } from '../../files/api';
import { fileLocation, fileLocationPath, type FileLocation } from '../../files/location';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { selectSpace, spaceCapacity, type Space } from '../../shell/spaces/model';
import { useOptionalSpacesController } from '../../shell/spaces/SpacesController';
import { useSpacesDesktop } from '../../shell/spacesDesktop';
import { SpacesInfoContext } from '../../shell/spacesInfo';

type Project = components['schemas']['Project'];
type Task = components['schemas']['Task'];
const PREFIX = 'brand-content-';
const ULID = /^[0-9A-HJKMNP-TV-Z]{26}$/i;

export function OfferBrandContent({ project }: { project: Project }) {
  const { mock } = useSignedIn();
  const { enabled } = useSpacesDesktop();
  const store = useOptionalSpacesController();
  const navigate = useNavigate();
  const suffix = project.id.startsWith('prj_') ? project.id.slice(4) : '';
  if (mock || !enabled || !store?.doc || store.error || !ULID.test(suffix)) return null;
  // Work IDs are prefixed ULIDs. Keep their reversible, lowercase form in the saved Space ID.
  const id = PREFIX + suffix.toLowerCase();
  if (store.doc.spaces.length >= spaceCapacity(store.doc) && !store.doc.spaces.some(space => space.id === id)) {
    return <p className="om-hint">Remove a Space to make room for Brand &amp; Content.</p>;
  }
  return <Button size="sm" variant="secondary" onClick={() => {
    store.update(doc => {
      if (doc.spaces.some(space => space.id === id)) return selectSpace(doc, id);
      if (doc.spaces.length >= spaceCapacity(doc)) return doc;
      const space: Space = {
        id, name: 'Brand & Content', kind: 'panels', place_id: project.place_id ?? null,
        layout: 'two', split: 0.5, wallpaper: 'signal',
        slots: ['brand-content', 'files'].map(tab => ({ tabs: [tab], active_tab: 0 })),
      };
      return { ...doc, active_space_id: id, spaces: [...doc.spaces, space] };
    });
    navigate('/spaces');
  }}>Open Brand &amp; Content for {project.name}</Button>;
}

export function BrandContent() {
  const { mock, token } = useSignedIn();
  const store = useOptionalSpacesController();
  const info = useContext(SpacesInfoContext);
  const activeId = !store?.error && info?.panels.includes('Brand & Content') ? store?.doc?.active_space_id : undefined;
  const suffix = activeId?.startsWith(PREFIX) ? activeId.slice(PREFIX.length) : '';
  const projectId = ULID.test(suffix) ? `prj_${suffix.toUpperCase()}` : undefined;
  return <div className="dash-stack">
    <PageHeader title="Brand & Content" />
    {!mock && projectId ? <EditorialQueue key={`${token}:${projectId}`} token={token} projectId={projectId} />
      : <p>Open Brand &amp; Content from a project in Work to see its editorial queue.</p>}
  </div>;
}

function EditorialQueue({ token, projectId }: { token: string; projectId: string }) {
  const sdk = useGateway(token);
  const project = usePoll(() => viaSdk(() => sdk.call<Project>({
    method: 'GET', path: `/v1/work/projects/${encodeURIComponent(projectId)}`,
  })), 30_000);
  const [cursors, setCursors] = useState(['']);
  const cursor = cursors.at(-1)!;
  if (project.error) return <p role="status">This project is unavailable.</p>;
  if (!project.data) return <p role="status">Checking project access…</p>;
  return <Card title={project.data.name} aside={<Link to="/work">Open Work</Link>}>
    <p>Audience data is unavailable.</p>
    <p>To link an asset, put its Files URL on its own line in a task description.</p>
    <TaskPage key={cursor} token={token} projectId={projectId} cursor={cursor}
      previous={cursors.length > 1 ? () => setCursors(current => current.slice(0, -1)) : undefined}
      next={value => setCursors(current => [...current, value])} />
  </Card>;
}

function linkedFile(body: string): FileLocation | undefined {
  for (const line of body.split('\n')) {
    const raw = line.trim();
    if (!raw.startsWith('/files?') && !raw.startsWith(`${window.location.origin}/files?`)) continue;
    const url = new URL(raw, window.location.origin);
    const location = fileLocation(url.searchParams);
    if (location) return location;
  }
}

function TaskPage({ token, projectId, cursor, previous, next }: {
  token: string; projectId: string; cursor: string; previous?: () => void; next: (value: string) => void;
}) {
  const sdk = useGateway(token);
  const result = usePoll(async () => {
    const query = new URLSearchParams({ project_id: projectId, limit: '50' });
    if (cursor) query.set('cursor', cursor);
    const { body, headers } = await viaSdk(() => sdk.callWithHeaders<Task[]>({ method: 'GET', path: `/v1/work/tasks?${query}` }));
    return { rows: body, next: nextCursor(headers) };
  }, 30_000);
  const page = result.error ? undefined : result.data;
  const nextPage = page?.next;
  return <>
    {result.error ? <p role="status">Could not load the editorial queue.</p>
      : !page ? <p role="status">Loading the editorial queue…</p>
        : page.rows.length ? <ul className="dash-stack">{page.rows.map(task => {
          const file = linkedFile(task.body);
          return <li key={task.id}><strong>{task.title}</strong> · {task.status === 'done' ? 'Done' : task.status === 'in_progress' ? 'In progress' : 'To do'}
            {file && <LinkedAsset key={fileLocationPath(file)} token={token} file={file} />}
          </li>;
        })}</ul> : <p>No tasks in this project.</p>}
    <div className="dash-actions">
      {previous && <Button size="sm" variant="secondary" onClick={previous}>Previous page</Button>}
      {nextPage && nextPage !== cursor && <Button size="sm" variant="secondary" onClick={() => next(nextPage)}>Next page</Button>}
    </div>
  </>;
}

function LinkedAsset({ token, file }: { token: string; file: FileLocation }) {
  const [checking, setChecking] = useState(false);
  return <div>{checking ? <AssetAccess token={token} file={file} />
    : <Button size="sm" variant="ghost" onClick={() => setChecking(true)}>Check linked file</Button>}</div>;
}

function AssetAccess({ token, file }: { token: string; file: FileLocation }) {
  const api = useMemo(() => new FilesApi(token), [token]);
  const result = usePoll(() => api.stat(file.root, file.path), 30_000);
  if (result.error) return <p role="status">Linked file is unavailable for this account.</p>;
  if (!result.data) return <p role="status">Checking linked file…</p>;
  return <Link to={fileLocationPath(file)}>Open {result.data.name}</Link>;
}
