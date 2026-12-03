// SPDX-License-Identifier: Apache-2.0
// Biometrics for deeper actions: a fresh fingerprint or face check, biometrics only, never remembered.
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import * as LocalAuthentication from 'expo-local-authentication';
import * as SecureStore from 'expo-secure-store';
import { AccessibilityInfo } from 'react-native';
import { Passkey } from 'react-native-passkey';
import type { ReactNode } from 'react';
import { Features, OP } from '../api/client';
import { makeActions } from '../api/fixtures';
import { HubDataProvider } from '../data';
import { deepCheckFor } from '../lib/approvals';
import { ApprovalsScreen } from '../screens/ApprovalsScreen';
import { SessionProvider, useSession, type SessionDeps } from '../session';
import { v0Api } from '../test/fakes';
import { mockConnection } from '../test/mockHub';
import { DEEP_ACTIONS, DeepGateProvider, PIN_KEY, runGuard, useDeepGate, type DeepAction } from './deepAction';
import { LockSection } from './LockSection';
import { LockProvider } from './LockProvider';

const auth = LocalAuthentication.authenticateAsync as jest.Mock;
const level = LocalAuthentication.getEnrolledLevelAsync as jest.Mock;
const SECRET = 1;
const BIOMETRIC = 3;

beforeEach(() => {
  auth.mockReset();
  auth.mockResolvedValue({ success: true });
  level.mockReset();
  level.mockResolvedValue(BIOMETRIC);
});

describe('the fresh check', () => {
  it('asks every time and never remembers the last unlock', async () => {
    expect((await runGuard('approve', 'Request a1', false)).ok).toBe(true);
    expect((await runGuard('approve', 'Request a2', false)).ok).toBe(true);
    expect(auth).toHaveBeenCalledTimes(2);
    expect(auth.mock.calls[1][0]).toMatchObject({ promptMessage: 'Approve this request', promptDescription: 'Request a2' });
  });

  it('is biometrics only: the screen-lock PIN is not offered', async () => {
    await runGuard('mesh_device_add', undefined, false);
    expect(auth.mock.calls[0][0]).toMatchObject({ disableDeviceFallback: true });
  });

  it.each(['vault_reveal', 'vault_rotate', 'physical'] as DeepAction[])('%s asks for a strong biometric', async (kind) => {
    await runGuard(kind, undefined, false);
    expect(auth.mock.calls[0][0]).toMatchObject({ biometricsSecurityLevel: 'strong', disableDeviceFallback: true });
    expect(DEEP_ACTIONS[kind].strong).toBe(true);
  });

  it('a phone with only a PIN is told what to do, not let through, and is not prompted', async () => {
    level.mockResolvedValue(SECRET);
    const r = await runGuard('physical', undefined, false);
    expect(r).toMatchObject({ ok: false, why: 'no_biometrics' });
    expect(r.ok === false && r.message).toMatch(/no fingerprint or face unlock/);
    expect(r.ok === false && r.message).toMatch(/did not happen/);
    expect(auth).not.toHaveBeenCalled();
  });

  it('the owner can allow the PIN: then it prompts without disabling the fallback, even with no biometrics set up', async () => {
    level.mockResolvedValue(SECRET);
    expect((await runGuard('resume_stop', undefined, true)).ok).toBe(true);
    expect(auth.mock.calls[0][0]).toMatchObject({ disableDeviceFallback: false });
    expect(auth.mock.calls[0][0]).not.toHaveProperty('biometricsSecurityLevel');
  });

  it.each([
    ['user_cancel', 'cancelled', /Cancelled/],
    ['lockout', 'lockout', /Too many tries/],
    ['authentication_failed', 'failed', /could not confirm it is you/],
    ['not_enrolled', 'not_enrolled', /no fingerprint or face/],
  ])('a refusal (%s) says nothing happened', async (error, why, text) => {
    auth.mockResolvedValue({ success: false, error });
    const r = await runGuard('omni', undefined, false);
    expect(r).toMatchObject({ ok: false, why });
    expect(r.ok === false && r.message).toMatch(text);
    expect(r.ok === false && r.message).toMatch(/Turn on Omni did not happen/);
  });

  it('a crash in the native prompt is a refusal, never a pass', async () => {
    auth.mockRejectedValue(new Error('native'));
    expect(await runGuard('approve', undefined, false)).toMatchObject({ ok: false, why: 'failed' });
  });

  it('stopping has no check: Stop is not a deeper action', () => {
    expect(Object.keys(DEEP_ACTIONS)).not.toContain('stop');
  });
});

describe('which approvals need the explicit check', () => {
  it('physical always, a passkey approval yes, the approval key no (it signs inside the biometric prompt)', () => {
    expect(deepCheckFor({ approval: { physical: true } as never }, true)).toBe('physical');
    expect(deepCheckFor({ approval: { physical: true } as never }, false)).toBe('physical');
    expect(deepCheckFor({}, false)).toBe('approve');
    expect(deepCheckFor({}, true)).toBeUndefined();
  });
});

function Probe() {
  const g = useDeepGate();
  return <>{g.allowPin ? null : null}</>;
}

describe('the owner\'s PIN choice', () => {
  it('is off by default, needs an unlock to change, and is kept', async () => {
    await SecureStore.deleteItemAsync(PIN_KEY);
    await render(
      <LockProvider>
        <DeepGateProvider>
          <Probe />
          <LockSection />
        </DeepGateProvider>
      </LockProvider>,
    );
    expect(await screen.findByText('not allowed')).toBeTruthy();
    auth.mockClear();
    auth.mockResolvedValue({ success: false });
    await fireEvent.press(screen.getByTestId('deep-pin-toggle'));
    expect(await screen.findByText(/Not changed/)).toBeTruthy();
    expect(screen.getByText('not allowed')).toBeTruthy();
    auth.mockResolvedValue({ success: true });
    await fireEvent.press(screen.getByTestId('deep-pin-toggle'));
    expect(await screen.findByText('allowed')).toBeTruthy();
    expect(await SecureStore.getItemAsync(PIN_KEY)).toBe('on');
  });
});

describe('approving on the phone', () => {
  beforeEach(() => jest.spyOn(AccessibilityInfo, 'isReduceMotionEnabled').mockResolvedValue(true));
  afterEach(() => jest.restoreAllMocks());

  const owner = { principal: { id: 'owner', kind: 'person' as const, role: 'owner' as const }, capabilities: ['can_approve', 'can_request'], token: null, session: null, passkeys: 1 };
  function Gate({ children }: { children: ReactNode }) {
    return useSession().session ? children : null;
  }

  async function mountApprovals(approveOptions: jest.Mock, approve: jest.Mock) {
    const a = { ...makeActions(Date.now())[0]!, risk: 'write' as const, expires_at: new Date(Date.now() + 570_000).toISOString() };
    const api = v0Api({ features: async () => new Features([OP.me, OP.approveOptions], 'openapi'), me: async () => owner, actions: async () => [a], approve, approveOptions });
    const deps: SessionDeps = { load: async () => mockConnection('owner-demo'), save: async () => undefined, clear: async () => undefined, makeApi: () => api };
    await render(
      <SessionProvider deps={deps}>
        <Gate>
          <HubDataProvider intervalMs={0}>
            <ApprovalsScreen />
          </HubDataProvider>
        </Gate>
      </SessionProvider>,
    );
    return screen.findByTestId('approve-act-0001');
  }
  const options = () => jest.fn(async () => ({ challenge: 'c', plan_sha256: makeActions(Date.now())[0]!.plan_sha256 ?? null, action_sha256: 'sha256:a', expires_at: '2030-01-01T00:00:00Z' }));

  it('a passkey approval waits for a fresh biometric check, which names the request', async () => {
    jest.mocked(Passkey.isSupported).mockReturnValue(true);
    jest.mocked(Passkey.get).mockResolvedValue({ id: 'credential', response: { clientDataJSON: 'client', authenticatorData: 'auth', signature: 'sig' } } as never);
    const approve = jest.fn(async () => ({ ...makeActions(Date.now())[0]!, state: 'succeeded' as const }));
    const approveOptions = options();
    await fireEvent.press(await mountApprovals(approveOptions, approve));
    await waitFor(() => expect(approve).toHaveBeenCalledTimes(1));
    expect(auth.mock.calls[0][0]).toMatchObject({ promptMessage: 'Approve this request', promptDescription: 'Request act-0001', disableDeviceFallback: true });
    jest.mocked(Passkey.isSupported).mockReturnValue(false);
  });

  it('a cancelled check sends nothing: no challenge is fetched and nothing is approved', async () => {
    jest.mocked(Passkey.isSupported).mockReturnValue(true);
    auth.mockResolvedValue({ success: false, error: 'user_cancel' });
    const approve = jest.fn();
    const approveOptions = options();
    await fireEvent.press(await mountApprovals(approveOptions, approve));
    expect(await screen.findByText(/Cancelled\. Approve this request did not happen/)).toBeTruthy();
    expect(approveOptions).not.toHaveBeenCalled();
    expect(approve).not.toHaveBeenCalled();
    jest.mocked(Passkey.isSupported).mockReturnValue(false);
  });
});
