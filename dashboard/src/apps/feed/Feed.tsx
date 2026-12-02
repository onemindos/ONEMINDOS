// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import type { components } from '@onemind/sdk';
import { Button, Card, PageHeader } from '@onemind/ui';
import { Link } from 'react-router';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load } from '../../pages/parts';
import { useBuiltinClient } from '../registry';

type AuditRecord = components['schemas']['AuditRecord'];
type AuditVerify = components['schemas']['AuditVerify'];
const WINDOW = 200;

export function Feed() {
  const [filter, setFilter] = useState('');
  return <div className="dash-stack">
    <PageHeader title="Feed" />
    <Card title="Filter recent events">
      <form className="dash-form" onSubmit={(event) => {
        event.preventDefault();
        const fields = new FormData(event.currentTarget);
        const query = new URLSearchParams();
        for (const name of ['event', 'place_id', 'node_id']) {
          const value = String(fields.get(name) ?? '').trim();
          if (value) query.set(name, value);
        }
        setFilter(query.toString());
      }}>
        <label>Kind <input className="om-input" name="event" maxLength={100} /></label>
        <label>Place ID <input className="om-input" name="place_id" maxLength={100} /></label>
        <label>Node ID <input className="om-input" name="node_id" maxLength={100} /></label>
        <Button type="submit">Apply filters</Button>
      </form>
    </Card>
    <FeedRows key={filter} filter={filter} />
  </div>;
}

function FeedRows({ filter }: { filter: string }) {
  const client = useBuiltinClient();
  const rows = usePoll(async () => {
    const verified = await viaSdk(() => client.call<AuditVerify>({ method: 'GET', path: '/v1/audit/verify' }));
    const query = new URLSearchParams(filter);
    query.set('limit', String(WINDOW));
    query.set('after_seq', String(Math.max(0, (verified.head?.seq ?? 0) - WINDOW)));
    return viaSdk(() => client.call<AuditRecord[]>({ method: 'GET', path: `/v1/audit/events?${query}` }));
  }, 20_000);
  return <Card title="Box events">
    <p>From the latest {WINDOW} entries in this box’s audit log. <Link to="/activity">Open Activity</Link>.</p>
    <Load res={rows} what="Feed events">{(events) => events.length ? <ol>
      {[...events].reverse().map((row) => <li key={row.seq}>
        <time dateTime={row.ts}>{new Date(row.ts).toLocaleString()}</time> · {row.event}
      </li>)}
    </ol> : <p role="status">No matching events in this window.</p>}</Load>
  </Card>;
}
