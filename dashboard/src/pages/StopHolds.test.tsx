// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../test/helpers';
import { spacesResponse } from '../test/spacesHub';

interface Sent { call: string; body?: unknown; key: string | null }

function hub(initialStops: Record<string, unknown>[] = []) {
  const sent: Sent[] = [];
  let stops = initialStops;
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
    const path = new URL(String(url), window.location.origin).pathname;
    const method = options?.method ?? 'GET';
    const body = options?.body ? JSON.parse(String(options.body)) : undefined;
    sent.push({ call: `${method} ${path}`, body, key: new Headers(options?.headers).get('Idempotency-Key') });
    if (path === '/v1/me/spaces') return spacesResponse();
    if (path === '/v1/agents/kill-switch') return Response.json({ on: false });
    if (path === '/v1/stop' && method === 'POST') {
      stops = [{
        id: 'stop_fixture', ...body, active: true, created_at: '2026-12-01T10:00:00Z', expires_at: '2026-12-01T11:00:00Z', resumed_at: null,
        targets: [
          { kind: 'app', id: 'notes', status: 'confirmed', detail: 'Scaled to zero' },
          { kind: 'app', id: 'calendar', status: 'confirmed', detail: 'Scaled to zero' },
          { kind: 'action', id: 'act_fixture', status: 'unconfirmed', detail: 'The gateway did not verify that execution stopped' },
        ],
      }];
      return Response.json(stops[0]);
    }
    if (path === '/v1/stop') return Response.json(stops);
    if (path === '/v1/stop/stop_fixture' && method === 'DELETE') {
      const released = { ...stops[0], active: false, resumed_at: '2026-12-01T10:05:00Z' };
      stops = [released];
      return Response.json(released);
    }
    if (['/v1/agents', '/v1/automation/rules', '/v1/sites', '/v1/machines', '/v1/auth/sessions', '/v1/tokens'].includes(path)) return Response.json([]);
    return Response.json({ error: 'not_found', message: 'Not in test fixture' }, { status: 404 });
  }));
  return sent;
}

afterEach(() => vi.unstubAllGlobals());

async function openStop(user: ReturnType<typeof userEvent.setup>, token: string) {
  renderApp({ token, mock: false, knownRole: false, route: '/settings/desktop' });
  await user.click(await screen.findByRole('link', { name: 'Open Stop' }));
  return within(await screen.findByRole('region', { name: 'Stop' }));
}

it('applies a scoped Stop after confirmation, shows what the hub confirmed, and releases it', async () => {
  const user = userEvent.setup();
  const sent = hub();
  const panel = await openStop(user, 'owner-demo');
  expect(await panel.findByText('No scoped Stop is active.')).toBeVisible();
  await user.selectOptions(panel.getByRole('combobox', { name: 'What' }), 'Apps');
  expect(panel.getByRole('combobox', { name: 'How' })).toHaveValue('pause');
  await user.selectOptions(panel.getByRole('combobox', { name: 'How long' }), '1 hour');
  await user.click(panel.getByRole('button', { name: 'Stop' }));
  expect(sent.some(item => item.call === 'POST /v1/stop')).toBe(false);
  const dialog = await screen.findByRole('alertdialog', { name: 'Apply this Stop?' });
  expect(dialog).toHaveTextContent('This stops the installed apps until you resume.');
  await user.click(within(dialog).getByRole('button', { name: 'Stop' }));

  expect(await panel.findByText('2 of 3 have stopped')).toBeVisible();
  const applied = sent.filter(item => item.call === 'POST /v1/stop');
  expect(applied).toHaveLength(1);
  expect(applied[0]!.body).toEqual({ scope: { kind: 'category', id: 'apps' }, level: 'pause', duration: '1h' });
  expect(applied[0]!.key).toBeTruthy();
  expect(panel.getByText(/action act_fixture: unconfirmed\. The gateway did not verify/)).toBeInTheDocument();

  await user.click(panel.getByRole('button', { name: 'Resume Apps · Pause' }));
  await user.click(within(await screen.findByRole('alertdialog', { name: 'Release this Stop?' })).getByRole('button', { name: 'Release Stop' }));
  await waitFor(() => expect(panel.getByText('No scoped Stop is active.')).toBeVisible());
  const released = sent.filter(item => item.call === 'DELETE /v1/stop/stop_fixture');
  expect(released).toHaveLength(1);
  expect(released[0]!.key).toBeTruthy();
  expect(released[0]!.key).not.toBe(applied[0]!.key);
});

it('reports that nothing was running when a scoped Stop has no targets', async () => {
  hub([{ id: 'empty', scope: { kind: 'everything' }, level: 'pause', active: true, targets: [] }]);
  const panel = await openStop(userEvent.setup(), 'owner-demo');
  const count = await panel.findByText('Nothing was running');
  expect(count).toBeVisible();
  const activeStop = within(count.closest('li')!);
  expect(activeStop.getByText('Until I resume')).toBeVisible();
  expect(activeStop.getByRole('button', { name: 'Resume Everything · Pause' })).toBeEnabled();
});

it('does not read or offer scoped Stops to a non-owner', async () => {
  const user = userEvent.setup();
  const sent = hub();
  const panel = await openStop(user, 'adult-demo');
  expect(await panel.findByText('Only the hub owner can stop or resume items.')).toBeVisible();
  expect(panel.queryByRole('button', { name: 'Stop' })).not.toBeInTheDocument();
  expect(sent.some(item => item.call.endsWith(' /v1/stop'))).toBe(false);
});
