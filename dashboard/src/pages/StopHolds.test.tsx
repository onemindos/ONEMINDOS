// SPDX-License-Identifier: Apache-2.0
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../test/helpers';
import { spacesResponse } from '../test/spacesHub';

const getPasskey = vi.hoisted(() => vi.fn());
vi.mock('../lib/webauthn', async original => ({
  ...(await original<typeof import('../lib/webauthn')>()), getPasskey,
}));

interface Sent { call: string; body?: unknown; key: string | null; grant: string | null }

function hub() {
  const sent: Sent[] = [];
  let stops: Record<string, unknown>[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
    const path = new URL(String(url), window.location.origin).pathname;
    const method = options?.method ?? 'GET';
    const body = options?.body ? JSON.parse(String(options.body)) : undefined;
    const headers = new Headers(options?.headers);
    const grant = headers.get('OneMind-Step-Up');
    sent.push({ call: `${method} ${path}`, body, key: headers.get('Idempotency-Key'), grant });
    if (path === '/v1/me/spaces') return spacesResponse();
    if (path === '/v1/agents/kill-switch') return Response.json({ on: false });
    if (path === '/v1/stop' && method === 'POST') {
      stops = [{
        id: 'stop_fixture', ...body, active: true, created_at: '2026-12-01T10:00:00Z', expires_at: '2026-12-01T11:00:00Z', resumed_at: null,
        targets: [
          { kind: 'app', id: 'notes', status: 'confirmed', detail: 'Scaled to zero' },
          { kind: 'action', id: 'act_fixture', status: 'unconfirmed', detail: 'The gateway did not verify that execution stopped' },
        ],
      }];
      return Response.json(stops[0]);
    }
    if (path === '/v1/stop') return Response.json(stops);
    if (path === '/v1/auth/step-up/options') {
      return Response.json({ challenge_id: 'fixture-challenge', required_level: 'L2', grace: false, publicKey: { challenge: 'fixture' } });
    }
    if (path === '/v1/auth/step-up') return Response.json({ step_up: 'fixture-release-grant', level: 'L2' });
    if (path === '/v1/stop/stop_fixture' && method === 'DELETE') {
      if (grant !== 'fixture-release-grant') return Response.json({
        error: 'unauthenticated', message: 'Verify this release.', reason: 'step_up_required',
        details: [{ step_up: { op: 'stop.resume', target: 'stop_fixture', body: {}, required_level: 'L2' } }],
      }, { status: 401 });
      const released = { ...stops[0], active: false, resumed_at: '2026-12-01T10:05:00Z' };
      stops = [released];
      return Response.json(released);
    }
    if (['/v1/agents', '/v1/automation/rules', '/v1/sites', '/v1/machines', '/v1/auth/sessions', '/v1/tokens'].includes(path)) return Response.json([]);
    return Response.json({ error: 'not_found', message: 'Not in test fixture' }, { status: 404 });
  }));
  return sent;
}

afterEach(() => {
  vi.unstubAllGlobals();
  getPasskey.mockReset();
});

async function openStop(user: ReturnType<typeof userEvent.setup>, token: string) {
  renderApp({ token, mock: false, knownRole: false, route: '/settings/desktop' });
  await user.click(await screen.findByRole('link', { name: 'Open Stop' }));
  return within(await screen.findByRole('region', { name: 'Stop' }));
}

it('applies a timed scoped Stop in the sheet and verifies the owner before release', async () => {
  const user = userEvent.setup();
  const sent = hub();
  let finishPasskey!: (passkey: { id: string }) => void;
  getPasskey.mockImplementation(() => new Promise(resolve => { finishPasskey = resolve; }));
  renderApp({ token: 'owner-demo', mock: false, knownRole: false, route: '/settings/desktop' });
  await user.click(await within(await screen.findByRole('banner')).findByRole('button', { name: 'STOP' }));
  const panel = within(await screen.findByRole('dialog', { name: 'Stop' }));
  expect(await panel.findByText('No scoped Stop is active.')).toBeVisible();
  await user.selectOptions(panel.getByRole('combobox', { name: 'Stop scope' }), 'Apps');
  await user.selectOptions(panel.getByRole('combobox', { name: 'Hold for' }), '1 hour');
  await user.click(panel.getByRole('button', { name: 'Apply Stop' }));
  expect(sent.some(item => item.call === 'POST /v1/stop')).toBe(false);
  const dialog = await screen.findByRole('alertdialog', { name: 'Apply this Stop?' });
  expect(dialog).toHaveTextContent('This stops the installed apps until you resume.');
  await user.click(within(dialog).getByRole('button', { name: 'Apply Stop' }));

  expect(await panel.findByText('1 of 2 confirmed')).toBeVisible();
  const applied = sent.filter(item => item.call === 'POST /v1/stop');
  expect(applied).toHaveLength(1);
  expect(applied[0]!.body).toEqual({ scope: { kind: 'category', id: 'apps' }, level: 'pause', duration: '1h' });
  expect(applied[0]!.key).toBeTruthy();
  expect(panel.getByText(/action act_fixture: unconfirmed\. The gateway did not verify/)).toBeInTheDocument();

  await user.click(panel.getByRole('button', { name: 'Release Apps · Pause' }));
  await user.click(within(await screen.findByRole('alertdialog', { name: 'Release this Stop?' })).getByRole('button', { name: 'Release Stop' }));
  expect(await panel.findByText('Waiting for hub confirmation…')).toBeVisible();
  await waitFor(() => expect(getPasskey).toHaveBeenCalledWith({ challenge: 'fixture' }));
  expect(sent.filter(item => item.call === 'DELETE /v1/stop/stop_fixture').map(item => item.grant)).toEqual([null]);
  await act(async () => finishPasskey({ id: 'fixture-passkey' }));
  await waitFor(() => expect(panel.getByText('No scoped Stop is active.')).toBeVisible());
  const released = sent.filter(item => item.call === 'DELETE /v1/stop/stop_fixture');
  expect(released.map(item => item.grant)).toEqual([null, 'fixture-release-grant']);
  expect(released[0]!.key).toBeTruthy();
  expect(released[0]!.key).not.toBe(applied[0]!.key);
  expect(released[1]!.key).toBe(released[0]!.key);
});

it('does not read or offer scoped Stops to a non-owner', async () => {
  const user = userEvent.setup();
  const sent = hub();
  const panel = await openStop(user, 'adult-demo');
  expect(await panel.findByText('Only the hub owner can stop or resume items.')).toBeVisible();
  expect(panel.queryByRole('button', { name: 'Apply Stop' })).not.toBeInTheDocument();
  expect(sent.some(item => item.call.endsWith(' /v1/stop'))).toBe(false);
});
