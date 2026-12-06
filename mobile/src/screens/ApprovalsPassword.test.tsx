// SPDX-License-Identifier: Apache-2.0
// D-045 (founder, 2026-12-06): password-only approvals for now. An owner who signed in with a password and has no
// passkey and no authenticator approves by typing the password on the card; the box decides what that covers.
import { fireEvent, render, screen } from '@testing-library/react-native';
import { AccessibilityInfo } from 'react-native';
import type { ReactNode } from 'react';
import { ApiError } from '../api/types';
import { Features, OP } from '../api/client';
import { makeActions } from '../api/fixtures';
import { HubDataProvider } from '../data';
import { SessionProvider, useSession, type SessionDeps } from '../session';
import { v0Api } from '../test/fakes';
import { mockConnection } from '../test/mockHub';
import type { Connection } from '../storage';
import { ApprovalsScreen } from './ApprovalsScreen';

beforeEach(() => jest.spyOn(AccessibilityInfo, 'isReduceMotionEnabled').mockResolvedValue(true));
afterEach(() => jest.restoreAllMocks());

const passwordOwner = {
  principal: { id: 'owner', kind: 'person' as const, role: 'owner' as const },
  capabilities: ['can_approve', 'can_request'],
  token: null, session: { id: 'ses_1', expires_at: new Date(Date.now() + 3600_000).toISOString(), auth_method: 'password' },
  passkeys: 0, totp: false,
};

function deps(c: Connection, makeApi: SessionDeps['makeApi']): SessionDeps {
  return { load: async () => c, save: async () => undefined, clear: async () => undefined, makeApi };
}

function Gate({ children }: { children: ReactNode }) {
  return useSession().session ? children : null;
}

async function renderWith(api: ReturnType<typeof v0Api>) {
  await render(
    <SessionProvider deps={deps(mockConnection('owner-demo'), () => api)}>
      <Gate>
        <HubDataProvider intervalMs={0}>
          <ApprovalsScreen />
        </HubDataProvider>
      </Gate>
    </SessionProvider>,
  );
  return screen.findByTestId('pending-act-0001');
}

function setup(approve: jest.Mock) {
  const a = { ...makeActions(Date.now())[0]!, risk: 'sensitive' as const, expires_at: new Date(Date.now() + 570_000).toISOString() };
  const approveOptions = jest.fn(async () => ({ challenge: 'pw-challenge', plan_sha256: a.plan_sha256 ?? null, action_sha256: 'sha256:a',
    expires_at: a.expires_at, password_available: true }));
  const api = v0Api({ features: async () => new Features([OP.me, OP.approveOptions], 'openapi'), me: async () => passwordOwner,
    actions: async () => [a], approve, approveOptions });
  return { a, api, approveOptions };
}

describe('Approvals with the password (D-045)', () => {
  it('asks for the password on the card and sends it once, bound to this request', async () => {
    const approve = jest.fn(async (_id: string, _body?: unknown) => ({ ...makeActions(Date.now())[0]!, state: 'succeeded' as const }));
    const { a, api, approveOptions } = setup(approve);
    await renderWith(api);
    const button = screen.getByTestId('approve-act-0001');
    expect(button).toHaveTextContent('Approve with password');
    expect(screen.getByText(/add an authenticator app or a passkey later/)).toBeTruthy();
    await fireEvent.press(button);
    expect(approve).not.toHaveBeenCalled();
    await fireEvent.changeText(screen.getByTestId('password-input-act-0001'), 'a test passphrase');
    await fireEvent.press(screen.getByTestId('approve-act-0001'));
    expect(await screen.findByText(/Approved.*Install ollama/)).toBeTruthy();
    expect(approveOptions).toHaveBeenCalledWith(a.id, { method: 'password' });
    expect(approve).toHaveBeenCalledTimes(1);
    expect(approve).toHaveBeenCalledWith(a.id, expect.objectContaining({ password: { challenge: 'pw-challenge', password: 'a test passphrase' } }));
    expect(approve.mock.calls[0]![1]).not.toHaveProperty('webauthn');
  });

  it('says plainly when the password is wrong or the request needs a proven key', async () => {
    const approve = jest.fn()
      .mockRejectedValueOnce(new ApiError(401, 'unauthenticated', 'wrong password; nothing was approved', { reason: 'bad_credentials' }));
    const { api, approveOptions } = setup(approve);
    await renderWith(api);
    await fireEvent.changeText(screen.getByTestId('password-input-act-0001'), 'not it');
    await fireEvent.press(screen.getByTestId('approve-act-0001'));
    expect(await screen.findByText('That password is not right. Nothing was approved; type it again.')).toBeTruthy();
    approveOptions.mockRejectedValueOnce(new ApiError(409, 'conflict', 'this approval needs your proven key (L2), not only your password', { reason: 'password_approval_refused' }));
    await fireEvent.changeText(screen.getByTestId('password-input-act-0001'), 'a test passphrase');
    await fireEvent.press(screen.getByTestId('approve-act-0001'));
    expect(await screen.findByText(/needs your proven key \(L2\), not only your password\. Nothing was approved\./)).toBeTruthy();
  });

  it('D-046: approves and remembers an agent request with the password', async () => {
    const a = { ...makeActions(Date.now())[0]!, risk: 'write' as const, requested_by: { kind: 'agent' as const, id: 'hermes' },
      expires_at: new Date(Date.now() + 570_000).toISOString() };
    const remember = { rule: { allow: { types: [a.type] } }, rule_sha256: 'sha256:r', summary: 'agent:hermes may do this', summary_sha256: 'sha256:s',
      required_level: 'L2', proof: 'your passkey at L2', phone_key: { allowed: false, why: 'it needs your proven key (L2)' } };
    const approveOptions = jest.fn(async (_id: string, body?: { method?: string }) => {
      if (body?.method !== 'password')
        throw new ApiError(409, 'conflict', 'this needs your proven key (L2)', { reason: 'verification_level_unmet',
          details: [{ approval_verification: { required_level: 'L2', password_available: true } }] });
      return { challenge: 'pw-r', plan_sha256: a.plan_sha256 ?? null, action_sha256: 'sha256:a', expires_at: a.expires_at, password_available: true, remember };
    });
    const approve = jest.fn(async (_id: string, _body?: unknown) => ({ ...a, state: 'succeeded' as const, remembered_policy: 'pol_1' }));
    const api = v0Api({ features: async () => new Features([OP.me, OP.approveOptions], 'openapi'), me: async () => passwordOwner,
      actions: async () => [a], approve, approveOptions });
    await renderWith(api);
    await fireEvent.changeText(screen.getByTestId('password-input-act-0001'), 'a test passphrase');
    await fireEvent.press(screen.getByTestId('remember-open-act-0001'));
    const confirm = await screen.findByTestId('remember-confirm-act-0001');
    expect(confirm).toHaveTextContent('Approve and remember with password');
    await fireEvent.press(confirm);
    expect(await screen.findByText(/Approved and remembered with your password/)).toBeTruthy();
    expect(approveOptions).toHaveBeenLastCalledWith(a.id, { remember: {}, method: 'password' });
    expect(approve).toHaveBeenCalledWith(a.id, expect.objectContaining({ password: { challenge: 'pw-r', password: 'a test passphrase' }, remember: { rule: remember.rule } }));
  });
});
