// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { components } from '@onemind/sdk';
import { afterEach, expect, it, vi } from 'vitest';
import { forgetStopScopes } from '../shell/stop/namedStops';
import { renderApp } from '../test/helpers';
import { spacesResponse } from '../test/spacesHub';

const passkey = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock('../lib/webauthn', async importOriginal => ({
  ...await importOriginal<typeof import('../lib/webauthn')>(),
  getPasskey: passkey.get,
  webauthnSupported: () => true,
}));

type Refusal = 'write' | 'read-after-write';
type StopView = components['schemas']['StopView'];
/** `refuse`: what the hub turns down next for pace. */
function hub({ accept = true, refuse = [], verifyResume = false, named = false }:
  { accept?: boolean; refuse?: Refusal[]; verifyResume?: boolean; named?: boolean } = {}) {
  const tooMany = () => Response.json({ error: 'rate_limited', reason: 'rate', message: 'too many requests' }, { status: 429 });
  let readsRefused = false;
  let stopped = false;
  let ruleEnabled = true;
  let agentCancelled = false;
  const sent: string[] = [];
  const holds = new Map<string, StopView>();
  const agent = () => ({ id: 'agent:fixture', budget_per_day: 20, used_24h: 1, pending_approvals: 0, cancelled: agentCancelled });
  const rule = () => ({ id: 'rul_fixture', name: 'Night backup', enabled: ruleEnabled });
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
    const path = new URL(String(url), window.location.origin).pathname;
    const method = options?.method ?? 'GET';
    sent.push(`${method} ${path}`);
    if (path === '/v1/me/spaces') return spacesResponse();
    if (path === '/v1/auth/step-up/options') return Response.json({ publicKey: { challenge: 'fixture' } });
    if (path === '/v1/auth/step-up') return Response.json({ step_up: 'fixture-resume-grant' });
    if (path === '/v1/agents/kill-switch') {
      if (method === 'PUT') {
        const body = JSON.parse(String(options?.body));
        const requested = body.on;
        if (verifyResume && requested === false && new Headers(options?.headers).get('OneMind-Step-Up') !== 'fixture-resume-grant') {
          return Response.json({ error: 'unauthenticated', message: 'Confirm it is you', reason: 'step_up_required',
            details: [{ step_up: { op: 'stop.resume', target: 'agents:global', body, required_level: 'L2', box: 'alt' } }] }, { status: 401 });
        }
        const how = refuse.shift();
        if (how === 'write') return tooMany();
        readsRefused = how === 'read-after-write';
        if (accept) stopped = requested;
        return Response.json({ on: requested });
      }
      if (readsRefused) return tooMany();
      return Response.json({ on: stopped });
    }
    if (path === '/v1/agents') return Response.json([agent()]);
    if (path === '/v1/agents/agent%3Afixture/cancel') { agentCancelled = true; return Response.json(agent()); }
    if (path === '/v1/agents/agent%3Afixture') return Response.json(agent());
    if (path === '/v1/automation/rules') return Response.json([rule()]);
    if (path === '/v1/automation/rules/rul_fixture/disable') { ruleEnabled = false; return Response.json(rule()); }
    if (path === '/v1/automation/rules/rul_fixture') return Response.json(rule());
    if (path === '/openapi.json') return Response.json({ components: { schemas: { StopScope: { properties: {
      kind: { enum: named ? ['category', 'app', 'machine'] : ['category'] },
    } } } } });
    if (path === '/v1/apps') return Response.json([{ id: 'whoami', installed: true }, { id: 'absent', installed: false }]);
    if (path === '/v1/machines') return Response.json([{ name: named ? 'guest' : 'test-guest' }]);
    if (path === '/v1/stop' && method === 'GET') return Response.json([...holds.values()]);
    if (path === '/v1/stop' && method === 'POST') {
      const body: components['schemas']['StopRequest'] = JSON.parse(String(options?.body));
      const id = `stop-${body.scope.kind}-${body.scope.id}`;
      const row: StopView = { ...body, id, active: true, created_at: '2026-12-26T10:00:00Z', expires_at: null, resumed_at: null,
        targets: [{ kind: body.scope.kind, id: body.scope.id ?? 'all', status: 'confirmed', detail: 'Stopped' }] };
      holds.set(id, row);
      return Response.json(row);
    }
    if (path.startsWith('/v1/stop/') && method === 'DELETE') {
      const id = path.split('/').at(-1)!;
      const row = holds.get(id)!;
      if (verifyResume && new Headers(options?.headers).get('OneMind-Step-Up') !== 'fixture-resume-grant') {
        return Response.json({ error: 'unauthenticated', message: 'Confirm it is you', reason: 'step_up_required',
          details: [{ step_up: { op: 'stop.resume', target: id, body: {}, required_level: 'L2', box: 'alt' } }] }, { status: 401 });
      }
      holds.delete(id);
      return Response.json({ ...row, active: false });
    }
    if (path === '/v1/auth/sessions') return Response.json([{ id: 'one', client: 'dashboard' }, { id: 'two', client: 'dashboard' }]);
    if (path === '/v1/tokens') return Response.json([]);
    if (path === '/v1/network') return Response.json({ available: true, interfaces: [{ name: 'eth-test' }] });
    return Response.json({ error: 'not_found', message: 'Not in test fixture' }, { status: 404 });
  }));
  return sent;
}

afterEach(() => { vi.unstubAllGlobals(); forgetStopScopes(); passkey.get.mockReset(); });

async function openStop(user: ReturnType<typeof userEvent.setup>, token = 'owner-demo') {
  renderApp({ token, mock: false, knownRole: false, route: '/settings/desktop' });
  await user.click(await screen.findByRole('link', { name: 'Open Stop' }));
  return within(await screen.findByRole('region', { name: 'Stop' }));
}

async function confirm(user: ReturnType<typeof userEvent.setup>, accessibleName: string) {
  const dialog = await screen.findByRole('alertdialog');
  await user.click(within(dialog).getByRole('button', { name: accessibleName }));
}

it('releases the exact app hold after owner verification and leaves the guest held', async () => {
  const user = userEvent.setup();
  const sent = hub({ named: true, verifyResume: true });
  passkey.get.mockResolvedValue({ id: 'fixture-passkey' });
  const panel = await openStop(user);
  const what = await panel.findByRole('combobox', { name: 'What' });
  await within(what).findByRole('option', { name: 'App whoami' });
  expect(within(what).queryByRole('option', { name: 'App absent' })).toBeNull();
  for (const [id, label] of [['app:whoami', 'App whoami'], ['machine:guest', 'Virtual machine guest']] as const) {
    await user.selectOptions(what, id);
    await user.click(panel.getByRole('button', { name: 'Stop' }));
    await confirm(user, 'Stop');
    expect(await panel.findByRole('button', { name: `Resume ${label} · Pause` })).toBeVisible();
  }
  expect(passkey.get).not.toHaveBeenCalled();
  await user.click(panel.getByRole('button', { name: 'Resume App whoami · Pause' }));
  await confirm(user, 'Release Stop');
  await user.click(await screen.findByRole('button', { name: 'Use a passkey' }));
  await waitFor(() => expect(panel.queryByRole('button', { name: 'Resume App whoami · Pause' })).toBeNull());
  expect(passkey.get).toHaveBeenCalledOnce();
  expect(sent.filter(call => call.startsWith('DELETE /v1/stop/'))).toEqual(Array(2).fill('DELETE /v1/stop/stop-app-whoami'));
  expect(panel.getByRole('button', { name: 'Resume Virtual machine guest · Pause' })).toBeVisible();
});

it('uses the existing kill switch, checks the hub, then keeps a review and resume bar', async () => {
  const user = userEvent.setup();
  const sent = hub();
  const panel = await openStop(user);
  const all = await panel.findByRole('button', { name: 'Stop all AI' });
  await waitFor(() => expect(all).toBeEnabled());
  expect(panel.queryByRole('combobox', { name: 'Duration' })).toBeNull();
  await user.click(all);
  expect(sent).not.toContain('PUT /v1/agents/kill-switch');
  await confirm(user, 'Stop AI agent requests');
  expect(await panel.findByText('AI agents are stopped')).toBeVisible();
  await user.click(panel.getByRole('button', { name: 'Close Stop' }));
  const notice = within(await screen.findByRole('complementary', { name: 'Stop status' }));
  expect(notice.getByRole('link', { name: 'Review' })).toHaveAttribute('href', '/stop');
  expect(notice.getByRole('status')).toHaveTextContent('Confirmed: AI agent requests blocked');
  await user.click(notice.getByRole('button', { name: 'Resume AI agents' }));
  await confirm(user, 'Resume AI agents');
  await waitFor(() => expect(screen.queryByRole('complementary', { name: 'Stop status' })).not.toBeInTheDocument());
  expect(sent.filter(call => call === 'PUT /v1/agents/kill-switch')).toHaveLength(2);
});

it('does not show a stopped state when hub readback contradicts the write', async () => {
  const user = userEvent.setup();
  hub({ accept: false });
  const panel = await openStop(user);
  const all = await panel.findByRole('button', { name: 'Stop all AI' });
  await waitFor(() => expect(all).toBeEnabled());
  await user.click(all);
  await confirm(user, 'Stop AI agent requests');
  expect(await panel.findByRole('alert')).toHaveTextContent('Stop change unconfirmed');
  expect(panel.queryByText('AI agents are stopped')).not.toBeInTheDocument();
  await user.click(panel.getByRole('button', { name: 'Close Stop' }));
  const notice = await screen.findByRole('complementary', { name: 'Stop status' });
  expect(notice).toHaveTextContent('A Stop state is unconfirmed');
  expect(notice).not.toHaveAttribute('data-confirmed');
});

it('filters actionable groups and folds items without a Stop control', async () => {
  const user = userEvent.setup();
  hub();
  const panel = await openStop(user);
  const groups = await panel.findByRole('combobox', { name: 'Group' });
  expect(within(groups).getAllByRole('option').map(option => option.textContent)).toEqual(['All groups', 'AI agents', 'Automations']);
  expect(panel.queryByRole('combobox', { name: 'Place' })).toBeNull();
  expect(panel.queryByRole('checkbox', { name: 'Started by Legacy' })).toBeNull();
  await panel.findByText('dashboard · Sessions and tokens × 2');
  const folded = panel.getByText(/^Stop not available yet \(\d+\)$/);
  expect(folded.closest('details')).not.toHaveAttribute('open');
  expect(panel.getByText('test-guest · Machines')).not.toBeVisible();
  await user.click(folded);
  expect(panel.getByText('test-guest · Machines')).toBeVisible();
  expect(panel.getByText('dashboard · Sessions and tokens × 2')).toBeVisible();
  expect(folded).toHaveTextContent(`(${[...folded.closest('details')!.querySelectorAll('li')]
    .reduce((total, row) => total + Number(row.textContent?.match(/× (\d+)$/)?.[1] ?? 1), 0)})`);
  await user.selectOptions(groups, 'Automations');
  expect(panel.getByRole('button', { name: 'Pause Night backup' })).toBeVisible();
  expect(panel.queryByRole('button', { name: 'Cancel agent:fixture' })).toBeNull();
  await user.selectOptions(groups, 'AI agents');
  expect(panel.getByRole('button', { name: 'Cancel agent:fixture' })).toBeVisible();
  expect(panel.queryByRole('button', { name: 'Pause Night backup' })).toBeNull();
});

it('confirms both supported per-item controls and reads their updated state', async () => {
  const user = userEvent.setup();
  const sent = hub();
  const panel = await openStop(user);
  await user.click(await panel.findByRole('button', { name: 'Pause Night backup' }));
  await confirm(user, 'Pause Night backup');
  expect(await panel.findByText('Paused · confirmed')).toBeVisible();
  expect(sent).toContain('GET /v1/automation/rules/rul_fixture');
  await user.click(await panel.findByRole('button', { name: 'Cancel agent:fixture' }));
  const dialog = await screen.findByRole('alertdialog');
  expect(dialog).toHaveTextContent('revokes the agent’s credentials');
  await confirm(user, 'Cancel agent:fixture');
  expect(await panel.findByText('Cancelled · confirmed')).toBeVisible();
  expect(sent).toContain('GET /v1/agents/agent%3Afixture');
});

it('shows readback but offers no stop or resume commands to a non-owner', async () => {
  const user = userEvent.setup();
  const sent = hub();
  const panel = await openStop(user, 'adult-demo');
  expect(await panel.findByText('AI agents may work now')).toBeVisible();
  expect(panel.queryByRole('button', { name: 'Stop all AI' })).not.toBeInTheDocument();
  expect(panel.queryByRole('combobox', { name: 'Group' })).toBeNull();
  // The Overview on the Spaces desktop reads agents for its own count; the Stop panel must not list
  // them, nor read the automation rules, for someone who is not the owner.
  expect(panel.queryByText('agent:fixture')).not.toBeInTheDocument();
  expect(panel.queryByRole('button', { name: /^Cancel agent/ })).not.toBeInTheDocument();
  expect(sent).not.toContain('GET /v1/automation/rules');
});

const NOT_TAKEN = 'The agents are still running. The box did not take the stop. Try again.';
const puts = (sent: string[]) => sent.filter(call => call === 'PUT /v1/agents/kill-switch').length;

async function pressStopEverything(user: ReturnType<typeof userEvent.setup>, panel: Awaited<ReturnType<typeof openStop>>) {
  const all = await panel.findByRole('button', { name: 'Stop all AI' });
  await waitFor(() => expect(all).toBeEnabled());
  await user.click(all);
  await confirm(user, 'Stop AI agent requests');
  return all;
}

it('says the agents still run when the hub refuses the stop, and pressing again works', async () => {
  const user = userEvent.setup();
  const sent = hub({ refuse: ['write'] });
  const panel = await openStop(user);
  const all = await pressStopEverything(user, panel);
  expect(await panel.findByRole('alert')).toHaveTextContent(`Stop change unconfirmed. ${NOT_TAKEN}`);
  expect(all).toBeEnabled();
  expect(panel.queryByText('AI agents are stopped')).not.toBeInTheDocument();
  expect(puts(sent)).toBe(1); // never sent again by itself
  await user.click(all);
  await confirm(user, 'Stop AI agent requests');
  expect(await panel.findByText('AI agents are stopped')).toBeVisible();
  expect(panel.queryByRole('alert')).not.toBeInTheDocument();
  expect(puts(sent)).toBe(2);
});

it('never says the agents still run when the hub took the stop and only the check could not be read', async () => {
  const user = userEvent.setup();
  hub({ refuse: ['read-after-write'] });
  const panel = await openStop(user);
  await pressStopEverything(user, panel);
  expect(await panel.findByRole('alert')).toHaveTextContent('Stop change unconfirmed. HTTP 429 rate_limited: too many requests');
  expect(panel.queryByText(new RegExp(NOT_TAKEN))).not.toBeInTheDocument();
  expect(await panel.findByText('State unconfirmed')).toBeVisible();
});

it('keeps the message of a failed resume, never the sentence for a stop', async () => {
  const user = userEvent.setup();
  const refuse: Refusal[] = [];
  hub({ refuse });
  const panel = await openStop(user);
  await pressStopEverything(user, panel);
  await panel.findByText('AI agents are stopped');
  refuse.push('write');
  await user.click(panel.getByRole('button', { name: 'Resume AI agents' }));
  await confirm(user, 'Resume AI agents');
  expect(await panel.findByRole('alert')).toHaveTextContent('Stop change unconfirmed. HTTP 429 rate_limited: too many requests');
  expect(panel.queryByText(new RegExp(NOT_TAKEN))).not.toBeInTheDocument();
  expect(await panel.findByText('AI agents are stopped')).toBeVisible();
});

it('cancels the shared identity prompt without resuming AI and reports the confirmed Stop', async () => {
  const user = userEvent.setup();
  const sent = hub({ verifyResume: true });
  const panel = await openStop(user);
  await pressStopEverything(user, panel);
  await panel.findByText('AI agents are stopped');
  expect(puts(sent)).toBe(1);
  expect(sent).not.toContain('POST /v1/auth/step-up/options');

  await user.click(panel.getByRole('button', { name: 'Resume AI agents' }));
  await confirm(user, 'Resume AI agents');
  const verification = await screen.findByRole('dialog', { name: 'Confirm it’s you' });
  const reads = sent.filter(call => call === 'GET /v1/agents/kill-switch').length;
  await user.click(within(verification).getByRole('button', { name: 'Cancel' }));
  const message = 'Resume cancelled. AI agents are still stopped.';
  expect(await panel.findByText(message)).toBeVisible();
  expect(panel.getByText('AI agents are stopped')).toBeVisible();
  await user.click(panel.getByRole('button', { name: 'Close Stop' }));
  const notice = within(await screen.findByRole('complementary', { name: 'Stop status' }));
  expect(notice.getByRole('status')).toHaveTextContent(message);
  expect(sent.filter(call => call === 'GET /v1/agents/kill-switch').length).toBeGreaterThan(reads);
  expect(puts(sent)).toBe(2); // the unverified Resume was refused and never sent again
  expect(sent).not.toContain('POST /v1/auth/step-up');
  expect(passkey.get).not.toHaveBeenCalled();
});

it('uses the same passkey verification on a phone before resuming AI', async () => {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: query === '(max-width: 720px)', addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {},
  }));
  passkey.get.mockResolvedValue({ id: 'fixture-passkey' });
  const user = userEvent.setup();
  hub({ verifyResume: true });
  const panel = await openStop(user);
  await pressStopEverything(user, panel);
  await panel.findByText('AI agents are stopped');
  await user.click(panel.getByRole('button', { name: 'Resume AI agents' }));
  await confirm(user, 'Resume AI agents');
  const verification = await screen.findByRole('dialog', { name: 'Confirm it’s you' });
  await user.click(within(verification).getByRole('button', { name: 'Use a passkey' }));
  expect(await panel.findByText('AI agents may work now')).toBeVisible();
  const resumeAttempts = vi.mocked(fetch).mock.calls.filter(([url, init]) =>
    new URL(String(url)).pathname === '/v1/agents/kill-switch' && init?.method === 'PUT' && JSON.parse(String(init.body)).on === false);
  expect(resumeAttempts.map(([, init]) => new Headers(init?.headers).get('OneMind-Step-Up'))).toEqual([null, 'fixture-resume-grant']);
  expect(passkey.get).toHaveBeenCalledOnce();
  expect(passkey.get).toHaveBeenCalledWith({ challenge: 'fixture' });
});
