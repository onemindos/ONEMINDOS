// SPDX-License-Identifier: Apache-2.0
// The owner terminal screen against a fake gateway: owner only, key enrolment is a request that waits, no engine
// means no connection.
import { NavigationContainer } from '@react-navigation/native';
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import type { ReactElement, ReactNode } from 'react';
import { Features, OP } from '../api/client';
import type { Action } from '../api/types';
import { HubDataProvider } from '../data';
import { SessionProvider, useSession, type SessionDeps } from '../session';
import { setSshEngine } from '../ssh/engine';
import { createKey, loadRecord, saveRecord } from '../ssh/keyStore';
import type { Connection } from '../storage';
import { v0Api } from '../test/fakes';
import { TerminalScreen } from './TerminalScreen';

const HUB = 'https://hub.example';
const LIVE: Connection = { mode: 'live', hubUrl: HUB, token: 't' };
const OPS = [OP.me, OP.ssh, OP.sshKeyAdd, OP.sshSessions, OP.mesh];
const meOf = (role: 'owner' | 'adult') => ({ principal: { id: 'p', kind: 'person' as const, role }, token: null, session: null, passkeys: 0, capabilities: ['can_request'] });
const FP = 'SHA256:Y+r8IYGPtQK+gXwellePVrmNctDR5GMX20o8g7hQFY8';
const service = { available: true, reason: null, message: null, state: 'on', enabled: true, running: true, port: 22, user: 'admin', reach: ['lan', 'mesh'], password_login: false };
const meshView = { mode: 'mesh', box: 'home', names: { mesh: ['home.mesh.example'] } };

function Gate({ children }: { children: ReactNode }) {
  const s = useSession().session;
  return s && s.features.source !== 'unknown' ? children : null;
}
async function mount(ui: ReactElement, over: Parameters<typeof v0Api>[0] = {}, role: 'owner' | 'adult' = 'owner', ops = OPS) {
  const api = v0Api({ features: async () => new Features(ops, 'openapi'), me: async () => meOf(role), actions: async () => [], mesh: async () => meshView, ...over });
  const deps: SessionDeps = { load: async () => LIVE, save: async () => undefined, clear: async () => undefined, makeApi: () => api };
  await render(
    <SessionProvider deps={deps}>
      <Gate>
        <HubDataProvider intervalMs={0}>
          <NavigationContainer>{ui}</NavigationContainer>
        </HubDataProvider>
      </Gate>
    </SessionProvider>,
  );
  return api;
}

afterEach(() => setSshEngine(null));

describe('Terminal screen', () => {
  it('is for owners only and asks the box for nothing otherwise', async () => {
    const sshState = jest.fn();
    await mount(<TerminalScreen />, { sshState }, 'adult');
    expect(await screen.findByText('Only an owner may open a terminal on the box.')).toBeTruthy();
    expect(sshState).not.toHaveBeenCalled();
  });

  it('says so when the box does not offer SSH management', async () => {
    await mount(<TerminalScreen />, {}, 'owner', [OP.me]);
    expect(await screen.findByText(/does not offer SSH management/)).toBeTruthy();
  });

  it('makes a key and only FILES a request: nothing is approved from the phone', async () => {
    const filed: Action = { id: 'act-9', type: 'ssh.key.add', params: {}, idempotency_key: 'k', expires_at: '', state: 'awaiting_approval' };
    const requestSshKey = jest.fn(async () => filed);
    const approve = jest.fn();
    await mount(<TerminalScreen />, { sshState: async () => ({ service, keys: [] }), requestSshKey, approve, actions: async () => [filed] });
    await fireEvent.press(await screen.findByTestId('terminal-make-key'));
    expect(await screen.findByText(/Waiting for an owner to approve/)).toBeTruthy();
    expect(requestSshKey).toHaveBeenCalledWith(expect.objectContaining({ publicKey: expect.stringMatching(/^ssh-ed25519 /), idempotencyKey: expect.any(String) }));
    expect(approve).not.toHaveBeenCalled();
    expect(screen.queryByTestId('terminal-connect')).toBeNull();
  });

  it('offers Connect once the box lists the key, but not without an engine, and says why', async () => {
    await saveRecord({ hubUrl: HUB, line: 'ssh-ed25519 AAAA vec', fingerprint: FP, label: 'vec' });
    await mount(<TerminalScreen />, { sshState: async () => ({ service, keys: [{ id: 'k', fingerprint: FP, type: 'ssh-ed25519', bits: 256, comment: 'vec' }] }) });
    expect(await screen.findByText("Your box trusts this phone's key.")).toBeTruthy();
    expect(screen.getByText(/no SSH engine yet/)).toBeTruthy();
    expect(screen.getByTestId('terminal-connect').props.accessibilityState?.disabled).toBe(true);
  });

  it('opens a session over the mesh name, shows output and sends what is typed', async () => {
    await createKey(HUB, 'vec');
    let push: (t: string) => void = () => undefined;
    const write = jest.fn(async () => undefined);
    const connect = jest.fn(async () => ({ onData: (cb: (t: string) => void) => void (push = cb), onClose: jest.fn(), write, close: jest.fn(async () => undefined) }));
    setSshEngine({ connect });
    const reportSshSession = jest.fn(async () => ({ recorded: true }));
    const mine = (await loadRecord(HUB))!;
    await mount(<TerminalScreen />, {
      sshState: async () => ({ service, keys: [{ id: 'k', fingerprint: mine.fingerprint, type: 'ssh-ed25519', bits: 256, comment: 'vec' }] }),
      reportSshSession,
    });
    await fireEvent.press(await screen.findByTestId('terminal-connect'));
    expect(await screen.findByTestId('terminal-output')).toBeTruthy();
    expect(connect).toHaveBeenCalledWith(expect.objectContaining({ host: 'home.mesh.example', user: 'admin', port: 22 }));
    expect(reportSshSession).toHaveBeenCalledWith(expect.objectContaining({ event: 'opened', host: 'home.mesh.example' }));
    await act(async () => push('\u001b[1mhello\u001b[0m\r\n'));
    expect(screen.getByText(/hello/)).toBeTruthy();
    await fireEvent.changeText(screen.getByTestId('terminal-input'), 'uptime');
    await fireEvent.press(screen.getByTestId('terminal-send'));
    expect(write).toHaveBeenCalledWith('uptime\n');
  });
});
