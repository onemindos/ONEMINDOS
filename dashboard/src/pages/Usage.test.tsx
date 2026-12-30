// SPDX-License-Identifier: Apache-2.0
import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import type { components } from '@onemind/sdk';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider, useSession } from '../session';
import { seriousViolations } from '../test/helpers';
import { withClassicDesktop } from '../test/spacesHub';

const busy: components['schemas']['UsageNode'] = { node_id: 'n1', hostname: 'beelink', status: 'online', stale: false, last_seen: '2026-11-20T10:00:00Z', age_s: 3, cpu_pct: 42, load1: 0.7,
  mem_used_mb: 2048, mem_total_mb: 8192, disk_used_gb: 40, disk_total_gb: 100, temp_c: 55, cpu_source: 'heartbeat' };
const staleNode: components['schemas']['UsageNode'] = { node_id: 'n2', hostname: 'pi5', status: 'stale', stale: true, last_seen: '2026-11-20T09:59:18Z', age_s: 45, cpu_pct: null,
  mem_used_mb: 1024, mem_total_mb: 4096, disk_used_gb: null, disk_total_gb: null, temp_c: null, cpu_source: 'heartbeat' };
const live = {
  at: '2026-11-20T10:00:03Z',
  nodes: [busy, staleNode],
  apps: { source: 'kubernetes', sampled_at: '2026-11-20T10:00:00Z', stale: false, items: [
    { app_id: 'kuma', name: 'Uptime Kuma', cpu_millicores: 300, mem_mib: 130, disk_mib: 3000 },
    { app_id: 'whoami', name: 'Whoami', cpu_millicores: 5, mem_mib: null, disk_mib: null },
  ] },
};
function response(value: unknown, code = 200) { return new Response(JSON.stringify(value), { status: code, headers: { 'content-type': 'application/json' } }); }

function delayedResponse() {
  let resolve!: (result: Response) => void;
  const promise = new Promise<Response>(done => { resolve = done; });
  return { promise, resolve };
}

function SignInAsAdult() {
  const { signIn } = useSession();
  return <button onClick={() => void signIn('adult-demo')}>Test: sign in as adult</button>;
}

function mount(route: (path: string) => Response | Promise<Response>, mock = false) {
  const fetch = vi.fn(async (url: string | URL | Request) => route(new URL(String(url)).pathname));
  vi.stubGlobal('fetch', withClassicDesktop(fetch));
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  const utils = render(<MemoryRouter initialEntries={['/usage']}><SessionProvider deps={{ mock, makeApi: () => new MockApi('owner-demo'), knownPrincipal: token => DEMO_TOKENS[token] }}><App mock={mock} /><SignInAsAdult /></SessionProvider></MemoryRouter>);
  return { fetch, ...utils };
}
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

it('shows machines and apps from GET /v1/usage, with a dash for what nobody reported', async () => {
  const { fetch, container } = mount((p) => response(p === '/v1/usage' ? live : {}));
  const win = await screen.findByRole('region', { name: 'Live usage' });
  expect(await within(win).findByText('beelink')).toBeInTheDocument();
  expect(within(win).getByRole('meter', { name: 'Processor' })).toHaveAttribute('aria-valuenow', '42');
  expect(within(win).getByText('2.0 GiB of 8.0 GiB used')).toBeInTheDocument();
  expect(win.querySelector('time')).toHaveAttribute('datetime', busy.last_seen);
  expect(within(win).getByText(/Temperature: 55 °C/)).toBeInTheDocument();
  const row = within(win).getByRole('row', { name: /Uptime Kuma/ });
  expect(row).toHaveTextContent('300 m');
  expect(row).toHaveTextContent('130 MiB');
  expect(row).toHaveTextContent('2.9 GiB');
  expect(within(win).getByRole('row', { name: /Whoami/ })).toHaveTextContent('5 m––');
  expect(fetch.mock.calls.map(([u]) => new URL(String(u)).pathname)).toContain('/v1/usage');
  expect(await seriousViolations(container)).toEqual([]);
});

it('says a machine and the app runtime are stale instead of showing them as current', async () => {
  const stale = { ...live, apps: { ...live.apps, stale: true, sampled_at: '2026-11-20T09:58:33Z' } };
  mount((p) => response(p === '/v1/usage' ? stale : {}));
  const win = await screen.findByRole('region', { name: 'Live usage' });
  await userEvent.setup().selectOptions(await within(win).findByRole('combobox', { name: 'Machine' }), 'n2');
  expect(within(win).getByText(/45s ago/)).toBeInTheDocument();
  expect(within(win).getByText(/Processor: not reported/)).toBeInTheDocument();
  expect(within(win).getByText(/Temperature: not reported/)).toBeInTheDocument();
  expect(within(win).getByText(/App measurements are out of date/)).toBeInTheDocument();
  expect(within(win).queryByRole('meter', { name: 'Processor' })).not.toBeInTheDocument();
});

it('refreshes every 5 seconds and keeps the last reading, marked as old, when the hub stops answering', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
  let fail = false;
  const { fetch } = mount((p) => (p !== '/v1/usage' ? response({}) : fail ? response({ error: 'x', message: 'down' }, 500) : response(live)));
  const win = await screen.findByRole('region', { name: 'Live usage' });
  await within(win).findByText('beelink');
  const polls = () => fetch.mock.calls.filter(([u]) => new URL(String(u)).pathname === '/v1/usage').length;
  const before = polls();
  await act(async () => { await vi.advanceTimersByTimeAsync(5_000); });
  expect(polls()).toBeGreaterThan(before);
  fail = true;
  await act(async () => { await vi.advanceTimersByTimeAsync(5_000); });
  expect(await within(win).findByText(/Could not refresh usage/)).toBeInTheDocument();
  expect(within(win).getByText(/Measurements are out of date/)).toBeInTheDocument();
  expect(within(win).queryByText('Online', { exact: true })).not.toBeInTheDocument();
  expect(within(win).getByText('beelink')).toBeInTheDocument();
});

it('says plainly when the box has no app runtime to read', async () => {
  mount((p) => response(p === '/v1/usage' ? { ...live, apps: { source: 'unavailable', sampled_at: null, stale: true, items: [] } } : {}));
  expect(await screen.findByText(/No per-app measurements are available/)).toBeInTheDocument();
  expect(screen.queryByRole('table')).not.toBeInTheDocument();
});

it('selects the first machine when a refresh fills an initially empty list', async () => {
  let reading: typeof live = { ...live, nodes: [] };
  mount(p => response(p === '/v1/usage' ? reading : {}));
  const win = within(await screen.findByRole('region', { name: 'Live usage' }));
  expect(await win.findByText('No machines have reported yet')).toBeInTheDocument();
  expect(win.queryByRole('combobox', { name: 'Machine' })).not.toBeInTheDocument();

  reading = { ...live, nodes: [{ ...busy, cpu_pct: 0 }, staleNode] };
  await userEvent.setup().click(win.getByRole('button', { name: 'Refresh usage' }));
  expect(await win.findByRole('combobox', { name: 'Machine' })).toHaveValue('n1');
  const card = within(win.getByRole('article', { name: 'beelink' }));
  expect(card.getByRole('meter', { name: 'Processor' })).toHaveAttribute('aria-valuenow', '0');
  expect(win.queryByRole('article', { name: 'pi5' })).not.toBeInTheDocument();
});

it('keeps the selected identity across refreshed lists and labels offline and untimed readings', async () => {
  let reading = live;
  mount((p) => response(p === '/v1/usage' ? reading : {}));
  const win = within(await screen.findByRole('region', { name: 'Live usage' }));
  const user = userEvent.setup();
  const picker = await win.findByRole('combobox', { name: 'Machine' });
  const refresh = win.getByRole('button', { name: 'Refresh usage' });
  await user.selectOptions(picker, 'n2');
  reading = { ...live, nodes: [busy] };
  refresh.focus();
  await user.keyboard('{Enter}');
  expect(await win.findByText('No readings for the selected machine.')).toBeInTheDocument();
  expect(win.queryByRole('meter', { name: 'Processor' })).not.toBeInTheDocument();
  expect(refresh).toHaveFocus();

  reading = { ...live, nodes: [
    { ...staleNode, status: 'offline', cpu_pct: 90, cpu_source: 'metrics-server', last_seen: '2026-11-20T09:55:00Z' },
    busy,
  ] };
  await user.keyboard(' ');
  const card = await win.findByRole('article', { name: 'pi5' });
  expect(within(card).getByText('Offline')).toBeInTheDocument();
  expect(within(card).getByText('Processor: measurement time unavailable.')).toBeInTheDocument();
  expect(picker).toHaveValue('n2');
  expect(win.queryByRole('article', { name: 'beelink' })).not.toBeInTheDocument();
});

it('ages the last report while the refresh is still pending on a browser with a different clock', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'performance', 'setInterval', 'clearInterval'] });
  vi.setSystemTime(new Date('2026-12-29T10:17:00Z'));
  let pending = false;
  const later = delayedResponse();
  mount(p => p !== '/v1/usage' ? response({}) : pending ? later.promise.then(result => result.clone()) : response(live));
  const win = within(await screen.findByRole('region', { name: 'Live usage' }));
  const card = within(await win.findByRole('article', { name: 'beelink' }));
  expect(card.getByText('Online')).toBeInTheDocument();
  pending = true;
  await act(async () => { await vi.advanceTimersByTimeAsync(28_000); });
  expect(card.getByText('Stale')).toBeInTheDocument();
  expect(card.getByText(/31s ago/)).toBeInTheDocument();
  await act(async () => later.resolve(response({
    ...live, at: '2026-11-20T10:00:31Z', nodes: [{ ...busy, last_seen: '2026-11-20T10:00:30Z', age_s: 1 }],
  })));
  expect(await card.findByText('Online')).toBeInTheDocument();
});

it('ignores an older usage answer after a newer request denies access', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
  const older = delayedResponse();
  let next: Response | Promise<Response> = response(live);
  mount(p => p !== '/v1/usage' ? response({}) : Promise.resolve(next).then(result => result.clone()));
  const win = within(await screen.findByRole('region', { name: 'Live usage' }));
  await win.findByRole('article', { name: 'beelink' });
  next = older.promise;
  await act(async () => { await vi.advanceTimersByTimeAsync(5_000); });
  next = response({ error: 'permission_denied' }, 403);
  await userEvent.setup().click(win.getByRole('button', { name: 'Refresh usage' }));
  expect(await win.findByText(/measurements are unavailable for this account/)).toBeInTheDocument();
  await act(async () => { older.resolve(response(live)); await older.promise; });
  expect(win.queryByRole('article')).not.toBeInTheDocument();
  expect(win.queryByText('Uptime Kuma')).not.toBeInTheDocument();
});

it('clears machine and app details on access loss, including through a failed refresh until access recovers', async () => {
  let reading = response(live);
  mount((p) => p === '/v1/usage' ? reading.clone() : response({}));
  const win = within(await screen.findByRole('region', { name: 'Live usage' }));
  await win.findByRole('article', { name: 'beelink' });
  const user = userEvent.setup();
  const refresh = win.getByRole('button', { name: 'Refresh usage' });
  reading = response({ error: 'permission_denied' }, 403);
  await user.click(refresh);
  expect(await win.findByText(/measurements are unavailable for this account/)).toBeInTheDocument();
  expect(win.queryByRole('combobox')).not.toBeInTheDocument();
  expect(win.queryByText('Uptime Kuma')).not.toBeInTheDocument();

  reading = response({ error: 'unavailable' }, 500);
  await user.click(refresh);
  expect(win.queryByRole('table')).not.toBeInTheDocument();
  expect(win.queryByRole('meter')).not.toBeInTheDocument();

  reading = response({ ...live, nodes: [], apps: { ...live.apps, items: [] } });
  await user.click(refresh);
  expect(await win.findByText('No machines have reported yet')).toBeInTheDocument();
  expect(win.getByText('No app measurements to show for this account.')).toBeInTheDocument();
});

it('counts a slow answer from when it was asked for, so an old report is stale on arrival and keeps aging', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'performance', 'setInterval', 'clearInterval'] });
  vi.setSystemTime(new Date('2026-12-29T10:17:00Z'));
  const slow = delayedResponse();
  const next = delayedResponse();
  const answers = [slow.promise, next.promise];
  const { fetch } = mount(p => p === '/v1/usage' ? answers.shift() ?? new Promise<Response>(() => {}) : response({}));
  const win = within(await screen.findByRole('region', { name: 'Live usage' }));
  expect(fetch.mock.calls.filter(([u]) => new URL(String(u)).pathname === '/v1/usage')).toHaveLength(1);
  await act(async () => { await vi.advanceTimersByTimeAsync(9_000); });
  await act(async () => slow.resolve(response({
    ...live, at: '2026-11-20T10:00:25Z', nodes: [{ ...busy, age_s: 25 }],
  })));
  const card = within(await win.findByRole('article', { name: 'beelink' }));
  expect(card.getByText(/34s ago/)).toBeInTheDocument();
  expect(card.getByText('Stale')).toBeInTheDocument();
  expect(card.queryByText('Online')).not.toBeInTheDocument();
  expect(win.getByText(/App measurements are out of date/)).toBeInTheDocument();
  await act(async () => { await vi.advanceTimersByTimeAsync(2_000); });
  expect(card.getByText(/36s ago/)).toBeInTheDocument();
  expect(card.getByText('Stale')).toBeInTheDocument();
  // The second request left at 5 s and arrives at 11 s: its new report counts from 5 s.
  await act(async () => next.resolve(response({
    ...live, at: '2026-11-20T10:00:30Z', nodes: [{ ...busy, last_seen: '2026-11-20T10:00:29Z', age_s: 1 }],
  })));
  expect(await card.findByText('Online')).toBeInTheDocument();
  expect(card.getByText(/7s ago/)).toBeInTheDocument();
});

it('ignores an older answer that arrives after a newer selection and its readings', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
  const older = delayedResponse();
  let next: Response | Promise<Response> = response(live);
  mount(p => p !== '/v1/usage' ? response({}) : Promise.resolve(next).then(result => result.clone()));
  const win = within(await screen.findByRole('region', { name: 'Live usage' }));
  const user = userEvent.setup();
  const picker = await win.findByRole('combobox', { name: 'Machine' });
  next = older.promise;
  await act(async () => { await vi.advanceTimersByTimeAsync(5_000); });
  await user.selectOptions(picker, 'n2');
  next = response({ ...live, nodes: [busy, { ...staleNode, mem_used_mb: 3072 }] });
  await user.click(win.getByRole('button', { name: 'Refresh usage' }));
  expect(await win.findByText('3.0 GiB of 4.0 GiB used')).toBeInTheDocument();
  await act(async () => { older.resolve(response({ ...live, nodes: [busy] })); await older.promise; });
  expect(picker).toHaveValue('n2');
  expect(win.getByText('3.0 GiB of 4.0 GiB used')).toBeInTheDocument();
  expect(win.queryByRole('article', { name: 'beelink' })).not.toBeInTheDocument();
});

it.each([
  { id: 'n1', name: 'beelink', other: 'pi5', back: [staleNode, busy] },
  { id: 'n2', name: 'pi5', other: 'beelink', back: [busy, staleNode] },
])('keeps machine $id selected through a denial and recovery, with no readings while denied or missing', async ({ id, name, other, back }) => {
  let reading = response(live);
  mount(p => p === '/v1/usage' ? reading.clone() : response({}));
  const win = within(await screen.findByRole('region', { name: 'Live usage' }));
  const user = userEvent.setup();
  const refresh = win.getByRole('button', { name: 'Refresh usage' });
  const picker = await win.findByRole('combobox', { name: 'Machine' });
  if (id !== 'n1') await user.selectOptions(picker, id);
  reading = response({ error: 'permission_denied' }, 403);
  await user.click(refresh);
  expect(await win.findByText(/measurements are unavailable for this account/)).toBeInTheDocument();
  expect(win.queryByRole('combobox')).not.toBeInTheDocument();
  expect(win.queryByRole('article')).not.toBeInTheDocument();
  expect(win.queryByRole('meter')).not.toBeInTheDocument();

  reading = response({ ...live, nodes: back.filter(n => n.node_id !== id) });
  await user.click(refresh);
  expect(await win.findByText('No readings for the selected machine.')).toBeInTheDocument();
  expect(win.queryByRole('article')).not.toBeInTheDocument();
  expect(win.queryByRole('meter')).not.toBeInTheDocument();

  reading = response({ ...live, nodes: back });
  await user.click(refresh);
  expect(await win.findByRole('article', { name })).toBeInTheDocument();
  expect(win.getByRole('combobox', { name: 'Machine' })).toHaveValue(id);
  expect(win.queryByRole('article', { name: other })).not.toBeInTheDocument();
});

it('starts a new selection when another person signs in, and drops an answer the previous one asked for', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
  const previous = delayedResponse();
  let next: Response | Promise<Response> = response(live);
  mount(p => p !== '/v1/usage' ? response({}) : Promise.resolve(next).then(result => result.clone()));
  const user = userEvent.setup();
  await user.selectOptions(await screen.findByRole('combobox', { name: 'Machine' }), 'n2');
  expect(await screen.findByRole('article', { name: 'pi5' })).toBeInTheDocument();
  next = previous.promise;
  await act(async () => { await vi.advanceTimersByTimeAsync(5_000); });
  next = response(live);
  await user.click(screen.getByRole('button', { name: 'Test: sign in as adult' }));
  expect(await screen.findByRole('article', { name: 'beelink' })).toBeInTheDocument();
  expect(screen.getByRole('combobox', { name: 'Machine' })).toHaveValue('n1');
  await act(async () => { previous.resolve(response({ ...live, nodes: [staleNode] })); await previous.promise; });
  expect(screen.getByRole('combobox', { name: 'Machine' })).toHaveValue('n1');
  expect(screen.getByRole('article', { name: 'beelink' })).toBeInTheDocument();
});

it('opens from the menu bar', async () => {
  mount((p) => response(p === '/v1/usage' ? live : {}));
  const bar = await screen.findByRole('banner');
  expect(within(bar).getByRole('link', { name: 'Live usage' })).toHaveAttribute('href', '/usage');
});

it('has no usage data in demo mode and says so', async () => {
  const { fetch } = mount(() => response({}), true);
  expect(await screen.findByText(/Demo mode has no usage data/)).toBeInTheDocument();
  expect(fetch.mock.calls.some(([u]) => new URL(String(u)).pathname === '/v1/usage')).toBe(false);
});
