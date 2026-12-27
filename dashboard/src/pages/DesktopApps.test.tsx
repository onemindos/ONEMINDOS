// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';
import { withClassicDesktop } from '../test/spacesHub';

const OBS = 'md.obsidian.Obsidian';
const icon = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNocFD4DwAEBAHg8uuA+QAAAABJRU5ErkJggg==';
const sandbox = ['no files of the box except one folder of its own', 'no home folder', 'no way back out to the box'];
const off = { service: { available: false, reason: 'flatpak_unavailable', message: 'This box cannot run desktop apps yet: no host.', remote: 'flathub', sandbox }, installed: [], stream: { app_id: 'desktop-apps', installed: false } };
const on = { ...off, service: { available: true, reason: null, message: null, remote: 'flathub', sandbox, trusted_sources: ['flathub'] } };
const untrusted = { ...on, service: { ...on.service, trusted_sources: [] } };
const withApp = { ...on, installed: [{ app_id: OBS, name: 'Obsidian', version: '1.8.9', installed: true, update_available: true, folder: `/data/onemind/desktop-apps/${OBS}/files` }] };
const found = { results: [{ app_id: OBS, name: 'Obsidian', summary: 'Knowledge base', version: '1.8.9', installed: false, icon_png: icon }] };
function response(value: unknown, code = 200) { return new Response(JSON.stringify(value), { status: code, headers: { 'content-type': 'application/json' } }); }

function mount(route: (method: string, path: string, query: string, body: unknown) => Response, token = 'owner-demo') {
  const fetch = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const u = new URL(String(url));
    return route(init?.method ?? 'GET', u.pathname, u.search, init?.body ? JSON.parse(String(init.body)) : undefined);
  });
  vi.stubGlobal('fetch', withClassicDesktop(fetch));
  window.sessionStorage.setItem('onemind.token', token);
  render(<MemoryRouter initialEntries={['/desktop-apps']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi(token), knownPrincipal: () => DEMO_TOKENS[token] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return fetch;
}
afterEach(() => vi.unstubAllGlobals());

it('says it is not available yet and offers nothing to press', async () => {
  mount(() => response(off));
  expect(await screen.findByRole('heading', { level: 1, name: 'Desktop apps' })).toBeInTheDocument();
  expect(await screen.findByRole('note')).toHaveTextContent('not available yet: This box cannot run desktop apps yet: no host.');
  expect(screen.queryByLabelText('Search Flathub')).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /^Ask to / })).not.toBeInTheDocument();
});

it('searches Flathub and files an install request for the owner to approve', async () => {
  const sent: unknown[] = [];
  const asked: string[] = [];
  mount((method, path, query, body) => {
    if (method === 'POST' && path === '/v1/actions') { sent.push(body); return response({ id: 'act-4', state: 'awaiting_approval' }, 201); }
    if (path === '/v1/desktop-apps/search') { asked.push(query); return response(found); }
    return response(on);
  });
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('Search Flathub'), 'obsidian');
  await user.click(screen.getByRole('button', { name: 'Search' }));
  expect(await screen.findByText(/md\.obsidian\.Obsidian · 1\.8\.9 · Knowledge base/)).toBeInTheDocument();
  expect(screen.getByRole('list', { name: 'Search results' }).querySelector('img')).toHaveAttribute('src', `data:image/png;base64,${icon}`);
  expect(asked).toEqual(['?q=obsidian']);
  await user.click(screen.getByRole('button', { name: 'Ask to install Obsidian' }));
  expect(await screen.findByText(/Request act-4 to install md\.obsidian\.Obsidian is waiting for an owner/)).toBeInTheDocument();
  expect(sent).toEqual([expect.objectContaining({ type: 'app.install', params: { kind: 'desktop', app_id: OBS } })]);
  expect(screen.getByRole('link', { name: 'Open request in Approvals' })).toHaveAttribute('href', '/approvals?highlight=act-4');
});

it('asks to trust Flathub once before anything can be installed from it', async () => {
  const sent: unknown[] = [];
  mount((method, path, _query, body) => {
    if (method === 'POST' && path === '/v1/actions') { sent.push(body); return response({ id: 'act-trust', state: 'awaiting_approval' }, 201); }
    return response(untrusted);
  });
  const user = userEvent.setup();
  expect(await screen.findByText(/Flathub is not a trusted source on this box yet/)).toBeInTheDocument();
  expect(screen.queryByLabelText('Search Flathub')).not.toBeInTheDocument();
  expect(screen.queryByLabelText('Flatpak app ID')).not.toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Ask to trust Flathub' }));
  expect(await screen.findByText(/Request act-trust to trust Flathub is waiting for an owner/)).toBeInTheDocument();
  expect(sent).toEqual([expect.objectContaining({ type: 'desktop.source.trust', params: { source: 'flathub' } })]);
});

it('requests an install by app ID once Flathub is trusted', async () => {
  const sent: unknown[] = [];
  mount((method, path, _query, body) => {
    if (method === 'POST' && path === '/v1/actions') { sent.push(body); return response({ id: 'act-first', state: 'awaiting_approval' }, 201); }
    return response(on);
  });
  const user = userEvent.setup();
  const id = await screen.findByLabelText('Flatpak app ID');
  expect(id).toHaveAccessibleDescription(/Flathub is a trusted source on this box/);
  await user.type(id, ` ${OBS} `);
  await user.click(screen.getByRole('button', { name: 'Request install' }));
  expect(await screen.findByText(/Request act-first .* is waiting for an owner/)).toBeInTheDocument();
  expect(sent).toEqual([expect.objectContaining({ type: 'app.install', params: { kind: 'desktop', app_id: OBS } })]);
});

it('names Hermes Desktop honestly with the path that works today', async () => {
  const notNative = [{ name: 'Hermes Desktop', upstream: 'https://github.com/NousResearch/hermes-agent', checked: '2026-12-06', native_linux: false,
    why: 'Nous Research publishes no Linux download of Hermes Desktop yet.', alternative_app: 'hermes-agent', alternative_name: 'Hermes Agent',
    alternative: 'Install Hermes Agent from the Market.', alternative_installed: false }];
  mount(() => response({ ...on, not_native: notNative }));
  const list = await screen.findByRole('list', { name: 'Not available as native apps' });
  expect(list).toHaveTextContent('Hermes Desktop: Nous Research publishes no Linux download of Hermes Desktop yet.');
  expect(screen.getByRole('link', { name: 'See Hermes Agent in the Market' })).toHaveAttribute('href', '/market/hermes-agent');
  expect(screen.queryByRole('button', { name: /install Hermes Desktop/i })).not.toBeInTheDocument();
});

it('lists installed apps with their folder and requests updates, removals and launches', async () => {
  const sent: string[] = [];
  mount((method, path, _q, body) => {
    if (method === 'POST' && path === '/v1/actions') { sent.push((body as { type: string }).type); return response({ id: 'act-5', state: 'awaiting_approval' }, 201); }
    if (method === 'POST' && path === `/v1/desktop-apps/${OBS}/launch`) { sent.push(`launch${_q}`); return response({ id: 'act-6', state: 'awaiting_approval' }, 202); }
    return response(withApp);
  });
  const user = userEvent.setup();
  expect(await screen.findByText(`/data/onemind/desktop-apps/${OBS}/files`)).toBeInTheDocument();
  expect(screen.getByText(/update waiting/)).toBeInTheDocument();
  expect(screen.getByRole('note')).toHaveTextContent('one folder of its own; no home folder');
  await user.click(screen.getByRole('button', { name: 'Ask to update Obsidian' }));
  await screen.findByText(/to update .* is waiting/);
  await user.click(screen.getByRole('button', { name: 'Ask to remove Obsidian' }));
  await screen.findByText(/to remove .* is waiting/);
  expect(screen.queryByRole('button', { name: /in the browser stream/ })).not.toBeInTheDocument();   // no stream app installed
  await user.click(screen.getByRole('button', { name: 'Ask to open Obsidian on the box screen' }));
  expect(await screen.findByText(/Request act-6 to open md\.obsidian\.Obsidian on the box screen is waiting for an owner/)).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Open request in Approvals' })).toHaveAttribute('href', '/approvals?highlight=act-6');
  expect(sent).toEqual(['desktop.app.update', 'desktop.app.remove', 'launch?where=screen']);
});

it('shows a refusal from the box instead of failing silently', async () => {
  mount((method, path) => method === 'POST' && path === '/v1/actions'
    ? response({ error: 'policy_refused', reason: 'already_installed', message: `${OBS} is already installed.` }, 409) : response(withApp));
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Ask to remove Obsidian' }));
  expect(await screen.findByText(/Could not ask to remove: .*already installed/)).toBeInTheDocument();
});

it('suggests Flathub-checked browsers with their publisher and files an install request for one', async () => {
  const sent: unknown[] = [];
  const curated = [
    { app_id: 'com.brave.Browser', name: 'Brave', category: 'browser', licence: 'MPL-2.0', verified_by: 'Brave Software', risk: 'green', note: 'Verified on Flathub by its publisher.', installed: false },
    { app_id: 'org.chromium.Chromium', name: 'Chromium', category: 'browser', licence: 'BSD-3-Clause and others', verified_by: null, risk: 'amber', note: 'Community build, not verified on Flathub.', installed: true },
  ];
  mount((method, path, _query, body) => {
    if (method === 'POST' && path === '/v1/actions') { sent.push(body); return response({ id: 'act-9', state: 'awaiting_approval' }, 201); }
    return response({ ...on, curated });
  });
  const list = await screen.findByRole('list', { name: 'Suggested browsers' });
  expect(list).toHaveTextContent('Verified by Brave Software');
  expect(list).toHaveTextContent('Community build, not verified on Flathub. · installed');
  expect(screen.queryByRole('button', { name: 'Ask to install Chromium' })).not.toBeInTheDocument();
  await userEvent.setup().click(screen.getByRole('button', { name: 'Ask to install Brave' }));
  expect(await screen.findByText(/Request act-9 to install com\.brave\.Browser is waiting for an owner/)).toBeInTheDocument();
  expect(sent).toEqual([expect.objectContaining({ type: 'app.install', params: { kind: 'desktop', app_id: 'com.brave.Browser' } })]);
});
