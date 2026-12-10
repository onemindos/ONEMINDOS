// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';

// Answers shaped like core/onemind_core/routers/offline_packs.py (GET /v1/packs and /v1/packs/{folder}).
const pack = { folder: 'survival-books-2026.12.07', state: 'signed', message: 'Signed by a trusted key and every size matches; check every file to finish.',
  id: 'survival-books', kind: 'knowledge', title: 'Survival books', version: '2026.12.07', built_at: '2026-12-07T00:00:00Z', arch: 'any',
  total_bytes: 764000000, file_count: 3, key_sha256: 'a'.repeat(64), files: null };
const list = { dir: '/data/onemind/packs', dir_exists: true, trusted_keys: 1, arch: 'amd64', packs: [pack], message: null };
function response(value: unknown, status = 200) { return new Response(JSON.stringify(value), { status, headers: { 'content-type': 'application/json' } }); }
function mount(packs: () => Response, check?: () => Response) {
  const gets: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string | URL | Request) => {
    const path = new URL(String(url)).pathname;
    if (path.startsWith('/v1/packs')) gets.push(path);
    if (path === '/v1/packs') return packs();
    if (path.startsWith('/v1/packs/') && check) return check();
    return response(path === '/v1/storage' ? { node_id: 'n', enabled: true, available: true, state: 'healthy', members: [], reasons: [] } : []);
  }));
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={['/storage']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => DEMO_TOKENS['owner-demo'] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return gets;
}
async function open() { await userEvent.setup().click(await screen.findByRole('button', { name: 'Show offline packs' })); }
afterEach(() => vi.unstubAllGlobals());

it('lists the packs on the box with their state, and the full check verifies every file', async () => {
  const gets = mount(() => response(list), () => response({ ...pack, state: 'verified', message: 'Signed by a trusted key, and every file matches.', files: [] }));
  expect(gets).toEqual([]); // nothing is read until the owner opens the card
  await open();
  expect(await screen.findByText('Survival books')).toBeInTheDocument();
  expect(screen.getByText(/Signed, files not fully checked/)).toBeInTheDocument();
  expect(screen.getByText(/Pack-signing keys this OS trusts: 1/)).toBeInTheDocument();
  await userEvent.setup().click(screen.getByRole('button', { name: 'Check every file' }));
  expect(await screen.findByText(/Verified: Signed by a trusted key, and every file matches/)).toBeInTheDocument();
  expect(gets).toContain('/v1/packs/survival-books-2026.12.07');
});

it('says honestly that no pack can be trusted before the key ceremony, and offers no check', async () => {
  mount(() => response({ ...list, trusted_keys: 0, message: 'This OS has no pack-signing key yet (it comes with the release key ceremony), so no pack can be trusted.',
    packs: [{ folder: 'books', state: 'untrusted', message: 'This OS has no pack-signing key yet, so the pack cannot be checked.' }] }));
  await open();
  expect(await screen.findByText(/no pack-signing key yet \(it comes with the release key ceremony\)/)).toBeInTheDocument();
  expect(screen.getByText(/Cannot be checked yet/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Check every file' })).not.toBeInTheDocument();
});

it('shows the empty state when no packs folder exists', async () => {
  mount(() => response({ ...list, dir_exists: false, packs: [], message: 'No offline packs on this box yet: the packs folder has not been made.' }));
  await open();
  expect(await screen.findByText(/No offline packs on this box yet/)).toBeInTheDocument();
});

it('refuses a malformed answer instead of showing packs', async () => {
  mount(() => response({ packs: 'all good' }));
  await open();
  await waitFor(() => expect(screen.getByText(/invalid offline packs answer/)).toBeInTheDocument());
  expect(screen.queryByRole('button', { name: 'Check every file' })).not.toBeInTheDocument();
});
