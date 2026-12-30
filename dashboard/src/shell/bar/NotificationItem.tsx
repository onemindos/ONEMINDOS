// SPDX-License-Identifier: Apache-2.0
// The clock, with everything the box has to tell this person behind it: what needs them, then the messages by app.
import { useState } from 'react';
import { Icon, NOTIFICATION_KINDS, ShellIcon, formatAgo, type ShellNotification } from '@onemind/ui';
import { formatDate } from '../../i18n';
import { NeedsYouList, useOptionalNeedsYou } from '../NeedsYou';
import { href } from '../routes';
import { BarItem } from './barItem';
import { Group, Row } from './parts';
import { NotificationRecovery } from './NotificationRecovery';

export interface Notices {
  items: readonly ShellNotification[];
  privateHidden?: boolean;
  /** Messages about something that already stands under "Needs you". */
  covered: ReadonlySet<string>;
  state: 'ready' | 'stale' | 'offline';
  ageSeconds?: number;
  alertsHref?: string;
  onRetry: () => void;
  onOpen: (item: ShellNotification) => void;
  onSetRead: (ids: string[], read: boolean) => void;
}

/** Newest first, one group for each app or part of the box, the group with the newest message on top. */
export function bySource(items: readonly ShellNotification[]): { source: string; items: ShellNotification[] }[] {
  const groups = new Map<string, ShellNotification[]>();
  for (const item of [...items].sort((a, b) => Date.parse(b.created) - Date.parse(a.created))) groups.set(item.source, [...(groups.get(item.source) ?? []), item]);
  return [...groups].map(([source, list]) => ({ source, items: list }));
}
const named = (source: string) => source ? source[0]!.toUpperCase() + source.slice(1).replace(/[-_]/g, ' ') : 'OneMind';

export function NotificationItem({ now, timeZone, notices }: { now: number; timeZone: string; notices: Notices }) {
  const needs = useOptionalNeedsYou();
  const total = notices.privateHidden ? 0 : needs?.total ?? 0;
  const at = new Date(now);
  const day = formatDate(at, { weekday: 'short', month: 'short', day: 'numeric', timeZone });
  const time = formatDate(at, { hour: 'numeric', minute: '2-digit', timeZone });
  const says = notices.privateHidden ? 'critical alert status unavailable' : total ? `${total} need${total === 1 ? 's' : ''} you` : !needs || needs.complete ? 'nothing needs you' : 'what needs you is not known yet';
  return <BarItem id="notifications" title="Notifications" label={`${day}, ${time}. Notifications: ${says}`} width="panel" className="bar-clock" content={<>
    <time dateTime={at.toISOString()}><span className="bar-day">{day}</span> {time}</time>
    {total > 0 && <span className="bar-count" aria-hidden="true">{total > 99 ? '99+' : total}</span>}
  </>}>
    {() => notices.privateHidden ? <NotificationRecovery onRetry={notices.onRetry} alertsHref={notices.alertsHref} ageSeconds={notices.ageSeconds} />
      : <Centre day={formatDate(at, { weekday: 'long', month: 'long', day: 'numeric', timeZone })} now={now} notices={notices} hasNeeds={!!needs} />}
  </BarItem>;
}

function Centre({ day, now, notices: { items, covered, state, ageSeconds, alertsHref, onRetry, onOpen, onSetRead }, hasNeeds }: { day: string; now: number; notices: Notices; hasNeeds: boolean }) {
  const [earlier, setEarlier] = useState(false);
  const messages = items.filter(item => !covered.has(item.id));
  const fresh = messages.filter(item => !item.read);
  const old = messages.length - fresh.length;
  const groups = bySource(earlier ? messages : fresh);
  return <>
    <h3 className="bar-date">{day}</h3>
    {state !== 'ready' && <p className="bar-text" role="status">The hub does not answer. This is its last report{ageSeconds === undefined ? '' : `, from ${formatAgo(ageSeconds)}`}. <button type="button" className="bar-link" onClick={onRetry}>Try again</button></p>}
    {hasNeeds && <section className="bar-group" aria-label="Needs you"><h3 className="bar-title">Needs you</h3><NeedsYouList /></section>}
    <section className="bar-group" aria-label="Messages">
      <h3 className="bar-title">Messages</h3>
      {!groups.length && <p className="bar-text">No new messages.</p>}
      {groups.map(({ source, items: list }) => {
        const unread = list.filter(item => !item.read).map(item => item.id);
        return <section className="bar-app-messages" key={source} aria-label={named(source)}>
          <header><h4>{named(source)}</h4>{unread.length > 0 && <button type="button" className="bar-link" aria-label={`Clear ${named(source)}`} onClick={() => onSetRead(unread, true)}>Clear</button>}</header>
          <ul>{list.map(item => <li key={item.id} data-read={item.read || undefined} data-severity={item.severity}>
            <a className="bar-message" href={item.href} onClick={event => { event.preventDefault(); onOpen(item); }}>
              <ShellIcon name={NOTIFICATION_KINDS[item.kind].icon} size={16} />
              <span className="bar-label"><strong>{item.title}</strong>{item.body && <span>{item.body}</span>}<span className="bar-hint">{formatAgo(Math.max(0, Math.round((now - Date.parse(item.created)) / 1000)))}</span></span>
            </a>
            {!item.read && <button type="button" className="bar-clear" aria-label={`Clear ${item.title}`} title="Clear" onClick={() => onSetRead([item.id], true)}><Icon name="x" size={14} /></button>}
          </li>)}</ul>
        </section>;
      })}
      {old > 0 && <button type="button" className="bar-link" aria-expanded={earlier} onClick={() => setEarlier(!earlier)}>{earlier ? 'Hide earlier messages' : `Show ${old} earlier`}</button>}
    </section>
    <Group label="More">
      {alertsHref && <Row href={alertsHref}>All alerts</Row>}
      <Row href={href.activity}>All activity</Row>
      <Row href={href.setting('notifications')}>Notification settings</Row>
    </Group>
  </>;
}
