// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { DEMO_TOKENS } from '../../api/fixtures';
import { MockApi } from '../../api/mock';
import { SessionProvider, useSignedIn } from '../../session';
import { NewSpacePicker } from '../../shell/spaces/SpaceKits';

const notes = { id: 'notes', name: 'Notes', route: '/apps/notes', state: 'records', roles: ['owner', 'adult'], kinds: ['note'] };
const books = {
  app: { in_catalog: false, status: 'not_installed' }, library: [], packs: [], auto_update: { enabled: false },
};
const recordId = '00000000-0000-4000-8000-000000000023';

afterEach(() => vi.unstubAllGlobals());

function SwitchAccount() {
  const { signIn } = useSignedIn();
  return <button onClick={() => void signIn('adult-demo')}>Switch to adult</button>;
}

function mount(route = '/notes', token = 'owner-demo') {
  const fetch = vi.fn(async (input: string, init?: RequestInit) => {
    const url = new URL(input, window.location.origin);
    const owner = new Headers(init?.headers).get('authorization') === 'Bearer owner-demo';
    if (url.pathname === '/v1/builtin-apps') return Response.json([notes]);
    if (url.pathname === '/v1/content') return Response.json(books);
    if (url.pathname === '/v1/sites') return Response.json([]);
    if (url.pathname === '/v1/builtin-apps/notes/records') return Response.json([{
      id: recordId, title: owner ? 'Private study notes' : 'Adult reading list',
      author: owner ? 'owner' : 'alex', kind: 'note', body: 'Reference', shared_roles: [],
      updated_at: '2026-12-10T12:00:00Z',
    }]);
    return Response.json({}, { status: 404 });
  });
  vi.stubGlobal('fetch', fetch);
  window.sessionStorage.setItem('onemind.token', token);
  const openBrowser = vi.fn();
  const install = vi.fn();
  render(<MemoryRouter initialEntries={[route]}>
    <SessionProvider deps={{
      mock: false, knownPrincipal: value => DEMO_TOKENS[value],
      makeApi: value => Object.assign(new MockApi(value), {
        apps: async () => [
          { id: 'firefox', name: 'Firefox', browser: true, web_port: 8080, installed: true },
          { id: 'removed', name: 'Removed Browser', browser: true, web_port: 8080, installed: false },
          { id: 'service', name: 'Web Service', browser: false, web_port: 8080, installed: true },
        ],
        openBrowser,
      }),
    }}>
      <SwitchAccount />
      {route === '/kit-picker' ? <NewSpacePicker access={{ view: 'pro', role: DEMO_TOKENS[token]?.role, builtinIds: ['notes'] }} close={() => undefined} install={install} /> : <App mock={false} />}
    </SessionProvider>
  </MemoryRouter>);
  return { fetch, install, openBrowser };
}

it('offers the owner a Mind & Learning kit containing the Library and Notes tabs', async () => {
  const { install } = mount('/kit-picker');
  const kit = await screen.findByRole('button', { name: /Mind & Learning/ });
  await userEvent.setup().click(kit);
  expect(install).toHaveBeenCalledWith(expect.objectContaining({
    name: 'Mind & Learning', layout: 'main-side',
    slots: [{ tabs: ['library'], active_tab: 0 }, { tabs: ['notes'], active_tab: 0 }],
  }));
});

it('omits the kit for an adult because the offline library requires an owner', async () => {
  mount('/kit-picker', 'adult-demo');
  const picker = await screen.findByRole('dialog', { name: 'New space' });
  expect(within(picker).queryByRole('button', { name: /Mind & Learning/ })).not.toBeInTheDocument();
  expect(within(picker).getByRole('button', { name: 'Blank Start with an empty Space' })).toBeVisible();
});

it('reads the current account’s notes and offers only an installed browser route', async () => {
  const { fetch, openBrowser } = mount();
  const note = await screen.findByRole('link', { name: 'Private study notes' });
  expect(note).toHaveAttribute('href', `/apps/notes/records/${recordId}`);
  const browsers = await screen.findByRole('navigation', { name: 'Installed browsers' });
  expect(within(browsers).getByRole('link', { name: 'Open Firefox' })).toHaveAttribute('href', '/browser/firefox');
  expect(within(browsers).getAllByRole('link')).toHaveLength(1);
  expect(openBrowser).not.toHaveBeenCalled();
  expect(screen.queryByText(/skills progress|learning progress/i)).not.toBeInTheDocument();

  await userEvent.setup().click(screen.getByRole('button', { name: 'Switch to adult' }));
  expect(await screen.findByRole('link', { name: 'Adult reading list' })).toBeVisible();
  expect(screen.queryByRole('link', { name: 'Private study notes' })).not.toBeInTheDocument();
  const tokens = fetch.mock.calls.filter(([input]) => new URL(input, window.location.origin).pathname.endsWith('/notes/records'))
    .map(([, request]) => new Headers(request?.headers).get('authorization'));
  expect(tokens).toContain('Bearer owner-demo');
  expect(tokens).toContain('Bearer adult-demo');
});
