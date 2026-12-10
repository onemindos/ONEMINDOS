// SPDX-License-Identifier: Apache-2.0
import { act, renderHook, waitFor } from '@testing-library/react';
import { OneMindError, type HomeBody, type OneMind } from '@onemind/sdk';
import type { HomeLayout } from '@onemind/ui';
import { beforeEach, expect, it, vi } from 'vitest';
import { useHomePreferencesStore } from './homePreferences';
import { homeLayoutStore } from './prefs';

const layout: HomeLayout = { version: 1, widgets: [
  { id: 'w-approvals', kind: 'approvals', size: 'M' },
  { id: 'w-storage', kind: 'storage', size: 'L' },
], pinned: [] };
type HomeApi = OneMind['me']['home'];

function hub() {
  let revision = 1;
  let home: HomeBody = {
    layout: 'desktop', version: 3,
    dock: ['sys:approvals'],
    appearance: { theme: 'system', accent: 'wallpaper', density: 'comfortable', reduce_motion: 'system', reduce_transparency: false, wallpaper: 'om-dusk-01' },
  };
  const read = () => ({ home, etag: `"${revision}"` });
  const put = (next: HomeBody) => { home = next; revision++; return read(); };
  const api = {
    get: vi.fn<HomeApi['get']>(async () => read()),
    save: vi.fn<HomeApi['save']>(async (next, etag) => {
      if (etag !== read().etag) throw new OneMindError(412, 'stale_precondition', 'Home changed');
      return put(next);
    }),
  };
  return { api, read, put };
}

beforeEach(() => localStorage.clear());

it('syncs widgets and dock order through If-Match and loads both in a second browser', async () => {
  const { api, read, put } = hub();
  const first = renderHook(() => useHomePreferencesStore(api, 'owner', true));
  await waitFor(() => expect(api.get).toHaveBeenCalledTimes(1));
  let finish!: () => void;
  const saving = new Promise<void>(resolve => { finish = resolve; });
  api.save.mockImplementationOnce(async (next) => {
    await saving;
    return put(next);
  });
  act(() => first.result.current.setLayout(layout));
  await waitFor(() => expect(api.save).toHaveBeenCalledTimes(1));
  act(() => first.result.current.setDock(['approvals', 'files']));
  expect(api.save).toHaveBeenCalledTimes(1);
  await act(async () => { finish(); });
  await waitFor(() => expect(api.save).toHaveBeenCalledTimes(2));
  expect(api.save.mock.calls.map(([, etag]) => etag)).toEqual(['"1"', '"2"']);
  expect(read().home.dashboard_layout).toEqual(layout);
  expect(read().home.dock).toEqual(['sys:approvals', 'sys:files']);
  first.unmount();
  localStorage.clear();

  const second = renderHook(() => useHomePreferencesStore(api, 'owner', true));
  await waitFor(() => expect(second.result.current.layout).toEqual(layout));
  expect(second.result.current.dock).toEqual(['approvals', 'files']);
});

it('retries after an unrelated write and keeps that change', async () => {
  const { api, read, put } = hub();
  const { result } = renderHook(() => useHomePreferencesStore(api, 'owner', true));
  await act(async () => { await api.get.mock.results[0]?.value; });
  put({ ...read().home, appearance: { ...read().home.appearance!, theme: 'dark' } });
  act(() => result.current.setLayout(layout));
  await waitFor(() => expect(api.save).toHaveBeenCalledTimes(2));
  expect(read().home).toMatchObject({ appearance: { theme: 'dark' }, dashboard_layout: layout });
});

it('shows cached preferences on a failed read and does not overwrite a conflicting layout', async () => {
  const { api, read, put } = hub();
  put({ ...read().home, dashboard_layout: layout });
  const first = renderHook(() => useHomePreferencesStore(api, 'owner', true));
  await waitFor(() => expect(first.result.current.layout).toEqual(layout));
  first.unmount();
  api.get.mockRejectedValueOnce(new Error('offline'));
  const second = renderHook(() => useHomePreferencesStore(api, 'owner', true));
  await waitFor(() => expect(second.result.current.warning).toContain('could not load'));
  expect(second.result.current.layout).toEqual(layout);
  act(() => window.dispatchEvent(new Event('focus')));
  await waitFor(() => expect(second.result.current.warning).toBe(''));

  const other = { ...layout, widgets: layout.widgets.slice(0, 1) };
  put({ ...read().home, dashboard_layout: other });
  const mine: HomeLayout = { ...layout, widgets: [{ id: 'w-system', kind: 'system', size: 'S' }] };
  act(() => second.result.current.setLayout(mine));
  await waitFor(() => expect(second.result.current.warning).toContain('another device'));
  expect(read().home.dashboard_layout).toEqual(other);
  expect(second.result.current.layout?.widgets.map(w => w.kind)).toEqual(['approvals', 'system']);
  expect(api.save).toHaveBeenCalledTimes(1);
});

it('holds the second queued edit after the first edit conflicts with another browser', async () => {
  const { api, read, put } = hub();
  put({ ...read().home, dashboard_layout: layout });
  const { result } = renderHook(() => useHomePreferencesStore(api, 'owner', true));
  await waitFor(() => expect(result.current.layout).toEqual(layout));
  const remote = { ...layout, widgets: layout.widgets.slice(0, 1) };
  put({ ...read().home, dashboard_layout: remote });

  let finish!: () => void;
  const saving = new Promise<void>(resolve => { finish = resolve; });
  api.save.mockImplementationOnce(async () => {
    await saving;
    throw new OneMindError(412, 'stale_precondition', 'Home changed');
  });
  act(() => result.current.setLayout({ ...layout, widgets: [...layout.widgets, { id: 'w-system', kind: 'system', size: 'S' }] }));
  await waitFor(() => expect(api.save).toHaveBeenCalledTimes(1));
  const latest: HomeLayout = { ...layout, widgets: [...layout.widgets, { id: 'w-mesh', kind: 'mesh', size: 'M' }] };
  act(() => result.current.setLayout(latest));
  await act(async () => { finish(); });
  await waitFor(() => expect(result.current.retryLabel).toContain('browser'));
  expect(api.save).toHaveBeenCalledTimes(1);
  expect(read().home.dashboard_layout).toEqual(remote);
  expect(result.current.layout).toEqual(latest);
  act(() => result.current.retry?.());
  await waitFor(() => expect(read().home.dashboard_layout).toEqual(latest));
});

it('retains an offline edit and its base after reopening before offering sync', async () => {
  const { api, read, put } = hub();
  put({ ...read().home, dashboard_layout: layout });
  const first = renderHook(() => useHomePreferencesStore(api, 'owner', true));
  await waitFor(() => expect(first.result.current.layout).toEqual(layout));
  api.save.mockRejectedValueOnce(new Error('offline'));
  const updated: HomeLayout = { ...layout, widgets: [...layout.widgets, { id: 'w-updates', kind: 'updates', size: 'S' }] };
  act(() => first.result.current.setLayout(updated));
  await waitFor(() => expect(first.result.current.warning).toContain('could not sync'));
  first.unmount();

  const second = renderHook(() => useHomePreferencesStore(api, 'owner', true));
  await waitFor(() => expect(api.get).toHaveBeenCalledTimes(2));
  expect(second.result.current.layout).toEqual(updated);
  expect(second.result.current.warning).toContain('unsynced');
  expect(api.save).toHaveBeenCalledTimes(1);
  act(() => second.result.current.retry?.());
  await waitFor(() => expect(read().home.dashboard_layout).toEqual(updated));
  await waitFor(() => expect(second.result.current.warning).toBe(''));
});

it('does not overwrite the box when an edit was made from the old browser cache before the first read', async () => {
  homeLayoutStore().save('owner', layout);
  const { api, read, put } = hub();
  const remote = { ...layout, widgets: layout.widgets.slice(0, 1) };
  put({ ...read().home, dashboard_layout: remote });

  let finish!: () => void;
  const loading = new Promise<void>(resolve => { finish = resolve; });
  api.get.mockImplementation(async () => { await loading; return read(); });
  const { result } = renderHook(() => useHomePreferencesStore(api, 'owner', true));
  expect(result.current.layout).toEqual(layout);
  const updated: HomeLayout = { ...layout, widgets: [...layout.widgets, { id: 'w-mesh', kind: 'mesh', size: 'S' }] };
  act(() => result.current.setLayout(updated));
  await act(async () => { finish(); });
  await waitFor(() => expect(result.current.warning).toContain('another device'));
  expect(api.save).not.toHaveBeenCalled();
  expect(read().home.dashboard_layout).toEqual(remote);
  expect(result.current.layout).toEqual(updated);
});
