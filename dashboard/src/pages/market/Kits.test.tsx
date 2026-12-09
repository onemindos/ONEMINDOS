// SPDX-License-Identifier: Apache-2.0
// Market 3.0 task 13: the Kits screen against GET /v1/kits through HttpApi. "Install kit" files one kit.install
// (POST /v1/kits/{id}/install) for the chosen apps; each app can still be its own reviewed app.install request.
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { HttpApi } from '../../api/client';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';

const member = (id: string, over: Record<string, unknown> = {}) => ({ id, optional: false, why: `${id} is needed`, in_catalog: true, status: 'not_installed', tier: 'verified', risk: 'green', installable: true, ...over });
const KIT = { id: 'offline-knowledge', name: 'Offline knowledge', description: 'Read and search without the internet.', profiles: ['home'], ready: false,
  apps: [member('kiwix'), member('notes', { optional: true, risk: 'amber' }), member('wiki', { status: 'installed' }), member('ghost', { in_catalog: false, installable: false, tier: null, risk: null })] };

function setup(opts: { kits?: unknown; role?: 'owner' | 'adult'; route?: string; install?: { status: number; body: unknown } } = {}) {
  const fetchFn = vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url, window.location.origin).pathname;
    if (path === '/v1/kits/offline-knowledge/install' && init?.method === 'POST') {
      const res = opts.install ?? { status: 202, body: { id: 'act_kit1', type: 'kit.install', state: 'awaiting_approval', params: { kit_id: 'offline-knowledge' } } };
      return Response.json(res.body, { status: res.status });
    }
    if (path === '/v1/kits') return Response.json(opts.kits ?? [KIT]);
    if (path === '/v1/kits/offline-knowledge') return Response.json(KIT);
    if (path.startsWith('/v1/kits/')) return Response.json({ error: { code: 'not_found', message: 'no such kit' } }, { status: 404 });
    return Response.json({});
  });
  const http = new HttpApi({ token: 'test-only', fetchFn });
  const preview = async (type: 'app.install', params: { app_id: string }) => ({ plan: { summary: `${type}: ${params.app_id}`, objects: [], volumes: [], warnings: [] }, plan_sha256: `sha256:${params.app_id}`, app_id: params.app_id, type, risk: 'write', policy_verdict: 'needs_approval', reason: null });
  const api = Object.assign(new MockApi('owner-demo'), { kits: http.kits.bind(http), kit: http.kit.bind(http), installKit: http.installKit.bind(http), appPlan: (id: string) => preview('app.install', { app_id: id }), previewAction: preview });
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={[opts.route ?? '/kits']}><SessionProvider deps={{ mock: false, makeApi: () => api, knownPrincipal: () => ({ id: 'test-user', kind: 'person', role: opts.role ?? 'owner' }) }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return { api, fetchFn, user: userEvent.setup() };
}

describe('kits', () => {
  it('lists each kit with its members, their status, tier and risk', async () => {
    const { user } = setup();
    const kit = await screen.findByRole('region', { name: 'Offline knowledge' });
    expect(within(kit).getByText('Read and search without the internet.')).toBeInTheDocument();
    await user.click(within(kit).getByText(/Details: 4 apps/));
    const table = within(kit).getByRole('table', { name: 'Apps in Offline knowledge' });
    expect(within(table).getByText('notes (optional)')).toBeInTheDocument();
    expect(within(table).getByText('not in this catalogue')).toBeInTheDocument();
    expect(within(table).getByText('amber')).toBeInTheDocument();
    expect(within(table).getByRole('checkbox', { name: 'Install kiwix' })).toBeChecked();
    expect(within(table).getByRole('checkbox', { name: 'Install notes' })).not.toBeChecked();
    expect(within(table).queryByRole('checkbox', { name: 'Install wiki' })).not.toBeInTheDocument();
  });

  it('requests one reviewed install per chosen app and installs nothing itself', async () => {
    const { user, api } = setup();
    const created = vi.spyOn(api, 'createAction');
    const kit = await screen.findByRole('region', { name: 'Offline knowledge' });
    await user.click(within(kit).getByText(/Details/));
    await user.click(within(kit).getByRole('checkbox', { name: 'Install notes' }));
    await user.click(within(kit).getByRole('button', { name: 'Request 2 installs' }));
    await user.click(within(await screen.findByRole('dialog')).getByText('Send request'));
    expect(created).toHaveBeenCalledTimes(1);
    await user.click(within(await screen.findByRole('dialog')).getByText('Send request'));
    await waitFor(() => expect(created).toHaveBeenCalledTimes(2));
    expect(created.mock.calls.map((c) => [c[0].type, c[0].params])).toEqual([['app.install', { app_id: 'kiwix' }], ['app.install', { app_id: 'notes' }]]);
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Approvals' })).toBeInTheDocument());
  });

  it('Install kit files one kit.install for the chosen apps and opens Approvals', async () => {
    const { user, api, fetchFn } = setup();
    const created = vi.spyOn(api, 'createAction');
    const kit = await screen.findByRole('region', { name: 'Offline knowledge' });
    await user.click(within(kit).getByText(/Details/));
    await user.click(within(kit).getByRole('checkbox', { name: 'Install notes' }));
    await user.click(within(kit).getByRole('button', { name: 'Install kit' }));
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Approvals' })).toBeInTheDocument());
    const posts = fetchFn.mock.calls.filter(([, init]) => init?.method === 'POST');
    expect(posts).toHaveLength(1);
    const [url, init] = posts[0]!;
    expect(new URL(String(url), window.location.origin).pathname).toBe('/v1/kits/offline-knowledge/install');
    expect(JSON.parse(String(init?.body))).toEqual({ apps: ['kiwix', 'notes'] });
    expect(new Headers(init?.headers).get('Idempotency-Key')).toBeTruthy();
    expect(created).not.toHaveBeenCalled();
  });

  it('shows the plain reason when the box refuses the kit', async () => {
    const { user } = setup({ install: { status: 409, body: { error: 'stale_precondition', reason: 'kit_member_refused', message: 'Offline knowledge cannot be installed under one approval: Kiwix is tier blocked. Nothing was filed.' } } });
    const kit = await screen.findByRole('region', { name: 'Offline knowledge' });
    await user.click(within(kit).getByRole('button', { name: 'Install kit' }));
    expect(await within(kit).findByText(/Kiwix is tier blocked. Nothing was filed./)).toBeInTheDocument();
  });

  it('cancelling a review sends nothing and says so', async () => {
    const { user, api } = setup();
    const created = vi.spyOn(api, 'createAction');
    await user.click(await screen.findByRole('button', { name: 'Request 1 install' }));
    await user.click(within(await screen.findByRole('dialog')).getByText('Cancel'));
    expect(await screen.findByText('No request was sent.')).toBeInTheDocument();
    expect(created).not.toHaveBeenCalled();
  });

  it('opens one kit from its own route with the details showing', async () => {
    setup({ route: '/kits/offline-knowledge' });
    const kit = await screen.findByRole('region', { name: 'Offline knowledge' });
    expect(within(kit).getByRole('table', { name: 'Apps in Offline knowledge' })).toBeVisible();
    expect(within(kit).getByRole('button', { name: 'Request 1 install' })).toBeEnabled();
  });

  it('says so when the box has no such kit', async () => {
    setup({ route: '/kits/nothing' });
    expect(await screen.findByText(/This box has no kit called nothing/)).toBeInTheDocument();
  });

  it('has an honest empty state, and a fully installed kit offers no request', async () => {
    setup({ kits: [] });
    expect(await screen.findByText(/No kit is on this box's catalogue yet/)).toBeInTheDocument();
  });

  it('says when every app is installed', async () => {
    setup({ kits: [{ ...KIT, ready: true, apps: [member('kiwix', { status: 'installed' })] }] });
    expect(await screen.findByText('Every app in this kit is installed.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Request/ })).not.toBeInTheDocument();
  });
});
