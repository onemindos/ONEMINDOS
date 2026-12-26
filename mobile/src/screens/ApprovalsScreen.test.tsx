// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen, within } from '@testing-library/react-native';
import { AccessibilityInfo } from 'react-native';
import * as Haptics from 'expo-haptics';
import { Passkey } from 'react-native-passkey';
import { ApiError } from '../api/types';
import { v0Api } from '../test/fakes';
import { mockApi, mockConnection } from '../test/mockHub';
import { HubDataProvider } from '../data';
import type { ReactNode } from 'react';
import { SessionProvider, useSession, type SessionDeps } from '../session';
import type { Connection } from '../storage';
import { ApprovalsScreen } from './ApprovalsScreen';
import { Features, OP } from '../api/client';
import { rememberPayload, signingPayload, summaryHash } from '../approvalKey';
import { fakeKey } from '../approvalKey/testKey';
import { makeActions } from '../api/fixtures';
import type { ApprovalKeyNative } from '../../modules/onemind-approval-key';

beforeEach(() => jest.spyOn(AccessibilityInfo, 'isReduceMotionEnabled').mockResolvedValue(true));
afterEach(() => {
  jest.restoreAllMocks();
  jest.mocked(Passkey.isSupported).mockReturnValue(false);
});

const owner = (passkeys: number) => ({
  principal: { id: 'owner', kind: 'person' as const, role: 'owner' as const },
  capabilities: ['can_approve', 'can_request'],
  token: null, session: null, passkeys,
});

const PLAN = makeActions(Date.now())[0]!.plan_sha256 ?? null;

function deps(c: Connection, makeApi?: SessionDeps['makeApi']): SessionDeps {
  return { load: async () => c, save: async () => undefined, clear: async () => undefined, ...(makeApi ? { makeApi } : {}) };
}

/** Like the app's Root: screens mount only once the stored connection is loaded. */
function Gate({ children }: { children: ReactNode }) {
  return useSession().session ? children : null;
}

async function renderApprovals(d: SessionDeps, keyNative?: ApprovalKeyNative) {
  await render(
    <SessionProvider deps={d}>
      <Gate>
        <HubDataProvider intervalMs={0}>
          <ApprovalsScreen keyNative={keyNative} />
        </HubDataProvider>
      </Gate>
    </SessionProvider>,
  );
  return screen.findByTestId('pending-act-0001');
}

describe('Approvals screen', () => {
  it('shows the exact request, agent requester and the three Atlas segments', async () => {
    await renderApprovals(deps(mockConnection('owner-demo'), mockApi));
    await fireEvent.press(screen.getByTestId('details-act-0001'));
    const params = screen.getByTestId('params-act-0001');
    expect(params).toHaveTextContent(/"type": "app.install"/);
    expect(params).toHaveTextContent(/"app_id": "ollama"/);
    expect(screen.getByText('ops-agent asks')).toBeTruthy();

    expect(screen.getByText('AI agent · can ask, cannot act')).toBeTruthy();
    expect(screen.getByText('○ Can be undone')).toBeTruthy();
    expect(screen.queryByText('How long')).toBeNull();
    await fireEvent.press(screen.getByTestId('segment-Decided'));
    expect(screen.queryByTestId('pending-act-0001')).toBeNull();
    expect(screen.getByTestId('decided-act-0000')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('segment-Agents'));
    expect(screen.getByTestId('approval-agent-ops-agent')).toBeTruthy();
    expect(screen.queryByTestId('approve-act-0001')).toBeNull();
    await fireEvent.press(screen.getByTestId('segment-Waiting'));
    expect(screen.getByTestId('pending-act-0001')).toBeTruthy();
  });

  it.each(['actuate', 'destructive'] as const)('requires a full hold before signing %s', async (risk) => {
    const a = {
      ...makeActions(Date.now())[0]!, risk,
      expires_at: new Date(Date.now() + 570_000).toISOString(),
      ...(risk === 'actuate' ? { params: { app_id: 'ollama', duration_s: 2700 } } : {}),
    };
    const signed = { id: 'credential', response: { clientDataJSON: 'client', authenticatorData: 'auth', signature: 'sig' } };
    const approve = jest.fn(async () => ({ ...a, state: 'succeeded' as const }));
    const deny = jest.fn(async () => ({ ...a, state: 'cancelled' as const }));
    const approveOptions = jest.fn(async () => ({ challenge: 'challenge', plan_sha256: PLAN, action_sha256: 'sha256:a', expires_at: a.expires_at }));
    jest.mocked(Passkey.isSupported).mockReturnValue(true);
    jest.mocked(Passkey.get).mockResolvedValue(signed as Awaited<ReturnType<typeof Passkey.get>>);
    const clock = jest.spyOn(performance, 'now').mockReturnValue(0);
    try {
      const api = v0Api({ features: async () => new Features([OP.me, OP.approveOptions], 'openapi'), me: async () => owner(1), actions: async () => [a], approve, approveOptions, deny });
      await renderApprovals(deps(mockConnection('owner-demo'), () => api));
      const button = screen.getByTestId('approve-act-0001');
      expect(button).toHaveTextContent(risk === 'actuate' ? /^Hold to approve 45 min$/ : /^Hold to approve$/);
      expect(screen.getByText(/9 min left/)).toBeTruthy();
      expect(screen.queryByText('How long')).toBeNull();
      const pressIn = () => fireEvent(button, 'pressIn', { nativeEvent: { touches: [{}] } });

      await fireEvent.press(button);
      await pressIn();
      expect(screen.getByText('Keep holding for 2 seconds')).toBeTruthy();
      clock.mockReturnValue(1999);
      await fireEvent(button, 'longPress');
      await fireEvent(button, 'pressOut');
      clock.mockReturnValue(2000);
      await fireEvent(button, 'longPress');
      expect(approveOptions).not.toHaveBeenCalled();
      expect(approve).not.toHaveBeenCalled();

      await pressIn();
      clock.mockReturnValue(4000);
      await fireEvent(button, 'longPress');
      await fireEvent(button, 'longPress');
      expect(await screen.findByText(/Approved.*Install ollama/)).toBeTruthy();
      // Haptics: a tap at the start, a heavy beat when the two seconds are up, success once the box accepted it.
      expect(Haptics.impactAsync).toHaveBeenCalledWith('light');
      expect(Haptics.impactAsync).toHaveBeenCalledWith('heavy');
      expect(Haptics.notificationAsync).toHaveBeenCalledWith('success');
      expect(approve).toHaveBeenCalledTimes(1);
      expect(approve).toHaveBeenCalledWith(a.id, expect.objectContaining({ hold_ms: 2000, plan_sha256: PLAN, webauthn: expect.objectContaining({ signature: 'sig' }) }));
      await fireEvent.press(screen.getByTestId('deny-act-0001'));
      expect(deny).toHaveBeenCalledTimes(1);
      expect(Haptics.notificationAsync).toHaveBeenCalledWith('warning');
    } finally {
      clock.mockRestore();
      jest.mocked(Passkey.isSupported).mockReturnValue(false);
      jest.mocked(Passkey.get).mockReset();
    }
  });

  it('shows plan evidence and duration without offering alternate plans', async () => {
    const action = makeActions(Date.now())[0]!;
    const rollback_at = new Date(Date.now() + 20 * 60_000).toISOString();
    const a = {
      ...action,
      risk: 'actuate' as const,
      plan: { ...action.plan, params: { duration_minutes: 20 }, rollback_at },
      approval: {
        physical: true, hold: true,
        preview: { kind: 'text', text: 'Box confirmed the device state' },
        limits: [{ name: 'Open position', value: 40, unit: '%' }],
      },
    };
    const api = v0Api({ features: async () => new Features([OP.approveOptions], 'openapi'), actions: async () => [a] });
    await renderApprovals(deps(mockConnection('owner-demo'), () => api));
    expect(screen.getByText('Box confirmed the device state')).toBeTruthy();
    expect(screen.getByText(/Open position · 40 %/)).toBeTruthy();
    expect(screen.getByText('Goes back at')).toBeTruthy();
    expect(screen.getByText(new Date(rollback_at).toLocaleString())).toBeTruthy();
    expect(screen.getByText('Hold to approve 20 min')).toBeTruthy();
    expect(screen.queryByText('How long')).toBeNull();
  });

  it('the owner denies', async () => {
    await renderApprovals(deps(mockConnection('owner-demo'), mockApi));
    await fireEvent.press(screen.getByTestId('deny-act-0001'));
    expect(await screen.findByText('Denied: Install ollama.')).toBeTruthy();
  });

  it('an adult sees the request but the buttons are off', async () => {
    await renderApprovals(deps(mockConnection('adult-demo'), mockApi));
    expect(screen.getByText(/Only an owner can approve or refuse/)).toBeTruthy();
    expect(screen.getByTestId('approve-act-0001')).toBeDisabled();
    expect(screen.getByTestId('deny-act-0001')).toBeDisabled();
  });

  it('explains how to enable approval when an owner has no signing credential', async () => {
    jest.mocked(Passkey.isSupported).mockReturnValue(true);
    const approveOptions = jest.fn();
    const deny = jest.fn(v0Api().deny);
    const api = v0Api({
      features: async () => new Features([OP.me, OP.approveOptions], 'openapi'),
      me: async () => owner(0),
      approveOptions,
      deny,
    });
    await renderApprovals(deps(mockConnection('owner-demo'), () => api));
    expect(await screen.findByText('Add a passkey to approve from this phone.')).toBeTruthy();
    expect(screen.getByTestId('approve-act-0001')).toBeDisabled();
    await fireEvent.press(screen.getByTestId('approve-act-0001'));
    expect(approveOptions).not.toHaveBeenCalled();
    await fireEvent.press(screen.getByTestId('deny-act-0001'));
    expect(deny).toHaveBeenCalledTimes(1);
  });

  it('a legacy hub without approval signing can still deny but cannot approve', async () => {
    const approve = jest.fn(async () => {
      throw new ApiError(403, 'permission_denied', 'owner only');
    });
    const deny = jest.fn(approve);
    const api = v0Api({ approve, deny });
    await renderApprovals(deps({ mode: 'live', hubUrl: 'https://hub.example', token: 't' }, () => api));
    expect(screen.getByText(/checks that you are an owner/)).toBeTruthy();
    expect(screen.getByTestId('approve-act-0001')).toBeDisabled();
    await fireEvent.press(screen.getByTestId('approve-act-0001'));
    expect(approve).not.toHaveBeenCalled();
    await fireEvent.press(screen.getByTestId('deny-act-0001'));
    expect(await screen.findByText(/This token is not an owner/)).toBeTruthy();
    expect(deny).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId('approve-act-0001')).toBeDisabled();
  });
});

describe('Approvals screen: iPhone without an associated domain (A1)', () => {
  it('does not offer "Approve with passkey": says the phone cannot approve yet and still lets the owner refuse', async () => {
    const { passkeysLinked } = jest.requireMock('../lib/passkeyLink') as { passkeysLinked: jest.Mock };
    passkeysLinked.mockReturnValue(false);
    try {
      const approveOptions = jest.fn();
      const deny = jest.fn(v0Api().deny);
      const api = v0Api({ features: async () => new Features([OP.me, OP.approveOptions], 'openapi'), me: async () => owner(2), approveOptions, deny });
      await renderApprovals(deps(mockConnection('owner-demo'), () => api));
      expect(await screen.findByText(/This phone cannot approve this request yet. Review this request in the box dashboard/)).toBeTruthy();
      expect(screen.queryByText('Approve with passkey')).toBeNull();
      expect(screen.getByTestId('approve-act-0001')).toBeDisabled();
      await fireEvent.press(screen.getByTestId('approve-act-0001'));
      expect(approveOptions).not.toHaveBeenCalled();
      await fireEvent.press(screen.getByTestId('deny-act-0001'));
      expect(deny).toHaveBeenCalledTimes(1);
    } finally {
      passkeysLinked.mockReturnValue(true);
    }
  });
});

describe('Approvals screen: owner on a local box without a passkey', () => {
  it.each(['write', 'destructive'] as const)('shows the available next step for a %s request', async (risk) => {
    jest.mocked(Passkey.isSupported).mockReturnValue(true);
    const approveOptions = jest.fn();
    const deny = jest.fn(v0Api().deny);
    const api = v0Api({
      features: async () => new Features([OP.me, OP.approveOptions, OP.approverKeys], 'openapi'),
      me: async () => ({ ...owner(0), totp: true }),
      actions: async () => [{ ...makeActions(Date.now())[0]!, risk }],
      approveOptions,
      deny,
    });
    const card = await renderApprovals(deps({ mode: 'live', hubUrl: 'https://box1.local', token: 'test' }, () => api), fakeKey().native);
    const next = within(card);
    if (risk === 'write') {
      expect(await next.findByText(/Choose Set up approval key below/)).toBeTruthy();
    } else {
      expect(await next.findByText(/Review this request in the box dashboard/)).toBeTruthy();
      expect(next.queryByText(/Choose Set up approval key below/)).toBeNull();
    }
    expect(next.queryByText(/Add a passkey to approve|Approve with passkey/)).toBeNull();
    expect(next.getByTestId('approve-act-0001')).toBeDisabled();
    expect(approveOptions).not.toHaveBeenCalled();
    await fireEvent.press(next.getByTestId('deny-act-0001'));
    expect(deny).toHaveBeenCalledTimes(1);
  });
});

describe('Approvals screen: approval key (#703)', () => {
  it.each([false, true])('selects a safe approval path on a local box with only the phone key (physical: %s)', async (physical) => {
    const k = fakeKey();
    const approveOptions = jest.fn();
    const deny = jest.fn(v0Api().deny);
    const a = {
      ...makeActions(Date.now())[0]!,
      risk: physical ? 'actuate' as const : undefined,
      approval: { physical, hold: physical },
    };
    const api = v0Api({
      features: async () => new Features([OP.me, OP.approveOptions, OP.approverKeys], 'openapi'),
      me: async () => ({ ...owner(0), totp: true }),
      actions: async () => [a],
      approverKeyRegister: jest.fn(async () => ({ key_id: 'ak_local', label: 'Phone', key_kind: 'hardware-reported', fingerprint: 'sha256:f', created_at: '', last_used_at: null, revoked_at: null })),
      approveOptions,
      deny,
    });
    const hubUrl = physical ? 'https://physical-box.local' : 'https://digital-box.local';
    const card = await renderApprovals(deps({ mode: 'live', hubUrl, token: 'test' }, () => api), k.native);
    await fireEvent.press(await screen.findByTestId('approval-key-setup'));
    await screen.findByTestId('approval-key-remove');
    const approve = within(card).getByTestId('approve-act-0001');
    if (physical) {
      expect(within(card).getByText(/Review this request in the box dashboard/)).toBeTruthy();
      expect(approve).toBeDisabled();
      await fireEvent(approve, 'longPress');
    } else {
      expect(approve).toHaveTextContent(/^Approve$/);
      expect(approve).toBeEnabled();
    }
    expect(approveOptions).not.toHaveBeenCalled();
    await fireEvent.press(within(card).getByTestId('deny-act-0001'));
    expect(deny).toHaveBeenCalledTimes(1);
  });

  it('an owner sets up the key, then approving signs the plan inside the biometric prompt', async () => {
    const k = fakeKey();
    k.native.status.mockReturnValue({ biometrics: 'ok', strongBoxAvailable: true, publicKey: null as unknown as string });
    const approverKeyRegister = jest.fn(async () => ({ key_id: 'ak_1', label: 'Android phone', key_kind: 'hardware-reported', fingerprint: 'sha256:f', created_at: '', last_used_at: null, revoked_at: null }));
    const approve = jest.fn(async (id: string) => ({ id, type: 'app.install', params: { app_id: 'ollama' }, state: 'accepted' }) as never);
    let calls = 0;
    const approveOptions = jest.fn(async (id: string) => {
      const o = { challenge: `c-${++calls}`, action_sha256: 'sha256:a', plan_sha256: PLAN, expires_at: '2030-01-01T00:00:00Z' };
      return { ...o, device_payload: signingPayload(o.challenge, id, o.action_sha256, PLAN) };
    });
    const api = v0Api({
      features: async () => new Features([OP.approveOptions, OP.approverKeys], 'openapi'),
      approverKeyRegister,
      approveOptions,
      approve,
    });
    await renderApprovals(deps({ mode: 'live', hubUrl: 'https://hub.example', token: 't' }, () => api), k.native);
    await fireEvent.press(await screen.findByTestId('approval-key-setup'));
    expect(await screen.findByText(/Approval key set up/)).toBeTruthy();
    expect(approverKeyRegister).toHaveBeenCalledWith({ public_key: k.spki, label: expect.any(String), key_kind: 'hardware-reported' });
    expect(screen.getByText(/A PIN is not accepted/)).toBeTruthy();

    await fireEvent.press(screen.getByTestId('approve-act-0001'));
    expect(await screen.findByText(/^Approved with this phone's approval key/)).toBeTruthy();
    expect(k.native.sign).toHaveBeenCalledWith(expect.stringMatching(/^onemind-approve-v1\nact-0001\n/), 'Approve: Install ollama', expect.any(String));
    expect((approve.mock.calls[0] as unknown[])[1]).toMatchObject({ device_signature: { key_id: 'ak_1' } });
  });

  it('only read, write and sensitive cards promise the key; destructive and actuate cards say the passkey', async () => {
    jest.mocked(Passkey.isSupported).mockReturnValue(true);
    const k = fakeKey();
    const base = makeActions(Date.now())[0]!;
    const actions = jest.fn(async () => [
      base,
      { ...base, id: 'act-d', type: 'app.remove', params: { app_id: 'ollama' }, risk: 'destructive' as const },
      { ...base, id: 'act-p', risk: 'actuate' as const },
    ]);
    const api = v0Api({
      features: async () => new Features([OP.me, OP.approveOptions, OP.approverKeys], 'openapi'),
      me: async () => owner(1),
      approverKeyRegister: jest.fn(async () => ({ key_id: 'ak_3', label: 'p', key_kind: 'hardware-reported', fingerprint: 'f', created_at: '', last_used_at: null, revoked_at: null })),
      actions,
    });
    await renderApprovals(deps({ mode: 'live', hubUrl: 'https://hub.example', token: 't' }, () => api), k.native);
    await fireEvent.press(await screen.findByTestId('approval-key-setup'));
    await screen.findByTestId('approval-key-remove');
    expect(within(screen.getByTestId('pending-act-0001')).getByText(/A PIN is not accepted/)).toBeTruthy();
    for (const id of ['act-d', 'act-p']) {
      const collapsed = screen.queryByTestId(`expand-${id}`);
      if (collapsed) await fireEvent.press(collapsed);
      const card = within(screen.getByTestId(`pending-${id}`));
      expect(card.queryByText(/A PIN is not accepted/)).toBeNull();
      expect(card.getByText(/may ask for your passkey instead of the approval key/)).toBeTruthy();
    }
  });

  it('a new fingerprint kills the key: the approval is refused and set-up is offered again', async () => {
    const k = fakeKey();
    k.native.sign.mockRejectedValueOnce(Object.assign(new Error('new enrolment'), { code: 'ERR_KEY_INVALIDATED' }));
    const approverKeyRegister = jest.fn(async () => ({ key_id: 'ak_2', label: 'p', key_kind: 'hardware-reported', fingerprint: 'f', created_at: '', last_used_at: null, revoked_at: null }));
    const approverKeyRevoke = jest.fn(async () => undefined);
    const approve = jest.fn();
    const api = v0Api({
      features: async () => new Features([OP.approveOptions, OP.approverKeys], 'openapi'),
      approverKeyRegister,
      approverKeyRevoke,
      approve,
      approveOptions: async (id: string) => ({ challenge: 'z', action_sha256: 'sha256:a', plan_sha256: PLAN, expires_at: '2030-01-01T00:00:00Z', device_payload: signingPayload('z', id, 'sha256:a', PLAN) }),
    });
    await renderApprovals(deps({ mode: 'live', hubUrl: 'https://hub.example', token: 't' }, () => api), k.native);
    await fireEvent.press(await screen.findByTestId('approval-key-setup'));
    await screen.findByTestId('approval-key-remove');
    await fireEvent.press(screen.getByTestId('approve-act-0001'));
    expect(await screen.findByText(/Set up the approval key again/)).toBeTruthy();
    expect(approve).not.toHaveBeenCalled();
    expect(approverKeyRevoke).toHaveBeenCalledWith('ak_2');
    expect(await screen.findByTestId('approval-key-setup')).toBeTruthy();
  });
});

describe('Approvals screen: approve and remember (PR 18a)', () => {
  const RULE = { name: 'Remembered from act-0001', allow: { types: ['app.install'], requested_by: ['agent:ops-agent'], params: { app_id: { const: 'ollama' } } } };
  const SUMMARY = 'agent:ops-agent may app.install for app_id = ollama, up to 10 a day, until 2027-01-03T00:00:00Z; it ends if unused for 14 days. Notices: digest.';
  // #1706: only a key the box proved (L2/L3) approves and remembers, so these keys come back proven unless a test says not.
  const keyRegister = (key_id: string, level: 'L1' | 'L2' = 'L2') =>
    jest.fn(async () => ({ key_id, label: 'Android phone', key_kind: 'hardware-reported', fingerprint: 'sha256:f', created_at: '', last_used_at: null, revoked_at: null, level }));

  /** approve-options as the hub answers it: with `remember`, the rule, its words, their hashes and the proof it takes. */
  function hubOptions(allowed: boolean, summaryShown = SUMMARY) {
    let n = 0;
    return jest.fn(async (id: string, body?: { remember?: object }) => {
      const o = { challenge: `rc-${++n}`, action_sha256: 'sha256:a', plan_sha256: PLAN, expires_at: '2030-01-01T00:00:00Z' };
      if (!body?.remember) return { ...o, device_payload: signingPayload(o.challenge, id, o.action_sha256, PLAN) };
      const remember = {
        rule: RULE, rule_sha256: 'sha256:rule', summary: summaryShown, summary_sha256: summaryHash(SUMMARY), required_level: allowed ? 'L1' : 'L2',
        proof: allowed ? "your passkey, or this phone's approval key after your fingerprint or face" : 'your passkey at L2',
        phone_key: allowed ? { allowed: true, why: null } : { allowed: false, why: 'a rule for a change, or one with no end date, needs your proven key (L2)' },
      };
      return { ...o, remember, device_payload: rememberPayload(o.challenge, id, o.action_sha256, PLAN, 'sha256:rule', summaryHash(SUMMARY)) };
    });
  }

  async function withKey(api: ReturnType<typeof v0Api>, k: ReturnType<typeof fakeKey>) {
    await renderApprovals(deps({ mode: 'live', hubUrl: 'https://hub.example', token: 't' }, () => api), k.native);
    await fireEvent.press(await screen.findByTestId('approval-key-setup'));
    await screen.findByTestId('approval-key-remove');
  }

  it("shows the hub's rule and proof, then signs the rule and its words with the approval key", async () => {
    const k = fakeKey();
    const approveOptions = hubOptions(true);
    const approve = jest.fn(async (id: string) => ({ id, type: 'app.install', params: { app_id: 'ollama' }, state: 'accepted', remembered_policy: 'pol_1' }) as never);
    const api = v0Api({ features: async () => new Features([OP.approveOptions, OP.approverKeys], 'openapi'), approverKeyRegister: keyRegister('ak_r'), approveOptions, approve });
    await withKey(api, k);
    await fireEvent.press(screen.getByTestId('remember-open-act-0001'));
    expect(approveOptions).toHaveBeenCalledWith('act-0001', { remember: {} });
    expect(await screen.findByTestId('remember-summary-act-0001')).toHaveTextContent(SUMMARY);
    expect(screen.getByTestId('remember-proof-act-0001')).toHaveTextContent(/approval key after your fingerprint or face/);
    expect(approve).not.toHaveBeenCalled(); // nothing is approved until the person confirms the rule they read
    await fireEvent.press(screen.getByTestId('remember-confirm-act-0001'));
    expect(await screen.findByText(/^Approved and remembered with this phone's approval key: Install ollama\. The rule is saved/)).toBeTruthy();
    expect(k.native.sign).toHaveBeenCalledWith(
      expect.stringMatching(/^onemind-approve-remember-v1\nact-0001\nsha256:a\n.*\nsha256:rule\nsha256:[0-9a-f]{64}\nrc-1$/),
      'Approve and remember: Install ollama', SUMMARY);
    expect((approve.mock.calls[0] as unknown[])[1]).toMatchObject({ device_signature: { key_id: 'ak_r', challenge: 'rc-1' }, remember: { rule: RULE } });
    expect((approve.mock.calls[0] as unknown[])[1]).not.toHaveProperty('webauthn');
  });

  it('a rule the key may not make says why and is signed with the passkey instead', async () => {
    const k = fakeKey();
    const signed = { id: 'credential', response: { clientDataJSON: 'client', authenticatorData: 'auth', signature: 'sig' } };
    jest.mocked(Passkey.isSupported).mockReturnValue(true);
    jest.mocked(Passkey.get).mockResolvedValue(signed as Awaited<ReturnType<typeof Passkey.get>>);
    const approve = jest.fn(async (id: string) => ({ id, type: 'app.install', params: { app_id: 'ollama' }, state: 'accepted' }) as never);
    const api = v0Api({
      features: async () => new Features([OP.me, OP.approveOptions, OP.approverKeys], 'openapi'), me: async () => owner(1),
      approverKeyRegister: keyRegister('ak_p'), approveOptions: hubOptions(false), approve,
    });
    await withKey(api, k);
    await fireEvent.press(screen.getByTestId('remember-open-act-0001'));
    expect(await screen.findByTestId('remember-why-act-0001')).toHaveTextContent(/needs your proven key \(L2\)/);
    const confirm = screen.getByTestId('remember-confirm-act-0001');
    expect(confirm).toHaveTextContent('Approve and remember with passkey');
    await fireEvent.press(confirm);
    expect(await screen.findByText(/^Approved and remembered with your passkey/)).toBeTruthy();
    expect(k.native.sign).not.toHaveBeenCalled();
    expect((approve.mock.calls[0] as unknown[])[1]).toMatchObject({ webauthn: expect.objectContaining({ signature: 'sig' }), remember: { rule: RULE } });
  });

  it('an unproven (L1) key never signs a rule, even when an older hub offers it: the passkey signs instead (#1706)', async () => {
    const k = fakeKey();
    const signed = { id: 'credential', response: { clientDataJSON: 'client', authenticatorData: 'auth', signature: 'sig' } };
    jest.mocked(Passkey.isSupported).mockReturnValue(true);
    jest.mocked(Passkey.get).mockResolvedValue(signed as Awaited<ReturnType<typeof Passkey.get>>);
    const approve = jest.fn(async (id: string) => ({ id, type: 'app.install', params: { app_id: 'ollama' }, state: 'accepted' }) as never);
    const api = v0Api({
      features: async () => new Features([OP.me, OP.approveOptions, OP.approverKeys], 'openapi'), me: async () => owner(1),
      approverKeyRegister: keyRegister('ak_l1', 'L1'), approveOptions: hubOptions(true), approve,
    });
    await withKey(api, k);
    await fireEvent.press(screen.getByTestId('remember-open-act-0001'));
    const confirm = await screen.findByTestId('remember-confirm-act-0001');
    expect(confirm).toHaveTextContent('Approve and remember with passkey');
    await fireEvent.press(confirm);
    expect(await screen.findByText(/^Approved and remembered with your passkey/)).toBeTruthy();
    expect(k.native.sign).not.toHaveBeenCalled();
  });

  it('words that do not match their hash are never signed', async () => {
    const k = fakeKey();
    const approve = jest.fn();
    const api = v0Api({
      features: async () => new Features([OP.approveOptions, OP.approverKeys], 'openapi'), approverKeyRegister: keyRegister('ak_t'),
      approveOptions: hubOptions(true, 'agent:ops-agent may app.install with any parameters, with no end date.'), approve,
    });
    await withKey(api, k);
    await fireEvent.press(screen.getByTestId('remember-open-act-0001'));
    await fireEvent.press(await screen.findByTestId('remember-confirm-act-0001'));
    expect(await screen.findByText(/asked this phone to sign something other than the card shows/)).toBeTruthy();
    expect(k.native.sign).not.toHaveBeenCalled();
    expect(approve).not.toHaveBeenCalled();
  });

  it("a request the hub will not remember shows the hub's reason and opens no sheet", async () => {
    const k = fakeKey();
    const approveOptions = jest.fn(async () => {
      throw new ApiError(422, 'conflict', 'this request cannot be remembered: its risk is sensitive: a rule covers only read and write requests', { reason: 'remember_refused' });
    });
    const api = v0Api({ features: async () => new Features([OP.approveOptions, OP.approverKeys], 'openapi'), approverKeyRegister: keyRegister('ak_s'), approveOptions });
    await withKey(api, k);
    await fireEvent.press(screen.getByTestId('remember-open-act-0001'));
    expect(await screen.findByText(/cannot be remembered: its risk is sensitive/)).toBeTruthy();
    expect(screen.queryByTestId('remember-act-0001')).toBeNull();
  });
});
