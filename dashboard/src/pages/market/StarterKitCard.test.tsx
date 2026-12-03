// SPDX-License-Identifier: Apache-2.0
// The starter kit card on Market: the layouts are the committed kit file (core/onemind_core/starter_kit.json),
// the apps the gateway lists. Installing is only a reviewed request; layouts save through /v1/me/spaces.
// Read at test time (not imported) so `tsc` in the image and install.sh builds, which copy only dashboard/, ui/
// and sdk/, does not need core/ to resolve the module; the test still checks the committed kit file itself.
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import type { Space, SpacesDocument } from '@onemind/sdk';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';

afterEach(() => vi.unstubAllGlobals());

const kitFile = JSON.parse(readFileSync(join(__dirname, '../../../../core/onemind_core/starter_kit.json'), 'utf8')) as { spaces: Space[] };
const KIT_SPACES = kitFile.spaces;
const base = (id: string): Space => ({ id, name: id, kind: 'panels', layout: 'one', split: 0.6, wallpaper: 'dusk', place_id: null, slots: [] });

function gateway(opts: { apps?: Array<Record<string, unknown>>; spaces?: Space[] } = {}) {
  const doc: SpacesDocument = { version: 1, classic_desktop: false, active_space_id: 'overview', display_pins: {}, spaces: opts.spaces ?? [base('overview')] };
  const calls: Array<{ method: string; path: string; body?: unknown }> = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(String(url), window.location.origin).pathname;
    const method = init?.method ?? 'GET';
    calls.push({ method, path, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (path === '/v1/starter-kit') return Response.json({ version: 1, apps: opts.apps ?? [], spaces: KIT_SPACES });
    if (path === '/v1/me/spaces') {
      if (method === 'PUT') Object.assign(doc, JSON.parse(String(init!.body)));
      return Response.json(doc, { headers: { ETag: '"rev"' } });
    }
    return new Response('{}', { status: 404 });
  }));
  return calls;
}

it('offers the kit apps as reviewed requests and files nothing by itself', async () => {
  const user = userEvent.setup();
  const calls = gateway({ apps: [
    { id: 'memos', name: 'Memos', why: 'Quick notes that stay on your box.', status: 'not_installed', installed: false },
    { id: 'vaultwarden', name: 'Vaultwarden', why: 'Passwords.', status: 'installed', installed: true },
  ] });
  renderApp({ token: 'owner-demo', mock: false, route: '/market' });
  await user.click(await screen.findByRole('button', { name: 'Request install of Memos' }));
  expect(await screen.findByText('Review app request')).toBeInTheDocument();
  expect(within(screen.getByText('Passwords.', { exact: false }).closest('li')!).getByText('Installed')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Request install of Vaultwarden' })).toBeNull();
  expect(calls.filter((c) => c.method !== 'GET')).toEqual([]);
});

it('adds the layouts to the person\'s own Spaces, empty, and only once', async () => {
  const user = userEvent.setup();
  const calls = gateway();
  renderApp({ token: 'owner-demo', mock: false, route: '/market' });
  const add = await screen.findByRole('button', { name: /^Add layouts/ });
  await user.click(add);
  await waitFor(() => expect(calls.filter((c) => c.method === 'PUT')).toHaveLength(1));
  const saved = calls.find((c) => c.method === 'PUT')!.body as SpacesDocument;
  expect(saved.spaces.map((s) => s.id)).toEqual(['overview', ...KIT_SPACES.map((s) => s.id)]);
  expect(await screen.findByText(/^Added /)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: /^Add layouts/ }));
  expect(await screen.findByText('These layouts are already in your Spaces.')).toBeInTheDocument();
  expect(calls.filter((c) => c.method === 'PUT')).toHaveLength(1);
});

it('shows no card when the kit offers nothing on this box', async () => {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => new URL(String(url), window.location.origin).pathname === '/v1/starter-kit'
    ? Response.json({ version: 1, apps: [], spaces: [] }) : new Response('{}', { status: 404 })));
  renderApp({ token: 'owner-demo', mock: false, route: '/market' });
  await screen.findByRole('heading', { name: 'Market' });
  expect(screen.queryByText('Starter kit')).toBeNull();
});
