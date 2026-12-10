// SPDX-License-Identifier: Apache-2.0
// The top bar and the You screen against a fake gateway: path dot, Needs you pill only when something waits,
// and the avatar screen's groups with one home per screen.
import { NavigationContainer } from '@react-navigation/native';
import { fireEvent, render, screen } from '@testing-library/react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import type { ReactElement, ReactNode } from 'react';
import { Features, OP } from '../api/client';
import { networkError } from '../api/errors';
import { makeActions } from '../api/fixtures';
import { HubDataProvider } from '../data';
import { YouScreen } from '../screens/YouScreen';
import { localAccountKey, SessionProvider, useSession, type SessionDeps } from '../session';
import type { Connection } from '../storage';
import { v0Api } from '../test/fakes';
import { DataAge } from '../ui/bits';
import { TopBar } from './TopBar';

const owner = { principal: { id: 'owner1', kind: 'person' as const, role: 'owner' as const, display_name: 'Zeus' }, token: null, session: null, passkeys: 0, capabilities: ['can_approve'] };

function Gate({ children }: { children: ReactNode }) {
  const s = useSession().session;
  return s && s.features.source !== 'unknown' ? children : null;
}

async function mount(ui: ReactElement, hubUrl: string, over: Parameters<typeof v0Api>[0] = {}, ops: string[] = [OP.me], localAccount?: string) {
  const api = v0Api({ features: async () => new Features(ops, 'openapi'), me: async () => owner, ...over });
  const conn: Connection = { mode: 'live', hubUrl, token: 't', localAccount };
  const deps: SessionDeps = { load: async () => conn, save: async () => undefined, clear: async () => undefined, makeApi: () => api };
  return render(
    <SessionProvider deps={deps}>
      <Gate>
        <HubDataProvider intervalMs={0}>
          <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 24, left: 0, right: 0, bottom: 0 } }}>
            <NavigationContainer>{ui}</NavigationContainer>
          </SafeAreaProvider>
        </HubDataProvider>
      </Gate>
    </SessionProvider>,
  );
}

describe('top bar', () => {
  it('shows the saved box name and age after restarting offline and keeps diagnostics behind Details', async () => {
    const hub = 'https://saved-box.example';
    const name = 'Workshop OneMind';
    const diagnostic = 'fetch failed: java.net.ConnectException: Failed to connect';
    const localAccount = localAccountKey('workshop', owner.principal);
    const online = await mount(<TopBar />, hub, { instance: async () => ({ name, version: '0.1.0', hub_node_id: 'workshop' }) }, [OP.me], localAccount);
    expect(await screen.findByText(name)).toBeTruthy();
    await online.unmount();

    const fail = { instance: async () => { throw networkError(new Error(diagnostic)); } };
    const offline = await mount(<><TopBar /><DataAge /></>, hub, fail, [OP.me], localAccount);
    expect(await screen.findByRole('button', { name: /Workshop OneMind, not reachable, last seen/ })).toBeTruthy();
    expect(screen.getByText(/^Last seen /)).toBeTruthy();
    expect(screen.getByText("Can't reach your box right now. Check your connection and try again.")).toBeTruthy();
    expect(screen.queryByText(diagnostic)).toBeNull();
    await fireEvent.press(screen.getByRole('button', { name: 'Details' }));
    expect(screen.getByText(diagnostic)).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Hide details' }));
    expect(screen.queryByText(diagnostic)).toBeNull();
    await offline.unmount();

    await mount(<><TopBar /><DataAge /></>, 'https://other-box.example', fail);
    expect(await screen.findByText("Can't reach your box right now. Check your connection and try again.")).toBeTruthy();
    expect(screen.queryByText(name)).toBeNull();
    expect(screen.queryByText(/^Last seen /)).toBeNull();
  });

  it('shows the box with a path dot and the avatar, and no Needs you pill when nothing waits', async () => {
    await mount(<TopBar />, 'https://192.168.1.20', { actions: async () => [] });
    expect(await screen.findByTestId('box-button')).toBeTruthy();
    expect(screen.getByTestId('path-dot')).toBeTruthy();
    expect(screen.getByRole('button', { name: /Home network/ })).toBeTruthy();
    expect(screen.getByTestId('avatar')).toBeTruthy();
    expect(screen.queryByTestId('tab-needs-you')).toBeNull();
  });

  it('names the way the box is reached: the mesh, or the internet address', async () => {
    await mount(<TopBar />, 'https://100.64.0.7', { actions: async () => [] });
    expect(await screen.findByRole('button', { name: /Mesh/i })).toBeTruthy();
  });

  it('shows the Needs you pill with the count when a decision waits, and its sheet lists it', async () => {
    await mount(<TopBar />, 'https://192.168.1.20', { actions: async () => makeActions(Date.now()) });
    const pill = await screen.findByTestId('tab-needs-you');
    await fireEvent.press(pill);
    expect(await screen.findByTestId('needs-you-sheet')).toBeTruthy();
    expect(await screen.findByTestId('needs-you-act-0001')).toBeTruthy();
  });

  it('opens the boxes sheet from the box button', async () => {
    await mount(<TopBar />, 'https://192.168.1.20', { actions: async () => [] });
    await fireEvent.press(await screen.findByTestId('box-button'));
    expect(await screen.findByTestId('box-sheet')).toBeTruthy();
    expect(screen.getByTestId('add-box')).toBeTruthy();
  });
});

describe('You screen', () => {
  it('groups the person, the phone and the box, with one name per screen and no Inbox or Activity rows', async () => {
    await mount(<YouScreen />, 'https://192.168.1.20', { actions: async () => [] }, [OP.me, OP.osUpdates, OP.users, OP.killSwitch, OP.automationRules]);
    expect(await screen.findByText('Zeus')).toBeTruthy();
    for (const h of ['You', 'This phone', 'Your boxes', 'Your box', 'People and AI']) expect(screen.getByText(h)).toBeTruthy();
    for (const id of ['Settings', 'Permissions', 'PhotoBackup', 'Sync', 'OsUpdates', 'Nodes', 'DeviceInfo', 'People', 'Agents', 'Automation']) {
      expect(screen.getByTestId(`you-${id}`)).toBeTruthy();
    }
    expect(screen.getByLabelText('Machines')).toBeTruthy();
    expect(screen.getByLabelText('Family')).toBeTruthy();
    expect(screen.getByLabelText('Updates')).toBeTruthy();
    expect(screen.queryByLabelText('Nodes')).toBeNull();
    expect(screen.queryByLabelText('People')).toBeNull();
    expect(screen.queryByTestId('you-Inbox')).toBeNull();
    expect(screen.queryByTestId('you-Activity')).toBeNull();
    expect(screen.queryByText('Owner tools')).toBeNull();
  });
});
