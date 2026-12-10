// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { Button, Card, PageHeader } from '@onemind/ui';
import type { components } from '@onemind/sdk';
import { Link, useNavigate } from 'react-router';
import { formatDate } from '../../i18n';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { useShell } from '../../shell/Shell';
import { editSpace, selectSpace, spaceCapacity, type Space } from '../../shell/spaces/model';
import { useOptionalSpacesController } from '../../shell/spaces/SpacesController';
import { useSpacesDesktop } from '../../shell/spacesDesktop';
import { Load } from '../parts';

const preset: Space = {
  id: 'security-workspace', name: 'Security', kind: 'panels', place_id: null, layout: 'main-two',
  split: 0.58, wallpaper: 'signal',
  slots: [{ tabs: ['security-workspace'], active_tab: 0 }, { tabs: ['cameras'], active_tab: 0 },
    { tabs: ['security-review'], active_tab: 0 }],
};

function OpenSecurityWorkspace({ site }: { site: string }) {
  const { enabled } = useSpacesDesktop();
  const store = useOptionalSpacesController();
  const navigate = useNavigate();
  if (!enabled || !store?.doc || store.error || store.doc.active_space_id === preset.id) return null;
  const exists = store.doc.spaces.some(space => space.id === preset.id);
  if (!exists && store.doc.spaces.length >= spaceCapacity(store.doc)) return <p className="om-hint">Remove a Space to make room for Security.</p>;
  return <Button size="sm" variant="secondary" onClick={() => {
    store.update(doc => {
      if (doc.spaces.some(space => space.id === preset.id)) return selectSpace(doc, preset.id);
      if (doc.spaces.length >= spaceCapacity(doc)) return doc;
      const space = { ...preset, place_id: site || null };
      return { ...doc, active_space_id: space.id, spaces: [...doc.spaces, space] };
    });
    navigate('/spaces');
  }}>Open Security workspace</Button>;
}

export function SecurityWorkspace() {
  const { token, mock } = useSignedIn();
  return mock ? <div className="dash-stack"><PageHeader title="Security" /><p>Connect to a hub to see its alerts.</p></div>
    : <SecurityAlerts key={token} token={token} />;
}

function SecurityAlerts({ token }: { token: string }) {
  const sdk = useGateway(token);
  const store = useOptionalSpacesController();
  const [localSite, setLocalSite] = useState('');
  const active = store?.doc?.active_space_id === preset.id ? store.doc.spaces.find(space => space.id === preset.id) : undefined;
  const site = active ? active.place_id ?? '' : localSite;
  const sites = usePoll(() => viaSdk(sdk.maps.sites), 60_000);
  const alerts = usePoll(() => viaSdk(() => sdk.call<components['schemas']['AlertView'][]>({
    method: 'GET', path: '/v1/alerts?state=open',
  })), 15_000);
  const choices = sites.error ? undefined : sites.data;
  const siteKnown = choices?.some(row => row.id === site);

  function choose(id: string) {
    if (!store || !active) { setLocalSite(id); return; }
    store.update(doc => {
      const current = doc.spaces.find(space => space.id === preset.id);
      return current && doc.active_space_id === current.id ? editSpace(doc, { ...current, place_id: id || null }) : doc;
    });
  }

  return <div className="dash-stack">
    <PageHeader title="Security" actions={<OpenSecurityWorkspace site={siteKnown ? site : ''} />} />
    <Card title="Open alerts">
      <label>Site{' '}
        <select value={site} disabled={!choices} onChange={event => choose(event.currentTarget.value)}>
          <option value="">All sites</option>
          {site && !siteKnown && <option value={site}>Site unavailable</option>}
          {choices?.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}
        </select>
      </label>
      {sites.error && <p role="status">Site names are unavailable.</p>}
      {site && !siteKnown ? <p role="status">{sites.loading ? 'Loading the selected site…' : 'The selected site is unavailable.'}</p>
        : <Load res={alerts.error ? { ...alerts, data: undefined } : alerts} what="security workspace alerts">{rows => {
          const visible = rows.filter(alert => !site || alert.subject.site_id === site);
          return visible.length ? <ul className="dash-stack" aria-label="Open site alerts">{visible.map(alert =>
            <li key={alert.id}>
              <strong>{alert.title}</strong> · {alert.severity}
              <div>Opened <time dateTime={alert.opened_at}>{formatDate(alert.opened_at, { dateStyle: 'medium', timeStyle: 'short' })}</time></div>
              {alert.body && <p>{alert.body}</p>}
            </li>,
          )}</ul> : <p>{site ? 'No open alerts for this site.' : 'No open alerts reported.'}</p>;
        }}</Load>}
    </Card>
  </div>;
}

export function SecurityReview() {
  const { mock, canDecide } = useSignedIn();
  const { role } = useShell();
  return <Card title="Review">
    {mock ? <p>Connect to a hub to review its alerts and activity.</p> : <ul className="dash-stack">
      <li><Link to="/alerts">Review alerts</Link></li>
      <li><Link to="/activity">Review activity</Link></li>
      {role === 'owner' && canDecide === 'yes' && <li><Link to="/approvals">Open Approvals</Link></li>}
    </ul>}
  </Card>;
}
