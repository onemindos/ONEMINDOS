// SPDX-License-Identifier: Apache-2.0
// TAK, Fabric and Studio against a fake gateway: what the box reports, honest states, no invented devices.
import { NavigationContainer } from '@react-navigation/native';
import { render, screen } from '@testing-library/react-native';
import type { ReactElement, ReactNode } from 'react';
import { Features, OP } from '../api/client';
import { ApiError } from '../api/types';
import { makeApps } from '../api/fixtures';
import { HubDataProvider } from '../data';
import { SessionProvider, useSession, type SessionDeps } from '../session';
import type { Connection } from '../storage';
import { v0Api } from '../test/fakes';
import { FabricApp } from './fabric/FabricApp';
import { StudioApp } from './studio/StudioApp';
import { TakApp } from './tak/TakApp';

const LIVE: Connection = { mode: 'live', hubUrl: 'https://hub.example', token: 't' };
const ME = { principal: { id: 'p', kind: 'person' as const, role: 'owner' as const }, token: null, session: null, passkeys: 0, capabilities: [] };
const OPS = [OP.me, OP.fabric, OP.studioTemplates];

function Gate({ children }: { children: ReactNode }) {
  const s = useSession().session;
  return s && s.features.source !== 'unknown' ? children : null;
}
async function mount(ui: ReactElement, over: Parameters<typeof v0Api>[0] = {}) {
  const api = v0Api({ features: async () => new Features(OPS, 'openapi'), me: async () => ME, actions: async () => [], ...over });
  const deps: SessionDeps = { load: async () => LIVE, save: async () => undefined, clear: async () => undefined, makeApi: () => api };
  await render(
    <SessionProvider deps={deps}><Gate><HubDataProvider intervalMs={0}><NavigationContainer>{ui}</NavigationContainer></HubDataProvider></Gate></SessionProvider>,
  );
}
const app = (over: Record<string, unknown>) => ({ ...makeApps(Date.now())[0]!, ...over });

describe('TAK', () => {
  it('shows each engine as the catalog reports it and invents no devices', async () => {
    await mount(<TakApp />, { apps: async () => [app({ id: 'tak-server', installed: true, status: 'running' }), app({ id: 'cloudtak', installed: false, status: 'not_installed', tier: 'blocked' })] });
    expect(await screen.findByTestId('tak-tak-server')).toBeTruthy();
    expect(screen.getByText('Service running')).toBeTruthy();
    expect(screen.getAllByText('not installed')).toHaveLength(1);
    expect(screen.getByText('The Market is withholding installation for this release.')).toBeTruthy();
    expect(screen.getByTestId('tak-page-cloudtak')).toBeTruthy();
    expect(screen.getByText(/does not report connected TAK devices or positions/)).toBeTruthy();
  });
  it.each(['stopped', 'configuring'])('keeps a %s service installed and shows its separate service state', async (status) => {
    await mount(<TakApp />, { apps: async () => [
      app({ id: 'tak-server', installed: false, status }),
      app({ id: 'cloudtak', installed: true, status: 'installed' }),
    ] });
    expect(await screen.findByText(`Service ${status}`)).toBeTruthy();
    expect(screen.getAllByText('installed')).toHaveLength(2);
    expect(screen.queryByText('not installed')).toBeNull();
    expect(screen.queryByTestId('tak-page-tak-server')).toBeNull();
  });
  it('says when an engine is not in the catalog', async () => {
    await mount(<TakApp />, { apps: async () => [] });
    expect((await screen.findAllByText("Not in this box's catalog.")).length).toBe(2);
  });
});

describe('Fabric', () => {
  const fabric = {
    counts: { hub: 1, worker: 1, leaf: 0 },
    nodes: [
      { node_id: 'n1', hostname: 'om-hub', role: 'hub', state: 'online', leaf_link: 'none', cert_expires_at: '2027-01-01T00:00:00Z' },
      { node_id: 'n2', hostname: 'om-worker', role: 'worker', state: 'offline', leaf_link: 'wifi', cert_expires_at: '2027-01-01T00:00:00Z' },
    ],
    joining: [{ join_request_id: 'j1', hostname: 'om-new', role: 'leaf', match_code: '4821' }],
  };
  it('shows counts, nodes and joins waiting', async () => {
    await mount(<FabricApp />, { getJson: async () => fabric });
    expect(await screen.findByText('om-hub')).toBeTruthy();
    expect(screen.getByText('1 worker')).toBeTruthy();
    expect(screen.getByText('offline')).toBeTruthy();
    expect(screen.getByText(/Match code 4821\. Approve it in Needs you/)).toBeTruthy();
  });
  it('shows an honest empty state', async () => {
    await mount(<FabricApp />, { getJson: async () => ({ counts: {}, nodes: [], joining: [] }) });
    expect(await screen.findByTestId('fabric-empty')).toBeTruthy();
  });
  it('says so when the box is not serving it', async () => {
    await mount(<FabricApp />, { getJson: async () => { throw new ApiError(404, 'not_found', 'x'); } });
    expect(await screen.findByText(/does not serve the Fabric summary/)).toBeTruthy();
  });
});

describe('Studio', () => {
  it('lists the templates and hands off to the hub', async () => {
    await mount(<StudioApp />, { getJson: async () => ({ templates: [{ id: 'private-web', name: 'Private web app', description: 'A small web app behind your sign-in.', image: 'nginx:1' }] }) });
    expect(await screen.findByText('Private web app')).toBeTruthy();
    expect(screen.getByText(/Preparing a custom app is done in Studio on the dashboard/)).toBeTruthy();
  });
  it('shows an honest empty state', async () => {
    await mount(<StudioApp />, { getJson: async () => ({ templates: [] }) });
    expect(await screen.findByTestId('studio-empty')).toBeTruthy();
  });
});
