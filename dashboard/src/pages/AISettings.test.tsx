// SPDX-License-Identifier: Apache-2.0
// Settings > AI on a real hub (no knownPrincipal: the role comes from GET /v1/me). The key typed here is a fixture,
// sealed before it leaves the page; the page never shows a stored key, only its last four characters.
import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../test/helpers';

const { sealValues } = vi.hoisted(() => ({ sealValues: vi.fn() }));
vi.mock('@onemind/ui', async (original) => ({ ...await original<typeof import('@onemind/ui')>(), sealValues }));

const VIEW = {
  providers: [{ id: 'anthropic', label: 'Anthropic', default_model: 'claude-opus-5-5' }],
  provider: 'anthropic', model: 'claude-opus-5-5', chat_enabled: false, key_set: true, key_last4: 'wxyz', version: 2,
  updated_at: '2026-12-06T10:00:00Z', pending_action_id: null,
  chat: { state: 'off', message: 'A key is stored. Turn Legacy chat on to use it.' },
  voice: { available: false, engine: null, message: 'No voice engine on this box.' },
  rule: { on: false, policy_id: null, expires_at: null, state: 'off', mode: 'ask',
          text: ['Legacy reads status without asking.', 'Legacy may start an app you already installed without asking.',
                 'Installing, removing, updating, configuring, stopping or anything else is filed as a request you approve.'] },
  data_notice: 'With chat on, your question goes to Anthropic.',
};
const FIXTURE = 'fixture-key-typed-in-test-only';
const SEALED = { alg: 'X25519-AES256GCM', epk: 'synthetic', ct: 'opaque-fixture' };

function hub(view: Record<string, unknown> = VIEW) {
  const sent: { method: string; path: string; body: string; key: string | null }[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url).pathname;
    const method = init?.method ?? 'GET';
    sent.push({ method, path, body: String(init?.body ?? ''), key: new Headers(init?.headers).get('Idempotency-Key') });
    if (path === '/v1/ai' && method === 'GET') return Response.json(view);
    if (path === '/v1/secrets/public-key') return Response.json({ key_id: 'fixture-public-key' });
    if (path === '/v1/ai/test') return Response.json({ ok: true, message: 'Connected: claude-opus-5-5',
      models: [{ id: 'claude-opus-5-5', display_name: 'Claude Opus 5.5' }, { id: 'claude-haiku-5-5', display_name: 'Claude Haiku 5.5' }] });
    if (path === '/v1/ai/settings') return Response.json({ id: 'act_ai', state: 'awaiting_approval' }, { status: 202 });
    if (path === '/v1/ai/rules') return Response.json({ ...VIEW.rule, on: true, state: 'active', mode: 'auto', expires_at: '2027-01-05T00:00:00Z' });
    return Response.json({ error: 'not_found', message: 'No route in test fixture' }, { status: 404 });
  }));
  return sent;
}
afterEach(() => { vi.unstubAllGlobals(); sealValues.mockReset(); });
const T = { timeout: 4000 };

it('tests a sealed key, files the change for approval and never shows the stored key', async () => {
  const sent = hub();
  sealValues.mockResolvedValue(SEALED);
  renderApp({ token: 'owner-demo', mock: false, knownRole: false, route: '/settings/ai' });
  expect(await screen.findByText('wxyz', undefined, T)).toBeVisible();
  expect(screen.getByText('No voice engine on this box.', { exact: false })).toBeVisible();
  const user = userEvent.setup();
  const input = screen.getByLabelText('Replace the API key');
  expect(input).toHaveAttribute('type', 'password');
  await user.type(input, FIXTURE);
  await user.click(screen.getByRole('button', { name: 'Test key' }));
  expect(await screen.findByText('Connected: claude-opus-5-5', undefined, T)).toBeVisible();
  expect(sealValues).toHaveBeenCalledWith({ key_id: 'fixture-public-key' }, '@ai/anthropic', { provider: { api_key: FIXTURE } });
  await user.selectOptions(screen.getByLabelText('Model'), 'claude-haiku-5-5');
  await user.click(screen.getByLabelText('Turn Legacy chat on'));
  await user.click(screen.getByRole('button', { name: 'Save' }));
  expect(await screen.findByRole('link', { name: 'Review in Approvals' }, T)).toHaveAttribute('href', '/approvals?highlight=act_ai');
  const filed = sent.find((s) => s.path === '/v1/ai/settings')!;
  expect(JSON.parse(filed.body)).toEqual({ provider: 'anthropic', model: 'claude-haiku-5-5', chat_enabled: true, expected_version: 2,
    key: 'set', sealed: SEALED });
  expect(filed.key).toBeTruthy();
  expect(sent.every((s) => !s.body.includes(FIXTURE))).toBe(true);
  expect((input as HTMLInputElement).value).toBe('');
});

it('shows the written rule and turns app starts on through the rules route', async () => {
  const sent = hub();
  renderApp({ token: 'owner-demo', mock: false, knownRole: false, route: '/settings/ai' });
  expect(await screen.findByText('Legacy may start an app you already installed without asking.', undefined, T)).toBeVisible();
  expect(screen.getByText('Starting apps: asks you')).toBeVisible();
  await userEvent.setup().click(screen.getByRole('button', { name: 'Let it start apps without asking' }));
  expect(await screen.findByText('The built-in AI may now start apps without asking.', undefined, T)).toBeVisible();
  const put = sent.find((s) => s.path === '/v1/ai/rules')!;
  expect(put.method).toBe('PUT');
  expect(JSON.parse(put.body)).toEqual({ app_start: true });
  expect(put.key).toBeTruthy();
});

it('stays closed to a non-owner and never reads the AI settings', async () => {
  const sent = hub();
  renderApp({ token: 'adult-demo', mock: false, knownRole: false, route: '/settings/ai' });
  expect(await screen.findByText('Only an owner can set up the AI.', undefined, T)).toBeVisible();
  expect(sent.map((s) => s.path)).not.toContain('/v1/ai');
});
