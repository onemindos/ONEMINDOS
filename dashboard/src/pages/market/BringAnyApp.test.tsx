// SPDX-License-Identifier: Apache-2.0
// Market 2.0 task 7: the Bring any app screen against the real /v1/deploy/*/plan routes through HttpApi.
// Planning installs nothing and files no action; the install is a reviewed app.install request for a person.
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { HttpApi } from '../../api/client';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';
import { withClassicDesktop } from '../../test/spacesHub';

const DIGEST = `ghcr.io/example/web:1.4@sha256:${'a'.repeat(64)}`;
const READY = {
  url: 'compose://notes', ref: 'compose', commit: 'c'.repeat(40), app_id: 'notes', name: 'Notes', version: '0.1.0', revision: 1, verdict: 'ready',
  problems: [], notes: [], images: [DIGEST], scan: { result: 'pass', scanned_at: '2026-12-03T10:00:00Z', checks: { static: { result: 'pass' }, images: { result: 'pass' } } },
  signature: null, action_type: 'app.install', source: 'compose', refusals: [], warnings: ['ghcr.io/example/web:1.4 pinned to sha256:aaaa on this box'],
  facts: { workloads: [{ kind: 'Deployment', name: 'web', container: 'web', image: DIGEST, ports: [3000] }], services: [{ name: 'web', type: 'ClusterIP', ports: [3000] }], storage: [{ name: 'data', size: '5Gi' }] },
};
const BLOCKED = { ...READY, verdict: 'blocked', action_type: null, scan: null, revision: null, facts: { workloads: [], services: [], storage: [] }, problems: [],
  refusals: [{ service: 'web', rule: 'F-06', field: 'privileged', message: 'a privileged container is root on the host' }] };
const RISK = { app_id: 'notes', level: 'amber', approvable: true, approval: 'L1', standing_rule_allowed: false, red_enabled: false, reasons: [{ code: 'high_fixable', text: '3 HIGH vulnerabilities with a fix available.' }], fix: null, unchecked: [] };

afterEach(() => vi.unstubAllGlobals());

function setup(opts: { plan?: unknown; role?: 'owner' | 'adult' } = {}) {
  const writes: Array<{ path: string; body: Record<string, unknown> }> = [];
  const fetchFn = vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url, window.location.origin).pathname;
    if (init?.method === 'POST') writes.push({ path, body: JSON.parse(init.body as string) });
    if (path === '/v1/deploy/compose/plan' || path === '/v1/deploy/helm/plan' || path === '/v1/deploy/image/plan') return Response.json(opts.plan ?? READY);
    return Response.json({});
  });
  vi.stubGlobal('fetch', withClassicDesktop(vi.fn(async (url: string) => (new URL(String(url), window.location.origin).pathname === '/v1/apps/notes/risk' ? Response.json(RISK) : Response.json({})))));
  const http = new HttpApi({ token: 'test-only', fetchFn });
  const preview = async (type: 'app.install' | 'app.update', params: { app_id: string }) => ({ plan: { summary: `${type}: ${params.app_id}`, objects: [], volumes: [], warnings: [] }, plan_sha256: 'sha256:test', app_id: params.app_id, type, risk: 'write', policy_verdict: 'needs_approval', reason: null });
  const api = Object.assign(new MockApi('owner-demo'), {
    planCompose: http.planCompose.bind(http), planHelm: http.planHelm.bind(http), planImage: http.planImage.bind(http),
    appPlan: (id: string) => preview('app.install', { app_id: id }), previewAction: preview,
  });
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={['/bring']}><SessionProvider deps={{ mock: false, makeApi: () => api, knownPrincipal: () => ({ id: 'test-user', kind: 'person', role: opts.role ?? 'owner' }) }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return { writes, api, user: userEvent.setup() };
}

const fill = async (user: ReturnType<typeof userEvent.setup>) => {
  await user.click(await screen.findByRole('radio', { name: 'Compose file' }));
  await user.type(await screen.findByLabelText('App id'), 'notes');
  await user.click(screen.getByLabelText('Compose file', { selector: 'textarea' }));
  await user.paste('services:\n  web:\n    image: ghcr.io/example/web:1.4\n');
  await user.click(screen.getByRole('button', { name: 'Check and plan' }));
};

describe('bring any app', () => {
  it('shows what will run, ports, storage, the scan and the risk card, and installs nothing', async () => {
    const { user, writes, api } = setup();
    const created = vi.spyOn(api, 'createAction');
    await fill(user);
    const plan = await screen.findByRole('region', { name: 'Plan' });
    expect(within(plan).getByText('Notes is ready to request')).toBeInTheDocument();
    const runs = within(plan).getByRole('region', { name: 'What will run' });
    expect(within(runs).getByText(DIGEST)).toBeInTheDocument();
    expect(within(plan).getByRole('region', { name: 'Ports' })).toHaveTextContent('web: 3000 (ClusterIP, reached through the gateway only)');
    expect(within(plan).getByRole('region', { name: 'Storage' })).toHaveTextContent('data: 5Gi');
    expect(within(plan).getByText(/pinned to sha256:aaaa/)).toBeInTheDocument();
    expect(await within(plan).findByText('3 HIGH vulnerabilities with a fix available.')).toBeInTheDocument();
    expect(writes).toEqual([{ path: '/v1/deploy/compose/plan', body: { app_id: 'notes', compose: 'services:\n  web:\n    image: ghcr.io/example/web:1.4\n' } }]);
    expect(created).not.toHaveBeenCalled();
  });

  it('requests the install only after the exact plan is reviewed, then waits in Approvals', async () => {
    const { user, api } = setup();
    const created = vi.spyOn(api, 'createAction');
    await fill(user);
    await user.click(await screen.findByRole('button', { name: 'Review and request the install' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('app.install: notes')).toBeInTheDocument();
    expect(created).not.toHaveBeenCalled();
    await user.click(within(dialog).getByRole('button', { name: 'Send request' }));
    await waitFor(() => expect(created).toHaveBeenCalledTimes(1));
    expect(created.mock.calls[0]?.[0]).toMatchObject({ type: 'app.install', params: { app_id: 'notes' }, plan_sha256: 'sha256:test' });
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Approvals' })).toBeInTheDocument());
  });

  it('plans a Helm chart with its exact version and sends only what was typed', async () => {
    const { user, writes } = setup({ plan: { ...READY, source: 'helm', url: 'helm://notes' } });
    await user.click(await screen.findByLabelText('Helm chart'));
    await user.type(screen.getByLabelText('App id'), 'notes');
    await user.type(screen.getByLabelText('Chart'), 'notes');
    await user.type(screen.getByLabelText('Version'), '1.2.3');
    await user.click(screen.getByRole('button', { name: 'Check and plan' }));
    await screen.findByRole('region', { name: 'Plan' });
    expect(writes).toEqual([{ path: '/v1/deploy/helm/plan', body: { app_id: 'notes', chart: 'notes', version: '1.2.3' } }]);
  });

  it('shows the refusals of a plan that cannot be installed and offers no request', async () => {
    const { user } = setup({ plan: BLOCKED });
    await fill(user);
    const plan = await screen.findByRole('region', { name: 'Plan' });
    expect(within(plan).getByText('Not ready')).toBeInTheDocument();
    expect(within(plan).getByText(/F-06 \(web\) privileged: a privileged container is root on the host/)).toBeInTheDocument();
    expect(within(plan).queryByRole('button', { name: /Review and request/ })).not.toBeInTheDocument();
    expect(within(plan).getByText(/Nothing was installed/)).toBeInTheDocument();
  });

  it('installs an image in one step: paste the name, see the plan, and the reviewed request opens at once', async () => {
    const { user, writes, api } = setup({ plan: { ...READY, source: 'image' } });
    const created = vi.spyOn(api, 'createAction');
    expect(await screen.findByRole('radio', { name: 'Image name' })).toBeChecked();      // the first and default way
    await user.type(screen.getByRole('textbox', { name: 'Image name' }), 'ghcr.io/example/web:1.4');
    await user.type(screen.getByLabelText('Web port (optional)'), '3000');
    await user.click(screen.getByRole('button', { name: 'Check and request the install' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('app.install: notes')).toBeInTheDocument();
    const plan = screen.getByRole('region', { name: 'Plan' });
    expect(within(plan).getByText(/Source: Image name/)).toBeInTheDocument();
    expect(within(plan).getByText(DIGEST)).toBeInTheDocument();                           // the pinned digest is shown
    expect(writes).toEqual([{ path: '/v1/deploy/image/plan', body: { image: 'ghcr.io/example/web:1.4', port: 3000 } }]);
    expect(created).not.toHaveBeenCalled();                                                // nothing filed before the review
    await user.click(within(dialog).getByRole('button', { name: 'Send request' }));
    await waitFor(() => expect(created).toHaveBeenCalledTimes(1));
    expect(created.mock.calls[0]?.[0]).toMatchObject({ type: 'app.install', params: { app_id: 'notes' } });
  });

  it('a blocked image plan opens no request', async () => {
    const { user, api } = setup({ plan: { ...BLOCKED, source: 'image' } });
    const created = vi.spyOn(api, 'createAction');
    await user.type(await screen.findByRole('textbox', { name: 'Image name' }), 'nginx:1.27');
    await user.click(screen.getByRole('button', { name: 'Check and request the install' }));
    expect(await screen.findByText('Not ready')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(created).not.toHaveBeenCalled();
  });

  it('keeps the screen away from a non-owner and sends nothing', async () => {
    const { writes } = setup({ role: 'adult' });
    expect(await screen.findByText(/Only an owner can use this/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Check and plan' })).not.toBeInTheDocument();
    expect(writes).toEqual([]);
  });
});
