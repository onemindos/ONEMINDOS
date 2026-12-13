// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from 'node:fs';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { ToastProvider } from '@onemind/ui';
import { Legacy } from './Legacy';

const auth = vi.hoisted(() => ({ role: 'owner' }));
vi.mock('../shell/Shell', () => ({ useShell: () => auth }));
vi.mock('../session', () => ({
  useSignedIn: () => ({ token: 'fixture', principal: { role: auth.role }, mock: false, signOut: vi.fn() }),
  useSession: () => ({ signOut: vi.fn() }),
}));

function show({ state = 'on_box', denied = false, role = 'owner' } = {}) {
  auth.role = role;
  const fetch = vi.fn(async (input: string) => {
    const path = new URL(input).pathname;
    if (path === '/v1/ai') return Response.json({
      chat: { state, message: state === 'on_box' ? 'Legacy answers with the on-box model.' : 'Legacy answers with Anthropic (claude-sonnet). It needs the internet.' },
    });
    if (path === '/v1/agents/discovered') return denied ? Response.json({ error: 'permission_denied' }, { status: 403 })
      : Response.json({ connection: 'live', agents: [
        { id: 'agent:planner', state: 'joined', trust: 'verified', scopes: [], last_seen: '2026-12-01T00:00:00Z' },
        { id: 'agent:waiting', state: 'asks_to_join', trust: 'claimed', scopes: [], last_seen: '2026-12-01T00:00:00Z' },
      ] });
    if (path === '/v1/agents/lobby') return Response.json({ enabled: true, open: true, candidates: [] });
    return Response.json([]);
  });
  vi.stubGlobal('fetch', fetch);
  render(<MemoryRouter><ToastProvider><Legacy /></ToastProvider></MemoryRouter>);
  return fetch;
}

afterEach(() => vi.unstubAllGlobals());

it('reports the on-box model and opens the full roster without discarding the chat draft', async () => {
  const user = userEvent.setup();
  show();
  const context = within(screen.getByRole('complementary', { name: 'Chat context' }));
  expect(await context.findByText('On-box model')).toBeVisible();
  expect(await context.findByText('planner')).toBeVisible();
  expect(context.queryByText('waiting')).not.toBeInTheDocument();
  await user.type(screen.getByRole('textbox', { name: 'Message Legacy' }), 'What needs me?');
  await user.click(context.getByRole('button', { name: 'Open Agents tab' }));
  const agents = screen.getByRole('tab', { name: 'Agents' });
  expect(agents).toHaveAttribute('aria-selected', 'true');
  expect(agents).toHaveFocus();
  expect(await screen.findByText('waiting')).toBeVisible();
  await user.click(screen.getByRole('tab', { name: 'Chat' }));
  expect(screen.getByRole('textbox', { name: 'Message Legacy' })).toHaveValue('What needs me?');
});

it('shows the gateway’s remote provider description and a denied discovery state', async () => {
  show({ state: 'ready', denied: true });
  expect(await screen.findByText('Remote provider')).toBeVisible();
  expect(screen.getByText(/Anthropic \(claude-sonnet\)/)).toHaveTextContent('It needs the internet.');
  expect(await screen.findByText('Agent discovery is unavailable.')).toBeVisible();
  expect(screen.queryByText('planner')).not.toBeInTheDocument();
});

it('keeps owner-only reads and the roster out of an adult session', async () => {
  const fetch = show({ role: 'adult' });
  expect(screen.getByRole('textbox', { name: 'Message Legacy' })).toBeVisible();
  expect(screen.queryByRole('complementary', { name: 'Chat context' })).not.toBeInTheDocument();
  await userEvent.setup().click(screen.getByRole('tab', { name: 'Agents' }));
  expect(screen.getByText('The hub owner manages agents on a connected hub.')).toBeVisible();
  expect(fetch.mock.calls.map(([url]) => new URL(url).pathname)).not.toContain('/v1/agents/discovered');
  expect(fetch.mock.calls.map(([url]) => new URL(url).pathname)).not.toContain('/v1/ai');
});

it('keeps the composer before the context in a narrow window and adds columns by window width', () => {
  show();
  const composer = screen.getByRole('textbox', { name: 'Message Legacy' });
  const context = screen.getByRole('complementary', { name: 'Chat context' });
  expect(composer.compareDocumentPosition(context) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  const layout = readFileSync('src/pages/legacy/legacyChat.css', 'utf8');
  expect(layout).toMatch(/@container legacy \(min-width: 44rem\)\s*{[^}]+grid-template-columns/);
});
