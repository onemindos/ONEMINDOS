// SPDX-License-Identifier: Apache-2.0
// Cameras, Projects and Vault against a fake gateway: real answers, honest states, and no raw secret ever shown or sent.
import { NavigationContainer } from '@react-navigation/native';
import { fireEvent, render, screen } from '@testing-library/react-native';
import type { ReactElement, ReactNode } from 'react';
import { Features, OP } from '../api/client';
import { ApiError } from '../api/types';
import { makeApps } from '../api/fixtures';
import { HubDataProvider } from '../data';
import { SessionProvider, useSession, type SessionDeps } from '../session';
import type { Connection } from '../storage';
import { v0Api } from '../test/fakes';
import { CamerasApp } from './cameras/CamerasApp';
import { ProjectsApp } from './projects/ProjectsApp';
import { VaultApp } from './vault/VaultApp';

jest.mock('../lib/seal', () => ({ sealValues: jest.fn(async (_pk: unknown, ctx: string) => ({ alg: 'X25519-AES256GCM', epk: 'e', ct: `sealed-for-${ctx}` })) }));

const LIVE: Connection = { mode: 'live', hubUrl: 'https://hub.example', token: 't' };
const ME = (role: 'owner' | 'adult') => ({ principal: { id: 'p', kind: 'person' as const, role }, token: null, session: null, passkeys: 0, capabilities: [] });
const OPS = [OP.me, OP.workProjects, OP.workTasks, OP.vaultCredentials, OP.vaultChange, OP.secretsPublicKey];

function Gate({ children }: { children: ReactNode }) {
  const s = useSession().session;
  return s && s.features.source !== 'unknown' ? children : null;
}
async function mount(ui: ReactElement, over: Parameters<typeof v0Api>[0] = {}, role: 'owner' | 'adult' = 'owner', ops: string[] = OPS) {
  const api = v0Api({ features: async () => new Features(ops, 'openapi'), me: async () => ME(role), actions: async () => [], ...over });
  const deps: SessionDeps = { load: async () => LIVE, save: async () => undefined, clear: async () => undefined, makeApi: () => api };
  await render(
    <SessionProvider deps={deps}><Gate><HubDataProvider intervalMs={0}><NavigationContainer>{ui}</NavigationContainer></HubDataProvider></Gate></SessionProvider>,
  );
}
const app = (over: Record<string, unknown>) => ({ ...makeApps(Date.now())[0]!, id: 'frigate', name: 'Frigate', version: '0.15', ...over });
const err = (code: number) => new ApiError(code, code === 403 ? 'permission_denied' : 'not_found', 'x');

describe('Cameras', () => {
  it('says Frigate is not offered when the catalog lacks it', async () => {
    await mount(<CamerasApp />, { apps: async () => [] });
    expect(await screen.findByTestId('cameras-absent')).toBeTruthy();
    expect(screen.getByText('Frigate is not offered on this box')).toBeTruthy();
  });
  it('offers the Market page when Frigate is not installed', async () => {
    await mount(<CamerasApp />, { apps: async () => [app({ installed: false, status: 'not_installed', tier: null })] });
    expect(await screen.findByText('Install Frigate to see cameras')).toBeTruthy();
    expect(screen.getByTestId('cameras-open-frigate-page')).toBeTruthy();
  });
  it('explains a blocked install', async () => {
    await mount(<CamerasApp />, { apps: async () => [app({ installed: false, status: 'not_installed', tier: 'blocked' })] });
    expect(await screen.findByText('Frigate cannot be installed on this box yet')).toBeTruthy();
  });
  it('shows the real status when installed and draws no camera tile', async () => {
    await mount(<CamerasApp />, { apps: async () => [app({ installed: true, status: 'running' })] });
    expect(await screen.findByText('Frigate installed')).toBeTruthy();
    expect(screen.getByText('running')).toBeTruthy();
    expect(screen.getByText(/Nothing here is a sample/)).toBeTruthy();
  });
});

describe('Projects', () => {
  it('lists projects, then the tasks of one', async () => {
    const getJson = jest.fn(async (p: string) => p.startsWith('/v1/work/projects')
      ? [{ id: 'pr1', name: 'Barn roof', ai_access: 'read' }]
      : [{ id: 't1', title: 'Order shingles', status: 'in_progress' }, { id: 't2', title: 'Rent ladder', status: 'done' }]);
    await mount(<ProjectsApp />, { getJson });
    expect(await screen.findByText('Barn roof')).toBeTruthy();
    expect(screen.getByText('AI: can read')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('project-pr1'));
    expect(await screen.findByText('Order shingles')).toBeTruthy();
    expect(screen.getByText('In progress')).toBeTruthy();
    expect(screen.getByText('Done')).toBeTruthy();
    expect(getJson).toHaveBeenLastCalledWith('/v1/work/tasks?project_id=pr1&limit=100');
  });
  it('shows an honest empty state', async () => {
    await mount(<ProjectsApp />, { getJson: async () => [] });
    expect(await screen.findByTestId('projects-empty')).toBeTruthy();
  });
  it('says so when the box has no Work routes', async () => {
    await mount(<ProjectsApp />, { getJson: async () => { throw err(404); } });
    expect(await screen.findByText(/does not serve Work projects/)).toBeTruthy();
  });
});

describe('Vault', () => {
  const list = [{ name: 'github_token', version: 2, updated_at: '2026-12-01T00:00:00Z' }];
  const pk = { alg: 'X25519' as const, key: 'k', key_id: 'kid', sealed_alg: 'X25519-AES256GCM' as const };

  it('lists names and versions only', async () => {
    await mount(<VaultApp />, { getJson: async () => list });
    expect(await screen.findByText('github_token')).toBeTruthy();
    expect(screen.getByText('version 2')).toBeTruthy();
  });
  it('seals a rotation on the phone and files it; the raw value is never sent', async () => {
    const postJson = jest.fn(async (..._a: unknown[]) => ({ id: 'a1', state: 'awaiting_approval' }));
    await mount(<VaultApp />, { getJson: async () => list, postJson, secretsPublicKey: async () => pk });
    await fireEvent.press(await screen.findByTestId('vault-rotate-github_token'));
    await fireEvent.changeText(screen.getByTestId('vault-value'), 'hunter2-secret');
    await fireEvent.press(screen.getByTestId('vault-send'));
    expect(await screen.findByText(/Request sent for github_token/)).toBeTruthy();
    const [path, body, key] = postJson.mock.calls[0] as [string, Record<string, unknown>, string];
    expect(path).toBe('/v1/vault/credentials');
    expect(body).toMatchObject({ name: 'github_token', expected_version: 2 });
    expect(JSON.stringify(body)).not.toContain('hunter2');
    expect(typeof key).toBe('string');
    expect(screen.queryByText('hunter2-secret')).toBeNull();
  });
  it('adds a new credential at version 0 and refuses a bad name', async () => {
    const postJson = jest.fn(async (..._a: unknown[]) => ({ id: 'a2' }));
    await mount(<VaultApp />, { getJson: async () => [], postJson, secretsPublicKey: async () => pk });
    expect(await screen.findByTestId('vault-empty')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('vault-add'));
    await fireEvent.changeText(screen.getByTestId('vault-name'), 'Bad Name');
    await fireEvent.changeText(screen.getByTestId('vault-value'), 'abcd1234');
    expect(screen.getByText(/lower case letters/)).toBeTruthy();
    await fireEvent.changeText(screen.getByTestId('vault-name'), 'wifi_pass');
    await fireEvent.press(screen.getByTestId('vault-send'));
    await screen.findByText(/Request sent for wifi_pass/);
    expect(postJson.mock.calls[0]![1]).toMatchObject({ name: 'wifi_pass', expected_version: 0 });
  });
  it('is owner only', async () => {
    await mount(<VaultApp />, { getJson: async () => list }, 'adult');
    expect(await screen.findByText('Only an owner can open the Vault.')).toBeTruthy();
  });
  it('hides add and rotate when the box cannot take sealed changes', async () => {
    await mount(<VaultApp />, { getJson: async () => list }, 'owner', [OP.me, OP.vaultCredentials]);
    await screen.findByText('github_token');
    expect(screen.queryByTestId('vault-add')).toBeNull();
    expect(screen.queryByTestId('vault-rotate-github_token')).toBeNull();
  });
});
