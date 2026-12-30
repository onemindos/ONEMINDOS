// SPDX-License-Identifier: Apache-2.0
import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
import { OneMind, type components } from '@onemind/sdk';
import { Button, Card } from '@onemind/ui';
import { ApiError, type CatalogApp } from '../api/types';
import { isActive } from '../data/adapters';
import { POLL_MS, useHub } from '../data/hub';
import { isLocked } from '../lib/browserSession';
import { optionalStatusFetch, viaSdk } from '../lib/gateway';
import { useSession, useSignedIn } from '../session';
import { href } from '../shell/routes';

const APP_ID = 'ollama';
const SOURCE = 'https://github.com/ollama/ollama';
// checked_at can lead hub.now: the Date header drops up to 1 s and the page clock ticks once a second.
const CLOCK_ROUNDING_MS = 2_000;
// GET /v1/apps/{id} §12.15 reports health and placement from the same live pod read.
type AppHealth = { health?: { state?: string; checked_at?: string | null; observed_node_id?: string } };
type Placement = components['schemas']['AppPlacement'];

const STATUS_TIMEOUT_MS = 8_000;

type StatusRead<T> = { data?: T; error?: ApiError; loading: boolean };

function useOptionalStatus<T>(path: string, interval: number) {
  const { token, mock } = useSignedIn();
  const { signOut } = useSession();
  const [read, setRead] = useState<StatusRead<T>>({ loading: true });
  const active = useRef<AbortController | null>(null);
  const reload = useCallback(() => {
    active.current?.abort();
    const request = new AbortController();
    active.current = request;
    setRead({ loading: true });
    const deadline = window.setTimeout(() => {
      if (active.current !== request) return;
      active.current = null;
      request.abort();
      setRead({ loading: false, error: new ApiError(0, 'network', 'Status check timed out', 'status_timeout') });
    }, STATUS_TIMEOUT_MS);
    request.signal.addEventListener('abort', () => window.clearTimeout(deadline), { once: true });

    // Give this read its own abort signal through headers and body. An in-flight
    // shared read must not hold up the next attempt.
    const client = new OneMind({
      baseUrl: window.location.origin,
      token,
      fetch: (input, init) => optionalStatusFetch(input, { ...init, signal: request.signal }),
    });
    void viaSdk(() => client.call<T>({ method: 'GET', path, retry: false })).then(data => {
      if (active.current === request) setRead({ loading: false, data });
    }, (error: unknown) => {
      if (active.current !== request) return;
      const failure = error instanceof ApiError ? error : new ApiError(0, 'unknown', String(error));
      if (failure.code === 'unauthenticated' && !isLocked(failure)) signOut();
      setRead({ loading: false, error: failure });
    }).finally(() => {
      window.clearTimeout(deadline);
      if (active.current === request) active.current = null;
    });
  }, [path, signOut, token]);

  useEffect(() => {
    if (mock) return;
    reload();
    const timer = window.setInterval(reload, interval);
    window.addEventListener('offline', reload);
    window.addEventListener('online', reload);
    return () => {
      active.current?.abort();
      active.current = null;
      window.clearInterval(timer);
      window.removeEventListener('offline', reload);
      window.removeEventListener('online', reload);
    };
  }, [interval, mock, reload]);

  return { ...read, reload };
}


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
  const report = useOptionalStatus<Placement>('/v1/apps/ollama/placement', POLL_MS);
  const observed = useOptionalStatus<AppHealth>('/v1/apps/ollama', POLL_MS);
  const request = hub.actionList.find(a => a.params.app_id === APP_ID && a.type.startsWith('app.'));
  const completion = request && !isActive(request) ? request.id : undefined;
  const refreshPlacement = report.reload;
  const refreshObserved = observed.reload;
  useEffect(() => {
    if (!completion) return;
    void refreshPlacement();
    void refreshObserved();
  }, [completion, refreshPlacement, refreshObserved]);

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
        : observed.error?.reason === 'status_timeout' ? 'Workload health check timed out'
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
  const catalog = useOptionalStatus<CatalogApp[]>('/v1/apps', POLL_MS * 3);
  const completion = hub.actionList.find(a => a.params.app_id === APP_ID && a.type.startsWith('app.') && !isActive(a))?.id;
  const refreshCatalog = catalog.reload;
  useEffect(() => {
    if (!mock && completion) refreshCatalog();
  }, [completion, mock, refreshCatalog]);
  const app = Array.isArray(catalog.data) ? catalog.data.find(a => a.id === APP_ID && a.source === SOURCE && !a.custom_source) : undefined;
  const catalogStatus = mock ? 'Unknown. Connect to a gateway to check its catalog.'
    : catalog.loading ? 'Checking the gateway catalog…'
    : catalog.error?.reason === 'status_timeout' ? 'Catalog check timed out. Try again.'
    : catalog.error?.code === 'network' ? 'Gateway unreachable. Reconnect to the gateway and try again.'
    : catalog.error?.status === 403 ? 'Access denied. Ask the owner to check the catalog.'
    : catalog.error || !Array.isArray(catalog.data) ? 'Unknown. The gateway catalog could not be refreshed.'
    : 'Unavailable. This gateway did not offer the approved Ollama entry.';

  return <div className="dash-stack">
    <h2>Optional Features</h2>
    <Planned title="AI Connections" reason="This page has no approved provider for local AI clients."
      section="agents" destination="Review existing agents and MCP access" />
    {app && !mock ? <LocalModel key={hub.instance.data?.hub_node_id} app={app} /> : <Card title="Local model support" level={3}>
      <p role="status">{catalogStatus}</p>
      <UnavailableActions reason="Lifecycle actions require a verified catalog and machine target" />
      {!mock && <Button onClick={catalog.reload}>Check catalog again</Button>}
    </Card>}
    <Planned title="Video engine (MediaMTX)" reason="This page has no supported video engine provider." />
    <Planned title="Device integrations" reason="This page has no supported device integration provider."
      section="devices" destination="Review your devices and machines" />
  </div>;
}
