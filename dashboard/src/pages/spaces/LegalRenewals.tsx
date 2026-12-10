// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { nextCursor, type components } from '@onemind/sdk';
import { Button, Card, PageHeader } from '@onemind/ui';
import { Link, useNavigate } from 'react-router';
import { formatDate } from '../../i18n';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { selectSpace, spaceCapacity, type Space } from '../../shell/spaces/model';
import { useOptionalSpacesController } from '../../shell/spaces/SpacesController';
import { useSpacesDesktop } from '../../shell/spacesDesktop';

const preset: Space = {
  id: 'legal-renewals', name: 'Sovereignty & Legal', kind: 'panels', place_id: null,
  layout: 'two', split: 0.5, wallpaper: 'signal',
  slots: ['legal-renewals', 'files'].map(id => ({ tabs: [id], active_tab: 0 })),
};

export function OfferLegalSpace() {
  const { enabled } = useSpacesDesktop();
  const store = useOptionalSpacesController();
  const navigate = useNavigate();
  if (!enabled || !store?.doc || store.error) return null;
  if (store.doc.spaces.length >= spaceCapacity(store.doc) && !store.doc.spaces.some(space => space.id === preset.id)) {
    return <p className="om-hint">Remove a Space to make room for Sovereignty &amp; Legal.</p>;
  }
  return <Button size="sm" variant="secondary" onClick={() => {
    store.update(doc => {
      if (doc.spaces.some(space => space.id === preset.id)) return selectSpace(doc, preset.id);
      if (doc.spaces.length >= spaceCapacity(doc)) return doc;
      return { ...doc, active_space_id: preset.id, spaces: [...doc.spaces, preset] };
    });
    navigate('/spaces');
  }}>Open Sovereignty &amp; Legal</Button>;
}

export function LegalRenewals() {
  const { mock, principal, token } = useSignedIn();
  return <div className="dash-stack">
    <PageHeader title="Sovereignty & Legal" />
    {mock ? <p>Connect to a hub to view renewal reminders.</p>
      : principal?.kind === 'person' && principal.role === 'owner' ? <Renewals key={token} token={token} />
        : <p role="status">Only an owner can view these renewal reminders.</p>}
  </div>;
}

function Renewals({ token }: { token: string }) {
  const [pages, setPages] = useState(['']);
  const cursor = pages.at(-1)!;
  return <Card title="Renewal reminders" aside={<Link to="/work">Open Work</Link>}>
    <p>In Work, add a due date and the <code>renewal</code> label to a task in your personal Inbox.</p>
    <RenewalPage key={cursor} token={token} cursor={cursor}
      previous={pages.length > 1 ? () => setPages(current => current.slice(0, -1)) : undefined}
      next={next => setPages(current => [...current, next])} />
  </Card>;
}

function RenewalPage({ token, cursor, previous, next }: {
  token: string; cursor: string; previous?: () => void; next: (cursor: string) => void;
}) {
  const sdk = useGateway(token);
  const result = usePoll(async () => {
    const query = new URLSearchParams({ view: 'inbox', limit: '100' });
    if (cursor) query.set('cursor', cursor);
    const { body, headers } = await viaSdk(() => sdk.callWithHeaders<components['schemas']['Task'][]>({
      method: 'GET', path: `/v1/work/tasks?${query}`,
    }));
    const rows = body.flatMap(task => {
      const due = task.due_at;
      return task.status !== 'done' && task.labels.includes('renewal') && due && Number.isFinite(Date.parse(due))
        ? [{ id: task.id, title: task.title, due }] : [];
    }).sort((a, b) => Date.parse(a.due) - Date.parse(b.due));
    return { rows, cursor: nextCursor(headers) };
  }, 30_000);
  const page = result.error ? undefined : result.data;
  return <>
    {result.error ? <p role="status">Could not load renewal reminders.</p>
      : !page ? <p role="status">Checking renewal reminders…</p>
      : page.rows.length ? <ul>{page.rows.map(row => <li key={row.id}>
        {row.title} · Due <time dateTime={row.due}>{formatDate(row.due, { dateStyle: 'medium' })}</time>
      </li>)}</ul>
        : <p role="status">No open renewal reminders on this page.</p>}
    <div className="dash-actions">
      {previous && <Button size="sm" variant="secondary" onClick={previous}>Previous page</Button>}
      {page?.cursor && page.cursor !== cursor && <Button size="sm" variant="secondary" onClick={() => next(page.cursor!)}>Next page</Button>}
    </div>
  </>;
}
