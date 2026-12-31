// SPDX-License-Identifier: Apache-2.0
// Notifications, Security, Recovery and Standing approvals against a fake gateway: real values, honest states, no secrets.
import { NavigationContainer } from '@react-navigation/native';
import { fireEvent, render, screen } from '@testing-library/react-native';
import type { ReactElement, ReactNode } from 'react';
import { Features, OP } from '../../api/client';
import { ApiError } from '../../api/types';
import { HubDataProvider } from '../../data';
import { SessionProvider, useSession, type SessionDeps } from '../../session';
import type { Connection } from '../../storage';
import { v0Api } from '../../test/fakes';
import { NotificationsSettingsScreen, RecoverySettingsScreen, SecuritySettingsScreen } from './SettingsPages';
import { StandingApprovalsScreen } from './StandingApprovalsScreen';

const LIVE: Connection = { mode: 'live', hubUrl: 'https://hub.example', token: 't' };
const OWNER_ME = { principal: { id: 'owner', kind: 'person' as const, role: 'owner' as const }, token: null, session: null, passkeys: 0, capabilities: ['can_approve', 'can_request'] };
const ALL = [OP.me, OP.notificationPrefs, OP.notificationChannels, OP.approvalPolicies, OP.approvalPolicyRemove, OP.passkeys, OP.authMethods, OP.authSessions,
  OP.tokens, OP.killSwitch, OP.auditVerify, OP.tls, OP.verificationRequirements, OP.backupKit, OP.backupStatus, OP.systemControls];

function Gate({ children }: { children: ReactNode }) {
  const s = useSession().session;
  return s && s.features.source !== 'unknown' ? children : null;
}

async function mount(ui: ReactElement, getJson?: (p: string) => Promise<unknown>, deleteJson?: (p: string) => Promise<unknown>, ops: string[] = ALL) {
  const api = v0Api({ features: async () => new Features(ops, 'openapi'), me: async () => OWNER_ME, actions: async () => [], getJson, deleteJson });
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
}
const status = (code: number) => new ApiError(code, code === 403 ? 'permission_denied' : 'not_found', 'x');

describe('Notifications settings', () => {
  it('shows the pause, retention, mutes and channels the box reports', async () => {
    const getJson = jest.fn(async (p: string) => p.endsWith('preferences')
      ? { retention_days: 30, mutes: [{ topic: 'backup', channel: 'email' }], silence: { until: '2099-01-01T00:00:00Z', reason: 'Holiday' } }
      : [{ id: 'c1', label: 'Family email', kind: 'email', enabled: false }]);
    await mount(<NotificationsSettingsScreen />, getJson);
    expect(await screen.findByText(/Paused until .*Holiday/)).toBeTruthy();
    expect(screen.getByText('The inbox keeps 30 days.')).toBeTruthy();
    expect(screen.getByText('backup on email')).toBeTruthy();
    expect(screen.getByText('Family email')).toBeTruthy();
    expect(screen.getByText('off')).toBeTruthy();
  });

  it('says plainly when the box does not serve the route, and invents nothing', async () => {
    await mount(<NotificationsSettingsScreen />, async () => { throw status(404); });
    expect((await screen.findAllByText(/does not offer .* to the phone yet/)).length).toBe(2);
    expect(screen.queryByTestId('notif-prefs')).toBeNull();
  });

  it('is honest when the phone client cannot read at all (demo)', async () => {
    await mount(<NotificationsSettingsScreen />, undefined);
    expect((await screen.findAllByText(/does not offer/)).length).toBe(2);
  });
});

describe('Security settings', () => {
  it('summarises counts from the box and marks owner-only rows', async () => {
    const getJson = async (p: string) => {
      if (p === '/v1/auth/passkeys') return [{ level: 'L2' }, { level: 'L1' }];
      if (p === '/v1/auth/methods') return { totp: false };
      if (p === '/v1/auth/sessions') return [{}, {}, {}];
      if (p === '/v1/tokens') return [];
      if (p === '/v1/audit/verify') return { ok: true };
      throw status(403);
    };
    await mount(<SecuritySettingsScreen />, getJson);
    expect(await screen.findByText('2 registered, 1 proven')).toBeTruthy();
    expect(screen.getByText('Off (a fallback)')).toBeTruthy();
    expect(screen.getByText('3 sessions')).toBeTruthy();
    expect(screen.getByText('Verified')).toBeTruthy();
    expect(screen.getAllByText('Owner only').length).toBeGreaterThan(0);
  });
});

describe('Recovery settings', () => {
  it('shows the kit state, last restore and system controls', async () => {
    const getJson = async (p: string) => {
      if (p === '/v1/backups/kit') return { state: 'issued', disk_key_included: false, uncovered_destinations: ['usb'] };
      if (p === '/v1/backups/status') return { last_verified_restore_at: null };
      return { controls: [
        { type: 'system.restart', label: 'Restart', available: true, needs_passkey: false },
        { type: 'system.factory_reset', label: 'Factory reset', available: false, needs_passkey: true },
      ] };
    };
    await mount(<RecoverySettingsScreen />, getJson);
    expect(await screen.findByText('Needs confirmation')).toBeTruthy();
    expect(screen.getByText('The disk key is not in your kit yet.')).toBeTruthy();
    expect(screen.getByText('1 backup destination is not covered by the kit.')).toBeTruthy();
    expect(screen.getByText('No verified restore')).toBeTruthy();
    expect(screen.getByText('Needs a passkey')).toBeTruthy();
  });

  it('explains unavailable power controls without showing an approval result', async () => {
    const unavailable_reason = 'The host service (onemind-host.socket) could not be reached. Your approval is recorded.';
    await mount(<RecoverySettingsScreen />, async (path) => {
      if (path !== '/v1/system/controls') return {};
      return {
        controls: [
          { type: 'system.restart', label: 'Restart', available: false, unavailable_reason },
          { type: 'system.shutdown', label: 'Shut down', available: false, unavailable_reason },
          { type: 'system.factory_reset', label: 'Factory reset' },
        ],
        pending: [],
      };
    });

    expect(await screen.findByText(/Use the controls on the box itself to restart or shut down/)).toBeTruthy();
    expect(screen.getAllByText('This box cannot receive this request right now.')).toHaveLength(2);
    expect(screen.getByText('The box did not report availability.')).toBeTruthy();
    expect(screen.queryByText('Available to request')).toBeNull();
    expect(screen.queryByText(/approval is recorded|onemind-host\.socket/)).toBeNull();
    expect(screen.queryByRole('button', { name: /^(Restart|Shut down)$/ })).toBeNull();
  });
});

describe('Standing approvals', () => {
  const policy = { id: 'p1', name: 'Nightly restarts', state: 'active', allow: { types: ['app.restart'], requested_by: ['agent:hermes'] }, limits: { per_day: 3 }, uses_24h: 1, expires_at: '2099-01-01T00:00:00Z' };

  it('lists a policy and removes it only after a second tap', async () => {
    const deleteJson = jest.fn(async () => undefined);
    await mount(<StandingApprovalsScreen />, async () => [policy], deleteJson);
    expect(await screen.findByText('Nightly restarts')).toBeTruthy();
    expect(screen.getByText('Covers app.restart')).toBeTruthy();
    expect(screen.getByText('Today 1 of 3', { exact: false })).toBeTruthy();
    await fireEvent.press(screen.getByTestId('policy-remove-p1'));
    expect(deleteJson).not.toHaveBeenCalled();
    await fireEvent.press(await screen.findByTestId('policy-confirm-p1'));
    expect(deleteJson).toHaveBeenCalledWith('/v1/approval-policies/p1');
    expect(await screen.findByText(/removed\. Its requests wait for you again/)).toBeTruthy();
  });

  it('has no remove button when the box does not list the route', async () => {
    await mount(<StandingApprovalsScreen />, async () => [policy], async () => undefined, ALL.filter((o) => o !== OP.approvalPolicyRemove));
    await screen.findByText('Nightly restarts');
    expect(screen.queryByTestId('policy-remove-p1')).toBeNull();
  });

  it('tells a non-owner it is owner only and an empty list honestly', async () => {
    await mount(<StandingApprovalsScreen />, async () => { throw status(403); });
    expect(await screen.findByText('Only an owner can see standing approvals.')).toBeTruthy();
  });

  it('shows an honest empty state', async () => {
    await mount(<StandingApprovalsScreen />, async () => []);
    expect(await screen.findByText(/None yet\. Every request waits for you/)).toBeTruthy();
  });
});
