// SPDX-License-Identifier: Apache-2.0
import { useCallback, useEffect, useRef, useState } from 'react';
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
// checked_at can lead hub.now: the Date header drops up to 1 s and the page clock ticks once a second.
const CLOCK_ROUNDING_MS = 2_000;
// GET /v1/apps/{id} §12.15 reports health and placement from the same live pod read.
type AppHealth = { health?: { state?: string; checked_at?: string | null; observed_node_id?: string } };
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
  const observed = usePoll(() => viaSdk(() => gateway.call<AppHealth>({
    method: 'GET', path: '/v1/apps/ollama',
  })), POLL_MS);
  const request = hub.actionList.find(a => a.params.app_id === APP_ID && a.type.startsWith('app.'));
  const completion = request && !isActive(request) ? request.id : undefined;
  const refreshApp = hub.apps.reload;
  const refreshPlacement = report.reload;
  const refreshObserved = observed.reload;
  useEffect(() => {
    const refresh = () => {
      void refreshPlacement();
      void refreshObserved();
    };
    window.addEventListener('offline', refresh);
    window.addEventListener('online', refresh);
    return () => {
      window.removeEventListener('offline', refresh);
      window.removeEventListener('online', refresh);
    };
  }, [refreshPlacement, refreshObserved]);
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
  const observation = !observed.error ? observed.data?.health : undefined;
  const onThisHub = !!hubID && observation?.observed_node_id === hubID;
  const age = hub.now - Date.parse(observation?.checked_at ?? '');
  const fresh = age >= -CLOCK_ROUNDING_MS && age <= POLL_MS * 2;
  const health = app.status === 'installed' && onThisHub && machineOnline && fresh ? observation?.state : 'unknown';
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
      <dt>Workload health on this hub</dt><dd>{health === 'healthy' ? 'Workload ready'
        : health === 'starting' ? 'Starting' : health === 'unhealthy' ? 'Needs attention'
        : observed.loading ? 'Checking workload health…'
        : observed.error?.status === 403 ? 'Access denied'
        : onThisHub && age > POLL_MS * 2 ? `Unknown. Last observation was ${Math.floor(age / 1000)} seconds ago.` : 'Unknown'}</dd>
    </dl>
    {app.status === 'installed' && fresh && observation?.observed_node_id && !onThisHub && <p>The gateway observed this workload on a different machine.</p>}
    {(report.error || observed.error) && <p role="status">Machine fit or health could not be refreshed. <Button onClick={() => {
      void refreshPlacement();
      void refreshObserved();
    }}>Check machine again</Button></p>}
    {request && !hub.actions.error && <p>Latest request <Link to={href.approval(request.id)}>{request.state.replaceAll('_', ' ')}</Link></p>}
    <fieldset disabled>
      <legend>{report.error || report.data?.targeted_lifecycle !== 'unsupported'
        ? 'Machine-scoped lifecycle support could not be verified'
        : 'The provider cannot bind these actions to a single machine'}</legend>
      <Button>Start</Button>{' '}<Button>Stop</Button>{' '}<Button>Restart</Button>{' '}<Button>Remove</Button>
    </fieldset>
    <p>Review installation, updates and available permission controls through Market.</p>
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
  const [checking, setChecking] = useState(true);
  const version = useRef(0);
  const refresh = useCallback(() => {
    const check = ++version.current;
    setChecking(true);
    void reload().then(() => {
      if (check === version.current) setChecking(false);
    });
  }, [reload]);
  useEffect(() => {
    if (mock) return;
    refresh();
    window.addEventListener('offline', refresh);
    window.addEventListener('online', refresh);
    return () => {
      version.current += 1;
      window.removeEventListener('offline', refresh);
      window.removeEventListener('online', refresh);
    };
  }, [mock, refresh]);

  const app = hub.apps.data?.find(a => a.id === APP_ID && a.source === SOURCE && !a.custom_source);
  const hidden = mock || checking || hub.apps.error;
  const catalogStatus = mock ? 'Unknown. Connect to a gateway to check its catalog.'
    : checking || hub.apps.loading ? 'Checking the gateway catalog…'
    : hub.apps.error?.status === 0 ? 'Gateway unreachable. Reconnect to the gateway and try again.'
    : hub.apps.error?.status === 403 ? 'Access denied. Ask the owner to check the catalog.'
    : hub.apps.error ? 'Unknown. The gateway catalog could not be refreshed.'
    : 'Unavailable. This gateway did not offer the approved Ollama entry.';

  return <div className="dash-stack">
    <h2>Optional Features</h2>
    <Planned title="AI Connections" reason="This page has no approved provider for local AI clients."
      section="agents" destination="Review existing agents and MCP access" />
    {app && !hidden ? <LocalModel app={app} /> : <Card title="Local model support" level={3}>
      <p role="status">{catalogStatus}</p>
      <UnavailableActions reason="Lifecycle actions require a verified catalog and machine target" />
      {!mock && <Button onClick={refresh}>Check catalog again</Button>}
    </Card>}
    <Planned title="Video engine (MediaMTX)" reason="This page has no supported video engine provider." />
    <Planned title="Device integrations" reason="This page has no supported device integration provider."
      section="devices" destination="Review your devices and machines" />
  </div>;
}
