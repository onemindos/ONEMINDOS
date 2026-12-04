// SPDX-License-Identifier: Apache-2.0
// M2-6 and M2-8: the signed catalogue screen, update proposals (a request for the owner, never applied) and the
// app registry card, all read through the generated client.
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';

const ENTRY = { id: 'ntfy', name: 'ntfy', version: '2.11.0', licence: 'Apache-2.0', licence_class: 'permissive', signed_by: 'image',
  images: [{ ref: 'docker.io/binwiederhier/ntfy', tag: 'v2.11.0', digest: 'sha256:0123456789abcdef0123' }] };
const READY = { app_id: 'ntfy', name: 'ntfy', signed_by: 'image', from_version: '2.10.0', to_version: '2.11.0', from_bundle: 'a', to_bundle: 'b', verdict: 'ready' };
const BLOCKED = { app_id: 'kuma', name: 'Uptime Kuma', signed_by: 'channel', from_version: '1', to_version: '2', from_bundle: 'a', to_bundle: 'b', verdict: 'blocked', reason: 'scan found a critical finding' };

function setup(route: string, opts: { catalogue?: unknown[]; updates?: unknown[]; registry?: unknown[]; role?: 'owner' | 'adult' } = {}) {
  const calls: string[] = [];
  const fetchFn = vi.fn(async (input: string, init?: RequestInit) => {
    const path = new URL(input, window.location.origin).pathname;
    calls.push(`${init?.method ?? 'GET'} ${path}`);
    if (path === '/v1/market/catalogue') return Response.json(opts.catalogue ?? [ENTRY]);
    if (path === '/v1/market/updates') return Response.json(opts.updates ?? [READY, BLOCKED]);
    if (path === '/v1/market/updates/propose') return Response.json({ filed: [{ app_id: 'ntfy', action_id: 'act-9', state: 'awaiting_approval' }], skipped: [{ app_id: 'kuma', reason: 'blocked' }] });
    if (path === '/v1/app-registry') return Response.json(opts.registry ?? []);
    return Response.json({ error: { code: 'not_found', message: 'not mocked' } }, { status: 404 });
  });
  vi.stubGlobal('fetch', fetchFn);
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={[route]}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => ({ id: 'test-user', kind: 'person', role: opts.role ?? 'owner' }) }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return { calls, user: userEvent.setup() };
}
afterEach(() => vi.unstubAllGlobals());

describe('signed catalogue', () => {
  it('lists upstream references with image, tag and digest, and proposals with their verdict', async () => {
    setup('/market/catalogue');
    const cat = await screen.findByRole('list', { name: 'Signed catalogue' });
    expect(within(cat).getByText('docker.io/binwiederhier/ntfy:v2.11.0')).toBeInTheDocument();
    expect(within(cat).getByText(/0123456789ab/)).toBeInTheDocument();
    const ups = await screen.findByRole('list', { name: 'Update proposals' });
    expect(within(ups).getByText('Ready')).toBeInTheDocument();
    expect(within(ups).getByText(/scan found a critical finding/)).toBeInTheDocument();
  });

  it('says so when there is nothing, instead of showing placeholders', async () => {
    setup('/market/catalogue', { catalogue: [], updates: [] });
    expect(await screen.findByText('The signed catalogue is empty')).toBeInTheDocument();
    expect(await screen.findByText('No updates to propose')).toBeInTheDocument();
  });

  it('proposing files requests for Approvals and applies nothing', async () => {
    const { calls, user } = setup('/market/catalogue');
    await user.click(await screen.findByRole('button', { name: 'Propose updates now' }));
    const filed = await screen.findByRole('list', { name: 'Filed requests' });
    expect(within(filed).getByRole('link', { name: 'Review in Approvals' })).toHaveAttribute('href', '/approvals?highlight=act-9');
    expect(screen.getByText(/kuma: skipped, blocked/)).toBeInTheDocument();
    expect(calls.filter((c) => c.startsWith('POST'))).toEqual(['POST /v1/market/updates/propose']);
  });

  it('does not offer proposing to a non-owner', async () => {
    setup('/market/catalogue', { role: 'adult' });
    await screen.findByRole('list', { name: 'Update proposals' });
    expect(screen.queryByRole('button', { name: 'Propose updates now' })).not.toBeInTheDocument();
  });
});

describe('app registry card', () => {
  it('shows every kind from the one registry on the Installed screen', async () => {
    const row = (id: string, name: string, kind: string, open: object) => ({ id, name, kind, open, panels: [], verbs: [], search: [], mcp_tools: [] });
    setup('/installed', { registry: [row('notes', 'Notes', 'builtin', { route: '/apps/notes' }), row('org.gimp.GIMP', 'GIMP', 'desktop', { flatpak: 'org.gimp.GIMP' })] });
    const list = await screen.findByRole('list', { name: 'App registry' });
    expect(within(list).getByRole('link', { name: 'Notes' })).toHaveAttribute('href', '/apps/notes');
    expect(list).toHaveTextContent(/GIMP · Desktop app/);
    await waitFor(() => expect(within(list).getByRole('link', { name: 'Manage in Desktop apps' })).toBeInTheDocument());
  });
});
