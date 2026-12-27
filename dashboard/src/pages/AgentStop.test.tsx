// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';

function mount(token: string) {
  window.sessionStorage.setItem('onemind.token', token);
  return render(<MemoryRouter initialEntries={['/settings/agents']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi(token), knownPrincipal: () => DEMO_TOKENS[token] }}><App mock={false} /></SessionProvider></MemoryRouter>);
}
function response(body: unknown, code = 200) { return new Response(JSON.stringify(body), { status: code, headers: { 'content-type': 'application/json' } }); }
/** `refuse` answers the first writes instead of the hub: a 429 as the guard sends it, or an answer that got lost. */
function gateway({ refuse = [], on = false, verifyResume = false }: { refuse?: Array<'pace' | 'lost' | 'ignored'>; on?: boolean; verifyResume?: boolean } = {}) {
  let state: Record<string, unknown> = { on, changed_by: null, changed_at: null, reason: null };
  const fetch = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    if (path !== '/v1/agents/kill-switch') return response({ error: 'not_found', message: path }, 404);
    if (init?.method === 'PUT') {
      const body = JSON.parse(String(init.body));
      if (verifyResume && body.on === false) return response({
        error: 'unauthenticated', message: 'Confirm it is you', reason: 'step_up_required',
        details: [{ step_up: { op: 'stop.resume', target: 'agents:global', body, required_level: 'L2', password_available: true } }],
      }, 401);
      const how = refuse.shift();
      if (how === 'pace') return new Response(JSON.stringify({ error: 'rate_limited', reason: 'rate', message: 'too many requests', retry_after_s: 1 }), { status: 429, headers: { 'content-type': 'application/json', 'Retry-After': '1' } });
      if (how === 'ignored') return response(state);
      state = { on: body.on, changed_by: { id: 'owner', kind: 'person', role: 'owner' }, changed_at: '2026-11-18T12:00:00Z', reason: body.reason ?? null };
      if (how === 'lost') throw new TypeError('connection lost');
    }
    return response(state);
  });
  vi.stubGlobal('fetch', fetch);
  return fetch;
}
afterEach(() => { vi.unstubAllGlobals(); window.sessionStorage.clear(); });

it('lets the owner stop and resume every agent, with a confirmation and a reason', async () => {
  const fetch = gateway();
  mount('owner-demo');
  const card = await screen.findByRole('article', { name: 'Agent kill switch' });
  expect(await within(card).findByText('Agents running')).toBeInTheDocument();
  const u = userEvent.setup();
  await u.click(within(card).getByRole('button', { name: 'Stop all AI agents' }));
  expect(fetch.mock.calls.filter(([, init]) => init?.method === 'PUT')).toHaveLength(0); // nothing before the confirmation
  await u.type(screen.getByLabelText('Reason (for the audit record)'), 'agent misbehaving');
  await u.click(screen.getByRole('button', { name: 'Stop agents' }));
  expect(await within(card).findByText('All agents stopped')).toBeInTheDocument();
  const put = fetch.mock.calls.find(([, init]) => init?.method === 'PUT')!;
  expect(JSON.parse(String(put[1]!.body))).toEqual({ on: true, reason: 'agent misbehaving' });
  expect(new Headers(put[1]!.headers).get('authorization')).toBe('Bearer owner-demo');
  expect(within(card).getByText(/agent misbehaving/)).toBeInTheDocument();
  await u.click(within(card).getByRole('button', { name: 'Resume AI agents' }));
  await u.click(screen.getByRole('button', { name: 'Resume agents' }));
  await waitFor(() => expect(within(card).getByText('Agents running')).toBeInTheDocument());
});

it('shows the state to a non-owner without offering the switch', async () => {
  gateway();
  mount('adult-demo');
  const card = await screen.findByRole('article', { name: 'Agent kill switch' });
  expect(await within(card).findByText('Agents running')).toBeInTheDocument();
  expect(within(card).queryByRole('button', { name: 'Stop all AI agents' })).not.toBeInTheDocument();
  expect(within(card).getByText('Only the owner can stop or resume agents.')).toBeInTheDocument();
});

const writes = (fetch: ReturnType<typeof gateway>) => fetch.mock.calls.filter(([, init]) => init?.method === 'PUT');
const NOT_TAKEN = 'The agents are still running. The box did not take the stop. Try again.';

it('checks one Resume request after repeated presses and keeps AI stopped if verification is cancelled', async () => {
  const gatewayFetch = gateway({ on: true, verifyResume: true });
  mount('owner-demo');
  const card = within(await screen.findByRole('article', { name: 'Agent kill switch' }));
  const user = userEvent.setup();
  await user.click(await card.findByRole('button', { name: 'Resume AI agents' }));
  const resume = screen.getByRole('button', { name: 'Resume agents' });
  act(() => {
    fireEvent.click(resume);
    fireEvent.click(resume);
  });
  const verification = await screen.findByRole('dialog', { name: 'Confirm it’s you' });
  await user.click(within(verification).getByRole('button', { name: 'Cancel' }));
  expect(await card.findByText('Resume cancelled. AI agents are still stopped.')).toBeVisible();
  expect(card.getByText('All agents stopped')).toBeVisible();
  expect(writes(gatewayFetch)).toHaveLength(1);
});

async function pressStop() {
  const card = await screen.findByRole('article', { name: 'Agent kill switch' });
  const u = userEvent.setup();
  await u.click(await within(card).findByRole('button', { name: 'Stop all AI agents' }));
  const dialog = await screen.findByRole('alertdialog', { name: 'Stop all AI agents?' });
  await u.click(within(dialog).getByRole('button', { name: 'Stop agents' }));
  return { card, u, dialog };
}

it.each(['pace', 'ignored'] as const)('says in the open dialog that a stop did not happen (%s), and pressing again works', async (how) => {
  const fetch = gateway({ refuse: [how] });
  mount('owner-demo');
  const { card, u, dialog } = await pressStop();
  expect(await within(dialog).findByRole('alert')).toHaveTextContent(NOT_TAKEN);
  expect(within(card).getByText('Agents running')).toBeInTheDocument();
  expect(within(card).queryByText('All agents stopped')).not.toBeInTheDocument();
  expect(writes(fetch)).toHaveLength(1); // the page never sends a change again by itself
  const again = within(dialog).getByRole('button', { name: 'Stop agents' });
  expect(again).toBeEnabled();
  await u.click(again);
  expect(await within(card).findByText('All agents stopped')).toBeInTheDocument();
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  expect(screen.queryByText(NOT_TAKEN)).not.toBeInTheDocument();
  expect(writes(fetch)).toHaveLength(2);
});

it('closes the dialog when the box reports the agents stopped although its answer was lost', async () => {
  const fetch = gateway({ refuse: ['lost'] });
  mount('owner-demo');
  const { card } = await pressStop();
  expect(await within(card).findByText('All agents stopped')).toBeInTheDocument();
  await waitFor(() => expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument());
  expect(screen.queryByText(NOT_TAKEN)).not.toBeInTheDocument();
  expect(writes(fetch)).toHaveLength(1);
});

it('keeps the usual message for a failed resume, never the sentence for a stop', async () => {
  gateway({ refuse: ['pace'], on: true });
  mount('owner-demo');
  const card = await screen.findByRole('article', { name: 'Agent kill switch' });
  const u = userEvent.setup();
  await u.click(await within(card).findByRole('button', { name: 'Resume AI agents' }));
  await u.click(screen.getByRole('button', { name: 'Resume agents' }));
  expect(await screen.findByText(/too many requests/)).toBeInTheDocument();
  expect(screen.queryByText(NOT_TAKEN)).not.toBeInTheDocument();
  expect(within(card).getByText('All agents stopped')).toBeInTheDocument();
});
