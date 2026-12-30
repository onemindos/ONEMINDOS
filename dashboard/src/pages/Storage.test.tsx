// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { openScreen } from '../test/helpers';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';
import { withClassicDesktop } from '../test/spacesHub';

const summary = { node_id: 'storage-node', enabled: true, available: true, state: 'healthy', encrypted: true, used_bytes: 42, at: '2026-11-14T12:00:00Z', members: [{ devid: 1, missing: false, size_bytes: 100, allocated_bytes: 55, errors: {} }], reasons: [] };
function response(value: unknown, status = 200) { return new Response(JSON.stringify(value), { status, headers: { 'content-type': 'application/json' } }); }
function mount(override?: (path: string, method: string) => Response | Promise<Response>) {
  const fetch = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    if (override) return override(path, init?.method ?? 'GET');
    return response(path === '/v1/storage' ? summary : [{ id: 'disk-1', path: '/dev/testdisk', model: 'Test disk', serial_tail: '1234', size_bytes: 100, role: 'member', health: { verdict: 'warning', temperature_c: 63, reasons: ['temperature above warning limit'] } }]);
  });
  vi.stubGlobal('fetch', withClassicDesktop(fetch));
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={['/storage']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => DEMO_TOKENS['owner-demo'] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return fetch;
}
afterEach(() => vi.unstubAllGlobals());

it('reaches real storage and SMART data without computing fictional free capacity', async () => {
  const fetch = mount();
  expect(await screen.findByRole('heading', { level: 1, name: 'Storage' })).toBeInTheDocument();
  expect(await screen.findByText('Test disk')).toBeInTheDocument();
  expect(screen.getByText('42 bytes')).toBeInTheDocument();
  expect(screen.getByText('63 °C')).toBeInTheDocument();
  expect(screen.getByText('temperature above warning limit')).toBeInTheDocument();
  expect(screen.queryByText(/45 bytes free/)).not.toBeInTheDocument();
  // The page reads storage; the Offline maps card beside it reads the map packs and sites (OfflineMaps.test.tsx).
  expect(fetch.mock.calls.every(([url]) => /^\/v1\/(storage|map\/packs|sites|me\/spaces)/.test(new URL(String(url)).pathname))).toBe(true);
  await openScreen(userEvent.setup(), 'Activity');
  expect(screen.queryByRole('article', { name: 'Storage and disk health' })).not.toBeInTheDocument();
});

it('shows disabled storage honestly without offering disk-changing controls', async () => {
  mount((path) => path === '/v1/storage' ? response({ node_id: 'node', enabled: false, available: false }) : response({ error: 'stale_precondition', message: 'storage is disabled' }, 409));
  expect(await screen.findByText('Storage is disabled on this hub.')).toBeInTheDocument();
  expect(screen.queryByText(/^healthy$/)).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /format|wipe|claim|remove/i })).not.toBeInTheDocument();
});

it('does not lose general health when the gateway denies owner-only device identities', async () => {
  mount((path) => path === '/v1/storage' ? response(summary) : response({ error: 'permission_denied', message: 'only an owner may do this' }, 403));
  expect(await screen.findByText('42 bytes')).toBeInTheDocument();
  expect(await screen.findByText(/Your account is not allowed to see this/)).toBeInTheDocument();
  expect(screen.queryByText('/dev/testdisk')).not.toBeInTheDocument();
});

it('preserves last data on refresh failure and labels it stale', async () => {
  let reads = 0;
  mount((path) => path === '/v1/storage' ? ++reads === 1 ? response(summary) : response({ error: 'unavailable', message: 'node down' }, 503) : response([]));
  expect(await screen.findByText('42 bytes')).toBeInTheDocument();
  await userEvent.setup().click(screen.getByRole('button', { name: 'Refresh storage' }));
  await waitFor(() => expect(screen.getByText(/previously fetched storage data/)).toBeInTheDocument());
  expect(screen.getByText('42 bytes')).toBeInTheDocument();
});

it('handles malformed status without crashing the page or claiming health', async () => {
  mount((path) => response(path === '/v1/storage' ? {} : []));
  expect(await screen.findByText(/invalid storage status/)).toBeInTheDocument();
  expect(screen.getByRole('heading', { level: 1, name: 'Storage' })).toBeInTheDocument();
  expect(within(screen.getByRole('main')).queryByText(/^healthy$/)).not.toBeInTheDocument();
});

it('separates outbound sharing, inbound mounts and independent backups', async () => {
  const fetch = mount();
  const sharing = await screen.findByRole('article', { name: 'Share folders from this box' });
  expect(within(sharing).getByRole('link', { name: 'Manage SMB shares and revoke access' })).toHaveAttribute('href', '/file-sharing');
  expect(within(sharing).getByText(/NFS exports.*unavailable/)).toBeVisible();
  expect(screen.getByRole('article', { name: 'Network locations' })).toBeVisible();
  const backups = screen.getByRole('article', { name: 'Independent backups' });
  expect(within(backups).getByRole('link', { name: 'Open backup and restore status' })).toHaveAttribute('href', '/backups');
  expect(fetch.mock.calls.some(([url]) => /\/shares\/|\/backups\//.test(new URL(String(url)).pathname))).toBe(false);
});

it('opens existing SMB controls and revokes only the confirmed share', async () => {
  const stopped: string[] = [];
  const share = { id: 'shr_fixture', name: 'owner', person_id: 'owner', kind: 'home', state: 'active' };
  mount((path, method) => {
    if (method === 'POST') {
      stopped.push(path);
      return path === '/v1/shares/smb/shr_fixture/stop'
        ? response({ removed: true, id: share.id }) : response({}, 404);
    }
    if (path === '/v1/storage') return response(summary);
    if (path === '/v1/shares/smb') return response({
      service: { available: true }, people: [], shares: stopped.length === 0 ? [share] : [],
    });
    return response([]);
  });
  const user = userEvent.setup();
  const link = await screen.findByRole('link', { name: 'Manage SMB shares and revoke access' });
  link.focus();
  await user.keyboard('{Enter}');
  await user.click(await screen.findByRole('button', { name: 'Stop sharing owner' }));
  expect(stopped).toEqual([]);
  await user.click(screen.getByRole('button', { name: 'Confirm stop sharing owner' }));
  expect(await screen.findByText('Nothing is shared.')).toBeVisible();
  expect(stopped).toEqual(['/v1/shares/smb/shr_fixture/stop']);
});

it('uses filesystem-reported capacity and exposes a degraded mirror awaiting checksum recovery', async () => {
  mount((path) => path === '/v1/storage' ? response({
    ...summary, state: 'degraded', available_bytes: 17, needs_scrub: true,
    profiles: [{ kind: 'Data', profile: 'raid1' }],
    members: [{ ...summary.members[0], missing: true }],
  }) : response([]));
  const health = await screen.findByRole('article', { name: 'Storage health' });
  expect(within(health).getByText('17 bytes')).toBeVisible();
  expect(within(health).getByText('degraded')).toBeVisible();
  expect(within(health).getByText('Data: raid1')).toBeVisible();
  expect(within(health).getByText(/checksum scrub is required/)).toBeVisible();
  expect(within(health).getByText(/Member 1 · missing/)).toBeVisible();
});

it('withdraws disk identities when a refresh is denied', async () => {
  let devicesReads = 0;
  mount((path) => {
    if (path === '/v1/storage') return response(summary);
    if (path !== '/v1/storage/devices') return response([]);
    return ++devicesReads === 1 ? response([{ model: 'Private disk', path: '/dev/private' }])
      : response({ error: 'permission_denied', message: 'only an owner may do this' }, 403);
  });
  expect(await screen.findByText('Private disk')).toBeVisible();
  await userEvent.setup().click(screen.getByRole('button', { name: 'Refresh storage' }));
  await waitFor(() => expect(screen.queryByText('Private disk')).not.toBeInTheDocument());
  expect(screen.getAllByText(/Your account is not allowed to see this/).length).toBeGreaterThan(0);
  expect(screen.getByText('42 bytes')).toBeVisible();
});

it('keeps each refused storage snapshot and disk controls withdrawn until that read succeeds', async () => {
  let phase = 0;
  const denied = () => response({ error: 'permission_denied', message: 'owner only' }, 403);
  const offline = () => response({ error: 'unavailable', message: 'storage temporarily down' }, 503);
  mount((path) => {
    if (path === '/v1/storage') {
      if (phase === 1) return denied();
      if (phase === 2) return offline();
      return response(phase === 0 ? summary : { ...summary, at: '2026-11-15T12:00:00Z' });
    }
    if (path !== '/v1/storage/devices') return response([]);
    if (phase === 1) return denied();
    if (phase === 2 || phase === 3) return offline();
    return response([{ model: phase === 0 ? 'Old disk fixture' : 'New disk fixture', path: '/dev/fixture', role: 'unused' }]);
  });
  const user = userEvent.setup();
  const refresh = await screen.findByRole('button', { name: 'Refresh storage' });
  expect(await screen.findByText('Old disk fixture')).toBeVisible();
  expect(screen.getByText(summary.at)).toBeVisible();
  expect(screen.getByLabelText('The blank disk')).toBeVisible();
  phase = 1;
  await user.click(refresh);
  await waitFor(() => expect(screen.queryByText(summary.at)).not.toBeInTheDocument());
  expect(screen.queryByText('Old disk fixture')).not.toBeInTheDocument();
  expect(screen.queryByLabelText('The blank disk')).not.toBeInTheDocument();

  phase = 2;
  await act(async () => { fireEvent.click(refresh); });
  expect(screen.queryByText(summary.at)).not.toBeInTheDocument();
  expect(screen.queryByText('Old disk fixture')).not.toBeInTheDocument();
  expect(screen.queryByLabelText('The blank disk')).not.toBeInTheDocument();
  expect(screen.queryByText(/previously fetched storage data/)).not.toBeInTheDocument();

  phase = 3;
  await user.click(refresh);
  expect(await screen.findByText('2026-11-15T12:00:00Z')).toBeVisible();
  expect(screen.queryByLabelText('The blank disk')).not.toBeInTheDocument();

  phase = 4;
  await user.click(refresh);
  expect(await screen.findByText('New disk fixture')).toBeVisible();
  expect(screen.getByLabelText('The blank disk')).toHaveValue('');
  expect(screen.queryByText('Old disk fixture')).not.toBeInTheDocument();
});

it('marks previous storage readings during loss and clears the warning after recovery', async () => {
  let reads = 0;
  mount((path) => {
    if (path !== '/v1/storage') return response([]);
    reads++;
    if (reads === 2) return response({ error: 'unavailable', message: 'node down' }, 503);
    return response({ ...summary, available_bytes: reads === 1 ? 17 : 12 });
  });
  expect(await screen.findByText('17 bytes')).toBeVisible();
  const user = userEvent.setup();
  const refresh = screen.getByRole('button', { name: 'Refresh storage' });
  await user.click(refresh);
  expect(await screen.findByText(/previously fetched storage data/)).toBeVisible();
  expect(screen.getByText('17 bytes')).toBeVisible();
  await user.click(refresh);
  expect(await screen.findByText('12 bytes')).toBeVisible();
  expect(screen.queryByText(/previously fetched storage data/)).not.toBeInTheDocument();
});

it('does not let an older success erase a newer refresh failure', async () => {
  let reads = 0;
  let finishOlder!: (value: Response) => void;
  const older = new Promise<Response>((resolve) => { finishOlder = resolve; });
  mount((path) => {
    if (path !== '/v1/storage') return response([]);
    reads++;
    return reads === 1 ? response(summary) : reads === 2 ? older : response({ error: 'unavailable', message: 'newer failure' }, 503);
  });
  expect(await screen.findByText('42 bytes')).toBeInTheDocument();
  const u = userEvent.setup();
  await u.click(screen.getByRole('button', { name: 'Refresh storage' }));
  await u.click(screen.getByRole('button', { name: 'Refresh storage' }));
  expect(await screen.findByText(/previously fetched storage data/)).toBeInTheDocument();
  await act(async () => { finishOlder(response({ ...summary, used_bytes: 99 })); });
  expect(screen.getByText(/previously fetched storage data/)).toBeInTheDocument();
  expect(screen.getByText('42 bytes')).toBeInTheDocument();
  expect(screen.queryByText('99 bytes')).not.toBeInTheDocument();
});
