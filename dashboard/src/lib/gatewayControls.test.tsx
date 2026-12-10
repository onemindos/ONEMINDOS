// SPDX-License-Identifier: Apache-2.0
import { renderHook, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../test/helpers';
import { spacesResponse } from '../test/spacesHub';
import { useGateway } from './gateway';

const oldReason = 'The gateway cannot reach the host service on this box (onemind-host.socket), so the action did not run. Your approval is recorded; use the rescue console or the box itself.';
const unavailable = /this box cannot receive this request right now.*rescue console/i;

afterEach(() => vi.unstubAllGlobals());

function gateway() {
  const fetch = vi.fn(async (url: string, init: RequestInit) => {
    if (init.method !== 'GET') return new Response(null, { status: 405 });
    switch (new URL(url).pathname) {
      case '/v1/me/spaces': return spacesResponse();
      case '/v1/backups/kit': return Response.json({ state: 'confirmed' });
      case '/v1/backups/status': return Response.json({ last_verified_restore_at: null });
      case '/v1/system/controls': return Response.json({
        controls: [
          { type: 'system.restart', label: 'Restart', available: false, unavailable_reason: oldReason },
          { type: 'system.shutdown', label: 'Shut down', available: true, unavailable_reason: null },
        ],
        pending: [],
      });
      case '/v1/actions/act-approved': return Response.json({
        id: 'act-approved', state: 'failed', result: { message: oldReason },
      });
      default: return Response.json({ error: 'not_found' }, { status: 404 });
    }
  });
  vi.stubGlobal('fetch', fetch);
  return fetch;
}

it('Troubleshoot disables an unavailable control and shows the local next step on an older box', async () => {
  const fetch = gateway();
  renderApp({ route: '/troubleshoot', token: 'owner-demo', mock: false });
  expect(await screen.findByText(unavailable)).toBeVisible();
  expect(screen.queryByText(/approval is recorded|onemind-host\.socket/i)).toBeNull();
  expect(screen.getByRole('button', { name: 'Restart' })).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Shut down' })).toBeEnabled();
  expect(fetch.mock.calls.some(([, request]) => request.method === 'POST')).toBe(false);
});

it('Recovery shows current availability on the same older box', async () => {
  const fetch = gateway();
  renderApp({ route: '/settings/recovery', token: 'owner-demo', mock: false });
  expect(await screen.findByText(unavailable)).toBeVisible();
  expect(screen.queryByText(/approval is recorded|onemind-host\.socket/i)).toBeNull();
  expect(screen.getByText('Shut down · Available to request')).toBeVisible();
  expect(fetch.mock.calls.some(([, request]) => request.method === 'POST')).toBe(false);
});

it('preserves the result on a previously approved action', async () => {
  gateway();
  const { result } = renderHook(() => useGateway('owner-demo'));
  const action = await result.current.call({ method: 'GET', path: '/v1/actions/act-approved' });
  expect(action).toMatchObject({ state: 'failed', result: { message: oldReason } });
});
