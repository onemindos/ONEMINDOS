// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { OneMindError, nextCursor } from '@onemind/sdk';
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

function Checklist({ day }: { day: Date }) {
  const client = useGateway(useSignedIn().token);
  const tasks = usePoll(async () => {
    const rows: Task[] = [];
    const cursors = new Set<string>();
    const params = new URLSearchParams({ view: 'inbox' });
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
    <Link to="/work">Open Work</Link>
    {notice && <p role="status">{notice}</p>}
    {tasks.error && tasks.data && <p role="status">Work could not refresh. Showing the last checklist.</p>}
    <Load res={tasks} what="Work Inbox">{(rows) => {
      const today = rows.filter((task) => task.status !== 'done' && (!task.due_at || new Date(task.due_at) < cutoff));
      return today.length ? <ul className="dash-stack">{today.map((task) => <li key={`${task.project_id}/${task.id}`}>
        <div className="dash-row">
          <span>{task.title}</span>
          <Button size="sm" variant="secondary" aria-label={`Complete ${task.title}`}
            disabled={saving || !!tasks.error} onClick={() => void finish(task)}>Done</Button>
        </div>
      </li>)}</ul> : <p>No open Inbox tasks for today.</p>;
    }}</Load>
  </Card>;
}

export function DailyOps() {
  const { person, mock } = useSignedIn();
  const day = new Date(useNow(30_000));
  const date = new Intl.DateTimeFormat(undefined, { dateStyle: 'full' });
  return <div className="dash-stack">
    <PageHeader title="Daily Ops" lede={`${date.format(day)} · ${date.resolvedOptions().timeZone}`} />
    {mock ? <p>Connect to a hub to see your schedule and checklist.</p> : <div key={person} className="dash-stack">
      <Schedule day={day} />
      <Checklist day={day} />
    </div>}
  </div>;
}
