// SPDX-License-Identifier: Apache-2.0
import { useParams } from 'react-router';
import { InstalledList, PageHeader, type InstalledApp, type StoreActionRequest } from '@onemind/ui';
import { onBox, toInstalled } from '../data/adapters';
import { useOpenApp } from '../lib/appOpener';
import { useHub } from '../data/hub';
import { href } from '../shell/routes';
import { useShell } from '../shell/Shell';
import { loadState, StoreTabs } from './Market';
import { AppFabricState } from './AppFabricState';
import { AppManagement } from './AppManagement';
import { AppRegistryCard } from './market/AppRegistryCard';
import { OpenWith } from './default-apps/DefaultApps';

export function Installed() {
  const hub = useHub();
  const shell = useShell();
  const { open, box } = useOpenApp();
  const { appId } = useParams();
  const state = loadState(hub.apps, hub);
  const checkedAt = hub.asOf ?? new Date(0).toISOString();
  const installed: InstalledApp[] = (hub.apps.data ?? []).filter(onBox).map((a) => toInstalled(a, checkedAt, undefined, box));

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
    <InstalledList apps={installed} state={state} now={hub.now} manageHref={href.manage} onOpen={(inst) => {
      const app = hub.apps.data?.find((a) => a.id === inst.app.id);
      if (app) open(app);
    }} onRequest={onRequest} onRetry={hub.reloadAll} />
    <p className="om-hint">Removal keeps app data. Deleting data is a separate owner-only operation.</p>
  </>;
}
