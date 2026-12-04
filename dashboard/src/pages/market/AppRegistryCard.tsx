// SPDX-License-Identifier: Apache-2.0
// Market 2.0 (M2-8, #1516): every app on the box from the one registry (built-in, Market, custom, community and
// desktop), so the Installed screen no longer has to know each list. A row exists only while its app is installed.
import { Link } from 'react-router';
import { Card } from '@onemind/ui';
import { readRegistry, type RegistryRow } from '../../data/marketCatalogue';
import { useGateway } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { href } from '../../shell/routes';
import { Load } from '../parts';

const KIND: Record<RegistryRow['kind'], string> = { builtin: 'Built in', market: 'Market', custom: 'Custom', community: 'Community source', desktop: 'Desktop app' };

export function AppRegistryCard() {
  const { token, mock } = useSignedIn();
  if (mock) return null;
  return <Live token={token} />;
}

function Live({ token }: { token: string }) {
  const client = useGateway(token);
  const registry = usePoll(() => readRegistry(client), 30_000);
  return (
    <Card title="Every app on this box" as="section">
      <Load res={registry} what="Loading the app registry">{(rows) => rows.length === 0
        ? <p role="status">No apps are registered for this account.</p>
        : <ul aria-label="App registry">{rows.map((r) => <li key={`${r.kind}:${r.id}`}>
          {r.open.route ? <Link to={r.open.route}>{r.name}</Link> : r.name} · {KIND[r.kind]}
          {r.open.flatpak && !r.open.route ? <> · <Link to={href.desktopApps}>Manage in Desktop apps</Link></> : null}
        </li>)}</ul>}</Load>
    </Card>
  );
}
