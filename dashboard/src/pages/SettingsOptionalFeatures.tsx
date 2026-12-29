// SPDX-License-Identifier: Apache-2.0
import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import type { components } from '@onemind/sdk';
import { Button, Card } from '@onemind/ui';
import type { CatalogApp } from '../api/types';
import { isActive } from '../data/adapters';
import { POLL_MS, useHub } from '../data/hub';
import { useGateway, viaSdk } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { href } from '../shell/routes';

const APP_ID = 'ollama';
const SOURCE = 'https://github.com/ollama/ollama';
type AppState = components['schemas']['AppStateView'];
type Placement = components['schemas']['AppPlacement'];

function UnavailableActions({ reason }: { reason: string }) {
  return <fieldset disabled>
    <legend>{reason}</legend>
    <Button>Install</Button>{' '}<Button>Enable</Button>{' '}<Button>Permissions</Button>{' '}<Button>Uninstall</Button>
  </fieldset>;
}

function Planned({ title, reason, section, destination }: {
  title: string; reason: string; section?: string; destination?: string;
}) {
  return <Card title={title} level={3}>
    <p><strong>Unavailable.</strong> {reason}</p>
    <UnavailableActions reason="Lifecycle actions require a supported provider" />
    {section && <p><Link to={href.setting(section)}>{destination}</Link></p>}
  </Card>;
}

function LocalModel({ app }: { app: CatalogApp }) {
  const hub = useHub();
  const { token } = useSignedIn();
  const gateway = useGateway(token);
  const report = usePoll(() => viaSdk(() => gateway.call<Placement>({
    method: 'GET', path: '/v1/apps/ollama/placement',
  })), POLL_MS);
  const observed = usePoll(() => viaSdk(() => gateway.call<AppState>({
    method: 'GET', path: '/v1/app-state',
  })), POLL_MS);
  const request = hub.actionList.find(a => a.params.app_id === APP_ID && a.type.startsWith('app.'));
  const completion = request && !isActive(request) ? request.id : undefined;
  const refreshApp = hub.apps.reload;
  const refreshPlacement = report.reload;
  const refreshObserved = observed.reload;
  useEffect(() => {
    if (!completion) return;
    void refreshApp();
    void refreshPlacement();
    void refreshObserved();
  }, [completion, refreshApp, refreshPlacement, refreshObserved]);

  const hubID = hub.instance.data?.hub_node_id;
  const machine = hub.nodes.data?.find(n => n.node_id === hubID);
  const machineOnline = !!machine && hub.nodeStatus(machine) === 'online';
  const fit = machineOnline && !report.error ? report.data?.fit?.nodes.find(n => n.node_id === hubID) : undefined;
  const row = !observed.error ? observed.data?.items.find(item => item.app === APP_ID) : undefined;
  const onThisHub = !!hubID && row?.node === hubID;
  const health = app.status === 'installed' && row && onThisHub && machineOnline ? row.state : 'unknown';
  const fitText = fit?.verdict === 'yes' ? 'Fits this hub'
    : fit?.verdict === 'yes-but-slow' ? 'Fits with limits'
    : fit?.verdict === 'not-on-this-machine' ? 'Unsupported on this hub' : 'Unknown';
  const lifecycle = app.status === 'not_installed' ? 'Available in Market. Not installed.'
    : app.status === 'stopped' ? 'Installed. Stopped according to the gateway.'
    : app.status === 'failed' ? 'The gateway recorded a failed operation.'
    : app.status === 'installed' ? 'Installed. See health below.'
    : isActiveStatus(app.status) ? 'The gateway reports a change in progress.' : 'Unknown';

  return <Card title="Local model support" level={3} subtitle="Ollama runtime">
    <p role="status">{lifecycle}</p>
    <dl>
      <dt>Target</dt><dd>{machine?.hostname || hubID || 'Unknown'}{machine?.arch && ` · ${machine.arch}`}{machine && !machineOnline && ' · offline or stale'}</dd>
      <dt>Provider</dt><dd>OneMind Market · <a href={SOURCE}>Ollama source</a>{app.version && ` · catalog version ${app.version}`}</dd>
      <dt>Download and disk cost</dt><dd>Unknown. The gateway does not report measured sizes for this runtime and its models.</dd>
      <dt>Hardware fit</dt><dd>{fitText}{fit?.reasons.length ? ` · ${fit.reasons.join(' ')}` : ''}</dd>
      <dt>Permissions and exposure</dt><dd>Current access and exposure on this machine are unknown. No access can be granted here.</dd>
      <dt>Startup</dt><dd>{app.status === 'stopped' ? 'Stopped in Market. Startup after reboot has not been verified.' : 'Startup after reboot is unknown.'}</dd>
      <dt>Last reported health on this hub</dt><dd>{health === 'running' ? 'Workload running according to the gateway'
        : health === 'starting' ? 'Starting' : health === 'needs_attention' ? 'Needs attention' : 'Unknown'}</dd>
    </dl>
    {app.status === 'installed' && row?.node && !onThisHub && <p>The gateway reports this workload on a different machine.</p>}
    {(report.error || observed.error) && <p role="status">Machine fit or health could not be refreshed. <Button onClick={() => {
      void refreshPlacement();
      void refreshObserved();
    }}>Check machine again</Button></p>}
    {request && !hub.actions.error && <p>Latest request <Link to={href.approval(request.id)}>{request.state.replaceAll('_', ' ')}</Link></p>}
    <UnavailableActions reason={report.error || report.data?.targeted_lifecycle !== 'unsupported'
      ? 'Machine-scoped lifecycle support could not be verified'
      : 'The provider cannot bind start or stop to a single machine'} />
    <p>Market handles installation and app lifecycle requests. Review the package and target before requesting a change.</p>
    <Link to={href.app(APP_ID)}>Review Ollama in Market</Link>
  </Card>;
}

function isActiveStatus(status: string) {
  return ['installing', 'starting', 'stopping', 'restarting', 'updating', 'configuring', 'removing', 'rolling_back'].includes(status);
}

export function SettingsOptionalFeatures() {
  const hub = useHub();
  const { mock } = useSignedIn();
  const { reload } = hub.apps;
  const [connection, setConnection] = useState<'online' | 'offline' | 'checking'>(() =>
    navigator.onLine ? 'checking' : 'offline');
  useEffect(() => {
    if (mock) return;
    let version = 0;
    const offline = () => {
      version += 1;
      setConnection('offline');
      void reload();
    };
    const online = () => {
      const check = ++version;
      setConnection('checking');
      void reload().then(() => {
        if (check === version) setConnection('online');
      });
    };
    if (navigator.onLine) online();
    window.addEventListener('offline', offline);
    window.addEventListener('online', online);
    return () => {
      version += 1;
      window.removeEventListener('offline', offline);
      window.removeEventListener('online', online);
    };
  }, [mock, reload]);

  const app = hub.apps.data?.find(a => a.id === APP_ID && a.source === SOURCE && !a.custom_source);
  const hidden = mock || connection !== 'online' || hub.apps.error || hub.freshness === 'offline' || hub.freshness === 'stale';
  const catalogStatus = mock ? 'Unknown. Connect to a gateway to check its catalog.'
    : connection === 'offline' || hub.freshness === 'offline' || hub.apps.error?.status === 0 ? 'Offline. Reconnect to the gateway and try again.'
    : hub.apps.error?.status === 403 ? 'Access denied. Ask the owner to check the catalog.'
    : hub.apps.error || hub.freshness === 'stale' ? 'Unknown. The gateway catalog could not be refreshed.'
    : connection === 'checking' || hub.apps.loading ? 'Checking the gateway catalog…' : 'Unavailable. This gateway did not offer the approved Ollama entry.';

  return <div className="dash-stack">
    <h2>Optional Features</h2>
    <Planned title="AI Connections" reason="This page has no approved provider for local AI clients."
      section="agents" destination="Review existing agents and MCP access" />
    {app && !hidden ? <LocalModel app={app} /> : <Card title="Local model support" level={3}>
      <p role="status">{catalogStatus}</p>
      <UnavailableActions reason="Lifecycle actions require a verified catalog and machine target" />
      {!mock && <Button onClick={() => void reload()}>Check catalog again</Button>}
    </Card>}
    <Planned title="Video engine (MediaMTX)" reason="This page has no supported video engine provider." />
    <Planned title="Device integrations" reason="This page has no supported device integration provider."
      section="devices" destination="Review your devices and machines" />
  </div>;
}
