// SPDX-License-Identifier: Apache-2.0
import { Link } from 'react-router';
import { Button, Card } from '@onemind/ui';
import { useSignedIn } from '../../session';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { formatDate } from '../../i18n';

const eventLimit = 100;

export function LegacyActivity() {
  const { token, mock } = useSignedIn();
  const gateway = useGateway(token);
  const activity = usePoll(async () => {
    if (mock) return [];
    return viaSdk(async () => {
      const verified = await gateway.audit.verify();
      const afterSeq = Math.max(0, (verified.head?.seq ?? 0) - eventLimit);
      const { records } = await gateway.audit.list({ afterSeq, limit: eventLimit });
      return records.filter(entry => /^(legacy|agent|agents)\./.test(entry.event)
        || entry.principal?.kind === 'agent').reverse();
    });
  }, 30_000);

  return <Card title="Legacy and agent activity">
    {mock ? <p>Connect to a hub to read activity.</p>
      : activity.error ? <p role="status">Activity is unavailable for this account.{' '}
        <Button onClick={() => void activity.reload()}>Retry</Button></p>
      : activity.data === undefined ? <p role="status">Loading activity…</p>
      : activity.data.length ? <ul className="om-overview-rows">
        {activity.data.map(entry => <li key={entry.seq}>
          <Link to={`/activity?entry=${entry.seq}`}>{entry.event.replaceAll('.', ' ')}</Link>{' '}
          {entry.principal?.id && <span>{entry.principal.id}</span>}{' '}
          <time dateTime={entry.ts}>{formatDate(entry.ts, { dateStyle: 'medium', timeStyle: 'short' })}</time>
        </li>)}
      </ul> : <p>No recent Legacy or agent activity.</p>}
  </Card>;
}
