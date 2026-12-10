// SPDX-License-Identifier: Apache-2.0
import { Button, Card, PageHeader } from '@onemind/ui';
import { Link, useNavigate } from 'react-router';
import { listRecords, useBuiltinApps, type BuiltinRecord } from '../../apps/registry';
import { briefOn, saveHomePrefs } from '../../data/brief';
import { formatDate } from '../../i18n';
import { appWebPath } from '../../lib/appLinks';
import { useGateway, viaSdk } from '../../lib/gateway';
import { useNow, usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { isSpaceWindowPath, selectSpace, spaceCapacity, type Space } from '../../shell/spaces/model';
import { useOptionalSpacesController } from '../../shell/spaces/SpacesController';
import { useSpacesDesktop } from '../../shell/spacesDesktop';
import { Load, useBusy, useRun } from '../parts';

const preset: Space = {
  id: 'morning-workspace', name: 'Morning briefing', kind: 'panels', place_id: null, layout: 'main-two',
  wallpaper: 'dawn', split: 0.6,
  slots: [{ tabs: ['morning-agenda'], active_tab: 0 }, { tabs: ['morning-briefing'], active_tab: 0 },
    { tabs: ['activity'], active_tab: 0 }],
};

function OpenMorningWorkspace() {
  const { enabled } = useSpacesDesktop();
  const store = useOptionalSpacesController();
  const navigate = useNavigate();
  if (!enabled || !store?.doc || store.error || store.doc.active_space_id === preset.id) return null;
  const exists = store.doc.spaces.some(space => space.id === preset.id);
  if (!exists && store.doc.spaces.length >= spaceCapacity(store.doc)) return <p className="om-hint">Remove a Space to make room for Morning briefing.</p>;
  return <Button size="sm" variant="secondary" onClick={() => {
    store.update(doc => {
      if (doc.spaces.some(space => space.id === preset.id)) return selectSpace(doc, preset.id);
      if (doc.spaces.length >= spaceCapacity(doc)) return doc;
      return { ...doc, active_space_id: preset.id, spaces: [...doc.spaces, preset] };
    });
    navigate('/spaces');
  }}>Open morning workspace</Button>;
}

export function MorningBriefing() {
  const { mock, token } = useSignedIn();
  return <div className="dash-stack">
    <PageHeader title="Morning briefing" actions={!mock && <OpenMorningWorkspace />} />
    {mock ? <p>Connect to a hub to see your briefing.</p> : <BriefingPreferences key={token} token={token} />}
  </div>;
}

function BriefingPreferences({ token }: { token: string }) {
  const sdk = useGateway(token);
  const prefs = usePoll(() => viaSdk(sdk.me.home.get), 30_000);
  const run = useRun();
  const [busy, withBusy] = useBusy();
  return <Card title="OneMind brief">
    <Load res={prefs.error ? { ...prefs, data: undefined } : prefs} what="briefing preferences">{({ home }) => {
      const enabled = briefOn(home);
      return <>
        {enabled ? <LiveBrief token={token} /> : <p>The briefing is off.</p>}
        <Button size="sm" variant="ghost" busy={busy} onClick={() => void withBusy(() => run(async () => {
          await viaSdk(() => saveHomePrefs(sdk.me.home, { brief: !enabled }));
          await prefs.reload();
        }, 'Could not save the briefing preference'))}>
          {enabled ? 'Turn off briefing' : 'Turn on briefing'}
        </Button>
      </>;
    }}</Load>
  </Card>;
}

function LiveBrief({ token }: { token: string }) {
  const sdk = useGateway(token);
  const brief = usePoll(() => viaSdk(() => sdk.legacy.briefing(Intl.DateTimeFormat().resolvedOptions().timeZone)), 60_000);
  return <Load res={brief.error ? { ...brief, data: undefined } : brief} what="the briefing">{data => <>
    <p>{data.text}</p>
    <p className="om-hint">Updated <time dateTime={data.generated_at}>{formatDate(data.generated_at, { hour: 'numeric', minute: '2-digit' })}</time></p>
    {data.sections.filter(section => !['day', 'overnight', 'today'].includes(section.id)).map(section =>
      <section key={section.id}>
        <h3>{section.title}</h3>
        <ul>{section.lines.map((line, index) =>
          <li key={index}>{line.href && isSpaceWindowPath(line.href) ? <Link to={line.href}>{line.text}</Link> : line.text}</li>,
        )}</ul>
      </section>,
    )}
  </>}</Load>;
}

export function MorningAgenda() {
  const { mock, token } = useSignedIn();
  const apps = useBuiltinApps();
  return <div className="dash-stack">
    <Card title="Today's agenda">
      {mock ? <p>Connect to a hub to see your calendar.</p>
        : <Load res={apps.error ? { ...apps, data: undefined } : apps} what="available apps">{list =>
          list.some(app => app.id === 'calendar' && app.state === 'records')
            ? <CalendarAgenda key={token} token={token} />
            : <p>Calendar is unavailable for this account.</p>
        }</Load>}
    </Card>
    {!apps.error && apps.data?.some(app => app.id === 'wellness' && app.state === 'records') &&
      <Link to="/apps/wellness">Open Wellness</Link>}
  </div>;
}

function scheduledTime(record: BuiltinRecord) {
  if (record.deleted || record.kind !== 'event') return;
  try {
    const event: unknown = JSON.parse(record.body);
    if (!event || typeof event !== 'object' || !('schema_version' in event) ||
      event.schema_version !== 'onemind.calendar-event/v1' || !('starts_at' in event) ||
      !('ends_at' in event) || typeof event.starts_at !== 'string' || typeof event.ends_at !== 'string') return;
    const start = Date.parse(event.starts_at);
    const end = Date.parse(event.ends_at);
    if (Number.isFinite(start) && Number.isFinite(end) && end > start) return { start, end, record };
  } catch { /* Older calendar notes may not have dates. */ }
}

function CalendarAgenda({ token }: { token: string }) {
  const sdk = useGateway(token);
  const now = new Date(useNow(60_000));
  const today = +new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const tomorrow = +new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
  const records = usePoll(async () => {
    const events: BuiltinRecord[] = [];
    const cursors = new Set<string>();
    let cursor: string | undefined;
    do {
      const page = await listRecords(sdk, 'calendar', '', cursor);
      events.push(...page.records);
      cursor = page.next;
      if (cursor && cursors.has(cursor)) throw new Error('Calendar returned a repeated page.');
      if (cursor) cursors.add(cursor);
    } while (cursor);
    return events;
  }, 0);
  return <>
    <Load res={records.error ? { ...records, data: undefined } : records} what="Calendar events">{rows => {
      const events = rows.flatMap(record => {
        const event = scheduledTime(record);
        return event && event.start < tomorrow && event.end > today ? [event] : [];
      }).sort((a, b) => a.start - b.start);
      return events.length ? <ol className="dash-stack" aria-label="Calendar events today">{events.map(({ record, start }) => {
        const href = appWebPath('calendar', `records/${record.id}`);
        return <li key={record.id}>{href ? <Link to={href}>{record.title}</Link> : record.title}{' '}
          <time dateTime={new Date(start).toISOString()}>{formatDate(start, { dateStyle: 'short', timeStyle: 'short' })}</time>
        </li>;
      })}</ol> : <p>No calendar events today.</p>;
    }}</Load>
    <Link to="/apps/calendar">Open Calendar</Link>{' '}
    <Button size="sm" variant="ghost" onClick={() => void records.reload()}>Refresh agenda</Button>
  </>;
}
