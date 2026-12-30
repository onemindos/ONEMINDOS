// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { Link } from 'react-router';
import { Button, Card, EmptyState } from '@onemind/ui';
import type { BuiltinRecordPresentation } from '../BuiltinAppScreen';
import { listRecords, useBuiltinClient, type BuiltinApp, type BuiltinRecord } from '../registry';
import { useLocale } from '../../i18n';
import { agendaDateLocale } from '../../i18n/agendaDate';
import { usePoll } from '../../lib/hooks';
import { Load } from '../../pages/parts';
import './calendar.css';

const SCHEMA = 'onemind.calendar-event/v1';
type EventDetails = {
  schema_version: typeof SCHEMA;
  starts_at: string;
  ends_at: string;
  reminder_minutes: number | null;
  notes: string;
};
type Mode = 'day' | 'week' | 'month';
const MODES: Mode[] = ['day', 'week', 'month'];

function event(record?: BuiltinRecord): EventDetails | undefined {
  if (!record?.body) return;
  try {
    const value = JSON.parse(record.body) as Partial<EventDetails> | null;
    if (value?.schema_version === SCHEMA && typeof value.starts_at === 'string' && typeof value.ends_at === 'string'
      && Number.isFinite(Date.parse(value.starts_at)) && Number.isFinite(Date.parse(value.ends_at))) {
      return value as EventDetails;
    }
  } catch { /* Older plain text is preserved as notes. */ }
}

function localInput(iso?: string) {
  if (!iso) return '';
  const time = new Date(iso);
  return new Date(time.getTime() - time.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

function CalendarFields({ id, record }: { id: string; record?: BuiltinRecord }) {
  const details = event(record);
  return <>
    <label htmlFor={`${id}-start`}>Starts</label>
    <input id={`${id}-start`} name="starts_at" type="datetime-local"
      defaultValue={localInput(details?.starts_at)} required />
    <label htmlFor={`${id}-end`}>Ends</label>
    <input id={`${id}-end`} name="ends_at" type="datetime-local"
      defaultValue={localInput(details?.ends_at)} required />
    <label htmlFor={`${id}-reminder`}>Remind me minutes before the start</label>
    <input id={`${id}-reminder`} name="reminder_minutes" type="number"
      min="0" max="10080" step="1" defaultValue={details?.reminder_minutes ?? ''} />
    <label htmlFor={`${id}-notes`}>Notes</label>
    <textarea id={`${id}-notes`} name="notes" maxLength={60_000}
      defaultValue={details?.notes ?? record?.body ?? ''} />
  </>;
}

function encodeEvent(fields: FormData): string {
  const starts = new Date(String(fields.get('starts_at')));
  const ends = new Date(String(fields.get('ends_at')));
  if (!Number.isFinite(starts.getTime()) || !Number.isFinite(ends.getTime()) || ends <= starts) {
    throw new Error('Set a start time and a later end time.');
  }
  const minutes = String(fields.get('reminder_minutes') ?? '');
  const event: EventDetails = { schema_version: SCHEMA, starts_at: starts.toISOString(),
    ends_at: ends.toISOString(), reminder_minutes: minutes === '' ? null : Number(minutes),
    notes: String(fields.get('notes') ?? '') };
  return JSON.stringify(event);
}

function CalendarDetails({ record }: { record: BuiltinRecord }) {
  const details = event(record);
  return details ? <>
    <p>{new Date(details.starts_at).toLocaleString()} – {new Date(details.ends_at).toLocaleString()}</p>
    {details.reminder_minutes != null && <p>Inbox reminder {details.reminder_minutes === 0
      ? 'at start' : `${details.reminder_minutes} minutes before start`}</p>}
    {details.notes && <p className="builtin-calendar-notes">{details.notes}</p>}
  </> : <p className="builtin-calendar-notes">{record.body}</p>;
}

function addDays(date: Date, days: number) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate() + days);
}

function range(anchor: Date, mode: Mode): Date[] {
  if (mode === 'day') return [addDays(anchor, 0)];
  if (mode === 'week') {
    const first = addDays(anchor, -((anchor.getDay() + 6) % 7));
    return Array.from({ length: 7 }, (_, i) => addDays(first, i));
  }
  return Array.from({ length: new Date(anchor.getFullYear(), anchor.getMonth() + 1, 0).getDate() },
    (_, i) => new Date(anchor.getFullYear(), anchor.getMonth(), i + 1));
}

function CalendarList({ app, onNew }: { app: BuiltinApp; onNew?: () => void }) {
  const [mode, setMode] = useState<Mode>('week');
  const [anchor, setAnchor] = useState(() => new Date());
  const [q, setQuery] = useState('');
  return <>
    <Card title="Calendar view" as="section">
      <div className="dash-row" aria-label="Calendar views">
        {MODES.map((view) => <Button key={view} aria-pressed={mode === view} onClick={() => setMode(view)}>
          {view.charAt(0).toUpperCase() + view.slice(1)}
        </Button>)}
        <Button onClick={() => setAnchor(new Date())}>Today</Button>
        {[-1, 1].map((dir) => <Button key={dir} onClick={() => setAnchor(mode === 'month'
          ? new Date(anchor.getFullYear(), anchor.getMonth() + dir, 1)
          : addDays(anchor, dir * (mode === 'week' ? 7 : 1)))}>
          {dir < 0 ? 'Previous' : 'Next'} {mode}
        </Button>)}
      </div>
      <form className="dash-search" role="search" aria-label="Search Calendar" onSubmit={(e) => {
        e.preventDefault();
        setQuery(String(new FormData(e.currentTarget).get('q') ?? '').trim());
      }}>
        <input name="q" type="search" maxLength={200} aria-label="Find events" />
        <Button type="submit">Search</Button>
      </form>
    </Card>
    <CalendarDays key={q} app={app} days={range(anchor, mode)} month={mode === 'month'} q={q} onNew={onNew} />
  </>;
}

function useCalendarRecords(app: BuiltinApp, q: string, interval = 0, options?: { clearOnUnavailable: boolean }) {
  const client = useBuiltinClient();
  return usePoll(async () => {
    const results: BuiltinRecord[] = [];
    const cursors = new Set<string>();
    let cursor: string | undefined;
    do {
      const page = await listRecords(client, app.id, q, cursor);
      results.push(...page.records);
      cursor = page.next;
      if (cursor) {
        if (cursors.has(cursor)) throw new Error('Calendar returned a repeated page.');
        cursors.add(cursor);
      }
    } while (cursor);
    return results;
  }, interval, undefined, options);
}

export function CalendarAgenda({ app, day, nextOnly = false }: { app: BuiltinApp; day: Date; nextOnly?: boolean }) {
  const pages = useCalendarRecords(app, '', 30_000, { clearOnUnavailable: true });
  const locale = agendaDateLocale(useLocale());
  const start = addDays(day, 0);
  const end = addDays(day, 1);
  const time = new Intl.DateTimeFormat(locale, { hour: 'numeric', minute: '2-digit' });
  const dateTime = new Intl.DateTimeFormat(locale, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
  const format = (value: Date) => (value >= start && value < end ? time : dateTime).format(value);

  return <>
    {pages.error && pages.data && <p role="status">Calendar could not refresh. Showing the last schedule.</p>}
    <Load res={pages} what="Calendar events">{(records) => {
      const scheduled = records.flatMap((record) => {
        const details = event(record);
        if (!details) return [];
        const begin = new Date(details.starts_at);
        const finish = new Date(details.ends_at);
        return finish > begin && (nextOnly ? begin >= day : begin < end && finish > start) ? [{ record, begin, finish }] : [];
      }).sort((a, b) => +a.begin - +b.begin);

      if (nextOnly) {
        const next = scheduled[0];
        return next ? <p><Link to={`${app.route}/records/${encodeURIComponent(next.record.id)}`}>{next.record.title}</Link>
          {' · '}<time dateTime={next.begin.toISOString()}>{format(next.begin)}</time></p> : <p>No upcoming events.</p>;
      }
      if (!scheduled.length) return <p>No events scheduled today.</p>;
      let latestEnd = -Infinity;
      return <ul className="dash-stack">{scheduled.map(({ record, begin, finish }, index) => {
        const next = scheduled[index + 1];
        const overlaps = +begin < latestEnd || (next !== undefined && next.begin < finish);
        latestEnd = Math.max(latestEnd, +finish);
        return <li key={record.id}>
          <Link to={`${app.route}/records/${encodeURIComponent(record.id)}`}>{record.title}</Link>
          <div><time dateTime={begin.toISOString()}>{format(begin)}</time> – <time dateTime={finish.toISOString()}>{format(finish)}</time>
            {overlaps && <> · Overlaps another event</>}</div>
        </li>;
      })}</ul>;
    }}</Load>
  </>;
}

function CalendarDays({ app, days, month, q, onNew }: { app: BuiltinApp; days: Date[]; month: boolean; q: string; onNew?: () => void }) {
  const pages = useCalendarRecords(app, q);

  const link = (record: BuiltinRecord) => `${app.route}/records/${encodeURIComponent(record.id)}`;
  const title = new Intl.DateTimeFormat(undefined, month
    ? { month: 'long', year: 'numeric' } : { dateStyle: 'long' }).format(days[0]);
  return <Card title={title} as="section">
    <Load res={pages} what="Calendar events">{(records) => {
      if (!records.length) return q ? <p role="status">No events match “{q}”.</p>
        : <EmptyState icon="clock" title="No events yet"
          action={onNew && <Button variant="primary" onClick={onNew}>Add your first event</Button>}>
          Events keep a start and end time, notes and an optional reminder that arrives in your inbox.
        </EmptyState>;
      const entries = records.map((record) => ({ record, detail: event(record) }));
      const scheduled = entries.flatMap(({ record, detail }) => detail
        ? [{ record, begin: new Date(detail.starts_at), end: new Date(detail.ends_at) }] : [])
        .sort((a, b) => +a.begin - +b.begin);
      const unscheduled = entries.filter(({ detail }) => !detail);
      return <>
        <div className={month ? 'builtin-calendar-month' : 'dash-stack'}>
          {days.map((day, i) => {
            const sameDay = scheduled.filter(({ begin, end }) => begin < addDays(day, 1) && end > day);
            return <section key={day.toISOString()}
              style={month && i === 0 ? { gridColumnStart: (day.getDay() + 6) % 7 + 1 } : undefined}>
              <h3>{day.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })}</h3>
              {!!sameDay.length && <ul>{sameDay.map(({ record, begin }) =>
                <li key={record.id}><Link to={link(record)}>{record.title}</Link>{!month && begin >= day
                  ? ` · ${begin.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })}` : ''}</li>,
              )}</ul>}
            </section>;
          })}
        </div>
        {!!unscheduled.length && <section><h3>Unscheduled</h3><ul>{unscheduled.map(({ record }) =>
          <li key={record.id}><Link to={link(record)}>{record.title}</Link></li>,
        )}</ul></section>}
      </>;
    }}</Load>
  </Card>;
}

const presentation: BuiltinRecordPresentation = {
  label: 'event',
  Body: CalendarDetails,
  BodyField: CalendarFields,
  encodeBody: encodeEvent,
  List: CalendarList,
};
export default presentation;
