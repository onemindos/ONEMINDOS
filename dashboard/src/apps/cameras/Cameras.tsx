// SPDX-License-Identifier: Apache-2.0
import { Link } from 'react-router';
import { Button, EmptyState, PageHeader, StateView } from '@onemind/ui';
import { openUrl } from '../../data/adapters';
import { useHub } from '../../data/hub';
import { openApp } from '../../lib/openApp';
import { Load, useBusy, useRun } from '../../pages/parts';
import { useSignedIn } from '../../session';
import { href } from '../../shell/routes';
import { useBuiltinApps } from '../registry';

const FRIGATE = 'frigate';
const AUTHENTICATED_WEB_PORT = 8971;

export function Cameras() {
  const { mock, account, principal } = useSignedIn();
  const who = account ?? principal;
  return <div className="dash-stack">
    <PageHeader title="Cameras" />
    {mock ? <p role="status">Connect to your hub to open its cameras.</p>
      : !who ? <StateView state="loading" what="Camera access" />
      : who.kind === 'person' && (who.role === 'owner' || who.role === 'adult') ? <CameraAccess />
      : <p role="status">Cameras is available to owners and adults.</p>}
  </div>;
}

function CameraAccess() {
  const registry = useBuiltinApps();
  return <Load res={registry} what="Camera access">{(rows) =>
    rows.some((app) => app.id === 'cameras') ? <FrigateStatus /> : <p role="status">Cameras is unavailable for this account.</p>
  }</Load>;
}

function FrigateStatus() {
  const { api } = useSignedIn();
  const { apps } = useHub();
  const [busy, withBusy] = useBusy();
  const run = useRun();
  if (apps.error) return <p role="status">Could not verify Frigate’s status. <Button size="sm" onClick={() => void apps.reload()}>Retry</Button></p>;
  return <Load res={apps} what="Frigate status">{(rows) => {
    const frigate = rows.find((app) => app.id === FRIGATE);
    if (!frigate) return <EmptyState icon="apps" title="Frigate is unavailable for this account">
      <Link to={href.market}>Open Market</Link>
    </EmptyState>;
    if (!frigate.installed) {
      const absent = frigate.status === 'not_installed';
      const blocked = frigate.tier === 'blocked';
      return absent ? <EmptyState icon="apps" title={blocked ? 'Frigate installation is blocked' : 'Install Frigate'}>
        <Link to={href.app(FRIGATE)}>View Frigate in Market</Link>
      </EmptyState> : <p role="status">
        Frigate is {frigate.status.replaceAll('_', ' ')}. <Link to={href.manage(FRIGATE)}>Manage Frigate</Link>
      </p>;
    }
    if (frigate.web_port !== AUTHENTICATED_WEB_PORT || !api.openAppSession) {
      return <p role="status">The authenticated Frigate portal is unavailable on this hub.</p>;
    }
    const url = openUrl(frigate);
    if (!url?.startsWith('https://')) {
      return <p role="status">Open this hub using its secure local name to watch Frigate live.</p>;
    }
    return <>
      <p>Sign in to Frigate to see its configured cameras and watch live.</p>
      <div><Button variant="primary" busy={busy} onClick={() => void withBusy(() =>
        run(() => openApp(api, url), 'Could not open Frigate live view')
      )}>Open Frigate live view</Button></div>
    </>;
  }}</Load>;
}
