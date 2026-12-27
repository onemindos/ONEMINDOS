// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';
import { withClassicDesktop } from '../test/spacesHub';

const token = 'owner-demo';
function mount() {
  window.sessionStorage.setItem('onemind.token', token);
  return render(<MemoryRouter initialEntries={['/search']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi(token), knownPrincipal: () => DEMO_TOKENS[token] }}><App mock={false} /></SessionProvider></MemoryRouter>);
}
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
function gateway(answer: (url: URL) => Response) {
  const fetch = vi.fn(async (url: string | URL | Request) => {
    const u = new URL(String(url));
    return u.pathname === '/v1/search' ? answer(u) : json({ error: 'not_found', message: u.pathname }, 404);
  });
  vi.stubGlobal('fetch', withClassicDesktop(fetch));
  return fetch;
}
afterEach(() => vi.unstubAllGlobals());

it('searches the hub, groups the hits by kind and links them inside the app', async () => {
  const fetch = gateway(() => json([
    { provider: 'files', app_id: 'files', type: 'file', id: 'f1', title: 'Tax 2025.pdf', subtitle: 'Documents', link: 'onemind://app/files/open?root=home%3Aowner&path=%2FTax%202025.pdf' },
    { provider: 'settings', app_id: 'settings', type: 'setting', id: 's1', title: 'Backups', subtitle: null, link: 'onemind://app/settings/backups' },
  ]));
  mount();
  const u = userEvent.setup();
  await u.type(await screen.findByRole('searchbox', { name: 'What are you looking for?' }), 'tax');
  await u.click(screen.getByRole('button', { name: 'Search' }));
  expect(await screen.findByRole('link', { name: 'Tax 2025.pdf' })).toHaveAttribute('href', '/files?root=home%3Aowner&path=%2FTax+2025.pdf');
  expect(screen.getByRole('heading', { name: 'Files' })).toBeInTheDocument();
  expect(screen.getByRole('heading', { name: 'Settings' })).toBeInTheDocument();
  // Inside the Search window: the dock has its own Backups place.
  expect(within(screen.getByRole('region', { name: 'Search' })).getByRole('link', { name: 'Backups' })).toHaveAttribute('href', '/apps/settings/backups');
  expect(screen.getByText(/2 results for "tax"/)).toBeInTheDocument();
  const call = fetch.mock.calls.map(([url]) => new URL(String(url))).find((x) => x.pathname === '/v1/search')!;
  expect(call.searchParams.get('q')).toBe('tax');
  // A search is one read; nothing else is sent (the shell's own read of the desktop choice aside).
  expect(fetch.mock.calls.filter(([url]) => new URL(String(url)).pathname !== '/v1/me/spaces')).toHaveLength(1);
});

it('says plainly when nothing matches', async () => {
  gateway(() => json([]));
  mount();
  const u = userEvent.setup();
  await u.type(await screen.findByRole('searchbox'), 'zzz');
  await u.click(screen.getByRole('button', { name: 'Search' }));
  expect(await screen.findByText('Nothing found for "zzz"')).toBeInTheDocument();
});

it('explains a search index that is not ready (503) without a stack trace', async () => {
  gateway(() => json({ error: 'unavailable', message: 'index busy' }, 503));
  mount();
  const u = userEvent.setup();
  await u.type(await screen.findByRole('searchbox'), 'tax');
  await u.click(screen.getByRole('button', { name: 'Search' }));
  expect(await screen.findByRole('alert')).toHaveTextContent(/Search is not ready yet/);
});

it('opens the exact returned file in Files after checking the signed-in account can read it', async () => {
  const calls: URL[] = [];
  vi.stubGlobal('fetch', withClassicDesktop(vi.fn(async (input: string) => {
    const url = new URL(input);
    calls.push(url);
    switch (url.pathname) {
      case '/v1/search': return json([{ provider: 'files', app_id: 'files', type: 'file', id: 'f1', title: 'Plan + budget.txt',
        link: 'onemind://app/files/open?root=shared&path=%2FDocs%2FPlan%20%2B%20budget.txt' }]);
      case '/v1/files/roots': return json([{ root: 'shared', kind: 'shared', name: 'Shared', path: '/', access: 'r',
        writable: false, used_bytes: 30, quota_bytes: null, free_bytes: null }]);
      case '/v1/files/stat': return json({ root: 'shared', path: '/Docs/Plan + budget.txt', name: 'Plan + budget.txt',
        type: 'file', size: 30, mtime: '2026-11-20T10:00:00Z' });
      case '/v1/files/list': return json([]);
      case '/v1/files/preview': return json({ kind: 'text', mime: 'text/plain', size: 30, inline_safe: true,
        text: { excerpt: 'Actual linked preview', truncated: false } });
      default: return json({ error: 'not_found', message: 'No fixture for this route' }, 404);
    }
  })));
  mount();
  const user = userEvent.setup();
  await user.type(await screen.findByRole('searchbox'), 'plan{Enter}');
  await user.click(await screen.findByRole('link', { name: 'Plan + budget.txt' }));
  expect(await screen.findByText('Actual linked preview')).toBeVisible();
  expect(calls.find(url => url.pathname === '/v1/files/preview')?.searchParams.get('path')).toBe('/Docs/Plan + budget.txt');
  expect(calls.find(url => url.pathname === '/v1/files/stat')?.searchParams.get('root')).toBe('shared');
  expect(calls.find(url => url.pathname === '/v1/files/list')?.searchParams.get('path')).toBe('/Docs');
});

it('offers Show links on every hit, opening that item in the Links screen', async () => {
  gateway(() => json([{ provider: 'builtin_notes', app_id: 'notes', type: 'note', id: 'n1', title: 'Garage shelf', subtitle: null, link: 'onemind://app/notes/records/n1' }]));
  mount();
  const u = userEvent.setup();
  await u.type(await screen.findByRole('searchbox', { name: 'What are you looking for?' }), 'garage');
  await u.click(screen.getByRole('button', { name: 'Search' }));
  expect(await screen.findByRole('link', { name: 'Show links for Garage shelf' })).toHaveAttribute('href', '/graph?item=builtin_notes%3An1');
});
