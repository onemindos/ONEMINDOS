// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { OneMindError, nextCursor, type OneMind } from '@onemind/sdk';
import { Button, Card, PageHeader } from '@onemind/ui';
import { Link } from 'react-router';
import { CalendarAgenda } from '../../apps/calendar/presentation';
import { useBuiltinApps } from '../../apps/registry';
import { useGateway, viaSdk } from '../../lib/gateway';
import { useNow, usePoll } from '../../lib/hooks';
import { Load } from '../../pages/parts';
import { completeWorkTask, type Task } from '../../pages/work/tasks';
import { useSignedIn } from '../../session';

function Schedule({ day }: { day: Date }) {
  const registry = useBuiltinApps();
  return <Card title="Schedule" as="section">
    {registry.error
      ? <p role="status">Calendar availability could not be checked. <Button size="sm" onClick={() => void registry.reload()}>Retry Calendar</Button></p>
      : <Load res={registry} what="Calendar availability">{(apps) => {
        const calendar = apps.find(({ id, state }) => id === 'calendar' && state === 'records');
        return calendar ? <>
          <Link to={calendar.route}>Open Calendar</Link>
          <CalendarAgenda app={calendar} day={day} />
        </> : <p>Calendar is unavailable for this account.</p>;
      }}</Load>}
  </Card>;
}

async function listWorkTasks(client: OneMind, params: URLSearchParams) {
  const rows: Task[] = [];
  const cursors = new Set<string>();
  let cursor: string | undefined;
  do {
    if (cursor) params.set('cursor', cursor);
    const { body, headers } = await viaSdk(() => client.callWithHeaders<Task[]>({
      method: 'GET', path: `/v1/work/tasks?${params}`,
    }));
    rows.push(...body);
    cursor = nextCursor(headers);
    if (cursor) {
      if (cursors.has(cursor)) throw new Error('Work returned a repeated page.');
      cursors.add(cursor);
    }
  } while (cursor);
  return rows;
}

function taskKey(task: Task) {
  return `${task.project_id}/${task.id}`;
}

function Checklist({ day, personId, zone }: { day: Date; personId?: string; zone: string }) {
  const client = useGateway(useSignedIn().token);
  const tasks = usePoll(async () => {
    const [inbox, due] = await Promise.all([
      listWorkTasks(client, new URLSearchParams({ view: 'inbox' })),
      personId ? listWorkTasks(client, new URLSearchParams({ view: 'today', tz: zone })) : [],
    ]);
    // An assigned Inbox task can be in both reads. Use the newest revision for its write.
    const rows = new Map(inbox.map((task) => [taskKey(task), task]));
    for (const task of due) {
      if (task.assignee?.id !== personId) continue;
      const key = taskKey(task);
      const previous = rows.get(key);
      if (!previous || task.revision > previous.revision) rows.set(key, task);
    }
    return [...rows.values()];
  }, 30_000);
  const cutoff = new Date(day.getFullYear(), day.getMonth(), day.getDate() + 1);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState('');

  async function finish(task: Task) {
    if (saving) return;
    setSaving(true);
    setNotice('');
    try {
      await completeWorkTask(client, task);
      setNotice(`Completed ${task.title}.`);
      await tasks.reload();
    } catch (error) {
      if (error instanceof OneMindError && error.status === 409) {
        setNotice('That task changed meanwhile. Reloading the checklist.');
        await tasks.reload();
      } else {
        setNotice('The task could not be completed. Try again.');
      }
    } finally {
      setSaving(false);
    }
  }

  return <Card title="Checklist" as="section">
    <Link to="/work">Open Projects</Link>
    {notice && <p role="status">{notice}</p>}
    {tasks.error && tasks.data && <p role="status">Work could not refresh. Showing the last checklist.</p>}
    <Load res={tasks} what="Work checklist">{(rows) => {
      const today = rows.filter((task) => task.status !== 'done' && (!task.due_at || new Date(task.due_at) < cutoff));
      return today.length ? <ul className="dash-stack">{today.map((task) => <li key={taskKey(task)}>
        <div className="dash-row">
          <span>{task.title}</span>
          <Button size="sm" variant="secondary" aria-label={`Complete ${task.title}`}
            disabled={saving || !!tasks.error} onClick={() => void finish(task)}>Done</Button>
        </div>
      </li>)}</ul> : <p>No open tasks for today.</p>;
    }}</Load>
  </Card>;
}

export function DailyOps() {
  const { account, principal, person, mock } = useSignedIn();
  const identity = account ?? principal;
  const personId = identity?.kind === 'person' ? identity.id : undefined;
  const day = new Date(useNow(30_000));
  const date = new Intl.DateTimeFormat(undefined, { dateStyle: 'full' });
  const zone = date.resolvedOptions().timeZone;
  return <div className="dash-stack">
    <PageHeader title="Daily Ops" lede={`${date.format(day)} · ${zone}`} />
    {mock ? <p>Connect to a hub to see your schedule and checklist.</p> : <div key={person} className="dash-stack">
      <Schedule day={day} />
      <Checklist key={personId} day={day} personId={personId} zone={zone} />
    </div>}
  </div>;
}
