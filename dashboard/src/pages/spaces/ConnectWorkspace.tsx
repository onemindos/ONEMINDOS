// SPDX-License-Identifier: Apache-2.0
import type { components } from '@onemind/sdk';
import { Button, Card, StatusPill } from '@onemind/ui';
import { Link, useNavigate } from 'react-router';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { useShell } from '../../shell/Shell';
import { selectSpace, spaceCapacity, type Space } from '../../shell/spaces/model';
import { useOptionalSpacesController } from '../../shell/spaces/SpacesController';
import { useSpacesDesktop } from '../../shell/spacesDesktop';
import { Load } from '../parts';

const preset: Space = {
  id: 'connect-workspace', name: 'Connect', kind: 'panels', place_id: null, layout: 'main-two',
  split: 0.6, wallpaper: 'contour',
  slots: [{ tabs: ['connected-accounts'], active_tab: 0 }, { tabs: ['add-machine'], active_tab: 0 },
    { tabs: ['connection-permissions'], active_tab: 0 }],
};

const providers = [
  { id: 'todoist', name: 'Todoist', settings: '/connect/todoist' },
  { id: 'github', name: 'GitHub', settings: '/backups' },
  { id: 'google-drive', name: 'Google Drive' },
  { id: 'google-calendar', name: 'Google Calendar' },
];
type Provider = typeof providers[number];
type ConnectorStatus = components['schemas']['ConnectorStatus'];

export function OpenConnectWorkspace() {
  const { mock } = useSignedIn();
  const { role } = useShell();
  const { enabled } = useSpacesDesktop();
  const store = useOptionalSpacesController();
  const navigate = useNavigate();
  if (mock || role !== 'owner' || !enabled || !store?.doc || store.error || store.doc.active_space_id === preset.id) return null;
  const exists = store.doc.spaces.some(space => space.id === preset.id);
  if (!exists && store.doc.spaces.length >= spaceCapacity(store.doc)) return <p className="om-hint">Remove a Space to make room for Connect.</p>;
  return <Button size="sm" variant="secondary" onClick={() => {
    store.update(doc => {
      if (doc.spaces.some(space => space.id === preset.id)) return selectSpace(doc, preset.id);
      if (doc.spaces.length >= spaceCapacity(doc)) return doc;
      return { ...doc, active_space_id: preset.id, spaces: [...doc.spaces, preset] };
    });
    navigate('/spaces');
  }}>Open Connect workspace</Button>;
}

export function ConnectedAccounts() {
  const { token, mock } = useSignedIn();
  const { role } = useShell();
  return <Card title="Connected accounts">
    {mock ? <p>Connect to a hub to see external account status.</p>
      : role !== 'owner' ? <p role="status">Only the owner can see external account connections.</p>
      : <ul className="dash-stack">{providers.map(provider =>
        <ConnectorRow key={`${token}:${provider.id}`} token={token} provider={provider} />,
      )}</ul>}
  </Card>;
}

function ConnectorRow({ token, provider }: { token: string; provider: Provider }) {
  const sdk = useGateway(token);
  const status = usePoll(() => viaSdk(() => sdk.call<ConnectorStatus>({
    method: 'GET', path: `/v1/connectors/${provider.id}`,
  })), 30_000);
  return <li>
    <h3>{provider.name}</h3>
    <Load res={status.error ? { ...status, data: undefined } : status} what={`${provider.name} connection`}>{connection => <>
      {connection.unavailable_reason
        ? <p><StatusPill tone="warn" label="Unavailable" /> {connection.unavailable_reason}</p>
        : <StatusPill tone={connection.connected ? 'ok' : 'neutral'} label={connection.connected ? 'Connection saved' : 'Disconnected'} />}
      {connection.last && <p>Last import: {connection.last.files != null ? `${connection.last.files} files` : `${connection.last.tasks} tasks`}</p>}
      {provider.settings && <p><Link to={provider.settings}>{provider.id === 'github' ? 'Open GitHub Issues backup settings' : 'Manage Todoist'}</Link></p>}
    </>}</Load>
  </li>;
}

export function ConnectionPermissions() {
  const { role } = useShell();
  const { mock } = useSignedIn();
  return <Card title="Agent permissions">
    {mock || role !== 'owner' ? <p role="status">An owner can manage agent permissions on the hub.</p> : <ul className="dash-stack">
      <li><Link to="/settings/permissions/modes">Open permission modes</Link></li>
      <li><Link to="/settings/permissions/rules">Open approval rules</Link></li>
    </ul>}
  </Card>;
}
