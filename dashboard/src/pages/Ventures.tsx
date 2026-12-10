// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { nextCursor, type components, type OneMind } from '@onemind/sdk';
import { Button, Card } from '@onemind/ui';
import { useGateway, viaSdk } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';

type Project = components['schemas']['Project'];
type Task = components['schemas']['Task'];
const STAGES = ['To do', 'In progress', 'Done', 'Unclassified'] as const;
type Stage = (typeof STAGES)[number];

function stageFor(statuses?: ReadonlySet<Task['status']>): Stage {
  if (!statuses?.size) return 'Unclassified';
  if (statuses.has('in_progress') || statuses.size > 1) return 'In progress';
  return statuses.has('done') ? 'Done' : 'To do';
}

async function readStages(client: OneMind): Promise<Record<Stage, Project[]>> {
  const groups: Record<Stage, Project[]> = { 'To do': [], 'In progress': [], Done: [], Unclassified: [] };
  const projects = await viaSdk(() => client.call<Project[]>({ method: 'GET', path: '/v1/work/projects' }));
  if (!projects.length) return groups;
  const statuses = new Map(projects.map(project => [project.id, new Set<Task['status']>()]));
  let cursor: string | undefined;
  const seen = new Set<string>();
  do {
    const query = new URLSearchParams({ view: 'all', limit: '100' });
    if (cursor) query.set('cursor', cursor);
    const page = await viaSdk(() => client.callWithHeaders<Task[]>({ method: 'GET', path: `/v1/work/tasks?${query}` }));
    for (const task of page.body) statuses.get(task.project_id)?.add(task.status);
    cursor = nextCursor(page.headers);
    if (cursor) {
      if (seen.has(cursor)) throw new Error('Work returned a repeated cursor');
      seen.add(cursor);
    }
  } while (cursor);

  for (const project of projects) groups[stageFor(statuses.get(project.id))].push(project);
  return groups;
}

function Portfolio({ client }: { client: OneMind }) {
  const { data, error, loading, reload } = usePoll(() => readStages(client), 0);
  const [refreshing, setRefreshing] = useState(false);
  const busy = loading || refreshing;
  const visible = !busy && !error ? data : undefined;

  async function refresh() {
    setRefreshing(true);
    try {
      await reload();
    } finally {
      setRefreshing(false);
    }
  }
  return (
    <Card title="Venture stages" aside={<Button type="button" onClick={() => void refresh()} disabled={busy}>Refresh</Button>}>
      <p>Stages reflect the Work tasks you can see. A project with only to-do tasks is To do, one with only done tasks is Done, and all other projects with tasks are In progress. Projects without visible tasks are Unclassified.</p>
      {busy && <p role="status">Loading venture stages…</p>}
      {!busy && error && <p role="status">{error.status === 403 ? 'Your account does not have access to venture stages.' : 'The hub could not load venture stages.'}</p>}
      {visible && STAGES.every(stage => !visible[stage].length) && <p>No Work projects are available to your account.</p>}
      {visible && STAGES.filter(stage => visible[stage].length).map(stage => (
        <section key={stage} aria-label={stage}>
          <h3>{stage}</h3>
          <ul>{visible[stage].map(project => <li key={project.id}>{project.name}</li>)}</ul>
        </section>
      ))}
    </Card>
  );
}

export function Ventures() {
  const { token, person, mock } = useSignedIn();
  const client = useGateway(token);
  return mock ? <p>Connect to a hub to see venture stages.</p> : <Portfolio key={person} client={client} />;
}
