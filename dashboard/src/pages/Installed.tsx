// SPDX-License-Identifier: Apache-2.0
import { useNavigate, useParams } from 'react-router';
import { InstalledList, NO_ANSWER, PageHeader, type InstalledApp, type LoadState, type StoreActionRequest } from '@onemind/ui';
import { toInstalled } from '../data/adapters';
import { openAppOrSay } from '../lib/openApp';
import { useSignedIn } from '../session';
import { useHub, type Hub } from '../data/hub';
import { noAnswer } from '../data/hubState';
import { href } from '../shell/routes';
import { useShell } from '../shell/Shell';
import { StoreTabs } from './Market';
import { AppFabricState } from './AppFabricState';
import { AppManagement } from './AppManagement';
import { AppRegistryCard } from './market/AppRegistryCard';
import { OpenWith } from './default-apps/DefaultApps';

/** The list as the page shows it: "last known" only when the hub is late or silent, never while the page still asks. */
function installedState(hub: Pick<Hub, 'apps' | 'state' | 'timeOf'>): LoadState {
  const { data, error } = hub.apps;
  const answered = error && !noAnswer(error) ? error : undefined;
  if (data !== undefined) return { kind: 'ready', fetched_at: hub.timeOf(hub.apps), stale: hub.state === 'late' || hub.state === 'silent', refresh_error: answered?.message };
  if (answered) return { kind: 'error', code: answered.code, message: answered.message };
  return hub.state === 'silent' ? { kind: 'error', code: NO_ANSWER, message: '' } : { kind: 'loading' };
}

export function Installed() {
  const hub = useHub();
  const shell = useShell();
  const { api } = useSignedIn();
  const { appId } = useParams();
  const navigate = useNavigate();
  const state = installedState(hub);
  const checkedAt = hub.timeOf(hub.apps);
  // While the hub answers, the list is as fresh as its own last answer; it ages once the hub is late or silent.
  const now = checkedAt && (hub.state === 'connecting' || hub.state === 'answering') ? Date.parse(checkedAt) : hub.now;
  const installed: InstalledApp[] = (hub.apps.data ?? []).filter((a) => a.installed || ['stopped', 'failed', 'unknown', 'starting', 'stopping', 'restarting', 'updating', 'configuring', 'removing'].includes(a.status)).map((a) => toInstalled(a, checkedAt));

  const onRequest = (req: StoreActionRequest) => {
    // Data deletion is a separate owner-only action, not a remove option.
    if (req.type === 'app.delete_data' || req.params.keep_data === false) return;
    void shell.requestApp(req.type, req.params.app_id);
  };
  if (appId) return <AppManagement key={appId} appId={appId} />;
  return <>
    <PageHeader title="Installed apps" lede="Open an app or review a lifecycle request. An owner approves every change." />
    <StoreTabs current="installed" />
    <OpenWith />
    <AppRegistryCard />
    <AppFabricState nameFor={(id) => hub.nodes.data?.find((n) => n.node_id === id)?.hostname ?? id} />
    <InstalledList apps={installed} state={state} now={now} manageHref={href.manage} onOpen={(inst) => {
      if (hub.apps.data?.find((a) => a.id === inst.app.id)?.browser) navigate(href.browser(inst.app.id));  // #692
      else if (inst.url) openAppOrSay(api, inst.app.name || inst.app.id, inst.url);
    }} onRequest={onRequest} onRetry={hub.reloadAll} />
    <p className="om-hint">Removal keeps app data. Deleting data is a separate owner-only operation.</p>
  </>;
}
