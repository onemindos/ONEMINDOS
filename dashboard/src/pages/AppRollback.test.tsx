// SPDX-License-Identifier: Apache-2.0
// Rolling back one app from its management page: the kept releases come from GET /v1/apps/{id}/releases and
// "Roll back" files app.rollback through the review dialog (POST /v1/plans, then POST /v1/actions).
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { App } from '../App';
import { HttpApi } from '../api/client';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';

const release = (revision: number, version: string, extra: Record<string, unknown> = {}) => ({
  revision, version, bundle_sha256: `sha256:${revision}`, images: [], recorded_at: '2026-12-06T10:00:00Z',
  installed_by: revision === 1 ? 'app.install' : 'app.update', current: false, data_snapshot: null, rolled_back_at: null, ...extra,
});

function setup(dataAvailable: boolean, canRollBack = true) {
  const reads: string[] = [];
  const writes: Array<{ path: string; body: Record<string, unknown> }> = [];
  const view = {
    app_id: 'uptime-kuma', current_revision: 2, can_roll_back: canRollBack, reason: canRollBack ? null : 'no earlier release of uptime-kuma is kept on this box',
    rollback_to: canRollBack ? release(1, '2.0.2', { data_snapshot: { available: dataAvailable, taken_at: dataAvailable ? '2026-12-06T09:59:00Z' : null, reason: dataAvailable ? null : 'the data disk is not btrfs' } }) : null,
    data_rollback: { available: dataAvailable, reason: dataAvailable ? null : 'the data disk is not btrfs' },
    auto_rollback: { mode: 'notify', unhealthy_minutes: 10 },
    releases: [release(2, '2.1.0', { current: true }), release(1, '2.0.2')],
  };
  const fetchFn = vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url, window.location.origin).pathname;
    reads.push(path);
    if (path.endsWith('/releases')) return Response.json(view);
    if (path.endsWith('/logs')) return new Response('ready\n', { headers: { 'Content-Type': 'text/plain' } });
    if (path.endsWith('/settings')) return Response.json({ fields: [], values: {} });
    const body = init?.body ? JSON.parse(init.body as string) : {};
    if (init?.method === 'POST') writes.push({ path, body });
    if (path === '/v1/actions') return Response.json({ ...body, id: 'rollback-request', state: 'awaiting_approval' });
    return Response.json({ type: body.type, app_id: 'uptime-kuma', risk: body.params?.restore_data ? 'sensitive' : 'write', policy_verdict: 'needs_approval', reason: null,
      plan: { summary: 'Roll Uptime Kuma back from 2.1.0 to 2.0.2', objects: [], volumes: [], warnings: [] }, plan_sha256: 'sha256:rollback' });
  });
  const http = new HttpApi({ token: 'test-only', fetchFn });
  const api = Object.assign(new MockApi('owner-demo'), {
    appPlan: http.appPlan.bind(http), previewAction: http.previewAction.bind(http), appReleases: http.appReleases.bind(http),
    appSettings: http.appSettings.bind(http), appLogs: http.appLogs.bind(http), createAction: http.createAction.bind(http),
  });
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={['/installed/uptime-kuma']}><SessionProvider deps={{ mock: false, makeApi: () => api, knownPrincipal: () => ({ id: 'test-owner', kind: 'person', role: 'owner' }) }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return { reads, writes, user: userEvent.setup() };
}

describe('rolling back one app', () => {
  it('reviews and files a rollback that also restores the data', async () => {
    const { reads, writes, user } = setup(true);
    const section = await screen.findByRole('region', { name: 'Roll back' });
    expect(await within(section).findByText(/Running version 2.1.0/)).toBeInTheDocument();
    expect(reads).toContain('/v1/apps/uptime-kuma/releases');
    await user.click(within(section).getByLabelText(/Also restore its data from just before the update/));
    await user.click(within(section).getByRole('button', { name: 'Roll back to 2.0.2…' }));
    const dialog = await screen.findByRole('dialog', { name: 'Review app request' });
    expect(within(dialog).getByText('Roll Uptime Kuma back from 2.1.0 to 2.0.2')).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Send request' }));
    await waitFor(() => expect(writes.some((w) => w.path === '/v1/actions')).toBe(true));
    const plan = writes.find((w) => w.path === '/v1/plans')!.body;
    const filed = writes.find((w) => w.path === '/v1/actions')!.body;
    expect(plan).toEqual({ type: 'app.rollback', params: { app_id: 'uptime-kuma', restore_data: true } });
    expect(filed).toMatchObject({ type: 'app.rollback', params: { app_id: 'uptime-kuma', restore_data: true }, plan_sha256: 'sha256:rollback' });
  });

  it('says why data rollback is unavailable and files a code-only rollback', async () => {
    const { writes, user } = setup(false);
    const section = await screen.findByRole('region', { name: 'Roll back' });
    expect(await within(section).findByText(/Data rollback is not available: the data disk is not btrfs/)).toBeInTheDocument();
    expect(within(section).getByLabelText(/Also restore its data/)).toBeDisabled();
    await user.click(within(section).getByRole('button', { name: 'Roll back to 2.0.2…' }));
    await user.click(within(await screen.findByRole('dialog', { name: 'Review app request' })).getByRole('button', { name: 'Send request' }));
    await waitFor(() => expect(writes.some((w) => w.path === '/v1/actions')).toBe(true));
    expect(writes.find((w) => w.path === '/v1/actions')!.body.params).toEqual({ app_id: 'uptime-kuma' });
  });

  it('offers no rollback when nothing earlier is kept', async () => {
    setup(false, false);
    const section = await screen.findByRole('region', { name: 'Roll back' });
    expect(await within(section).findByText(/Nothing to roll back to: no earlier release/)).toBeInTheDocument();
    expect(within(section).queryByRole('button', { name: /Roll back to/ })).not.toBeInTheDocument();
  });
});
