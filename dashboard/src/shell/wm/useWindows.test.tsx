// SPDX-License-Identifier: Apache-2.0
import { act, renderHook } from '@testing-library/react';
import { ToastProvider } from '@onemind/ui';
import type { ReactNode } from 'react';
import { MemoryRouter, useLocation, useNavigate } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { personStorage } from '../../data/prefs';
import type { SavedSpaceLayout } from '../spaces/model';
import { position, toggleMax } from './store';
import { useWindows } from './useWindows';

const desktop = vi.hoisted(() => ({ spacesEnabled: false }));
vi.mock('../spacesDesktop', async (original) => ({
  ...await original<typeof import('../spacesDesktop')>(),
  useSpacesDesktop: () => ({ enabled: desktop.spacesEnabled }),
}));
vi.mock('../../session', () => ({
  useSignedIn: () => ({ principal: { id: 'owner', kind: 'person', role: 'owner' } }),
}));
vi.mock('../Shell', () => ({
  useShell: () => ({ view: 'pro', role: 'owner' }),
}));

const wrapper = ({ children }: { children: ReactNode }) => (
  <MemoryRouter><ToastProvider>{children}</ToastProvider></MemoryRouter>
);
const rect = { x: 3, y: 3, width: 60, height: 80 };
afterEach(() => { desktop.spacesEnabled = false; });

it('restores the saved window when the desktop mounts with its router', () => {
  personStorage('owner')!.setItem('shell.windows', JSON.stringify([
    { path: '/market', rect },
    { path: '/settings/appearance', rect },
  ]));
  const { result } = renderHook(() => ({ location: useLocation(), desktop: useWindows() }), { wrapper });
  expect(result.current.location.pathname).toBe('/settings/appearance');
  expect(result.current.desktop.active).toBe('settings');
  expect(result.current.desktop.windows.map(w => [w.path, w.minimised])).toEqual([
    ['/market', false],
    ['/settings/appearance', false],
  ]);
});

it('keeps independent windows for two Spaces and restores the focused route', () => {
  const storage = personStorage('owner')!;
  storage.setItem('shell.windows', JSON.stringify([
    { path: '/approvals', rect, minimised: true }, { path: '/market', rect },
  ]));
  const first = { id: 'work' };
  const second = { id: 'home' };
  const { result, rerender } = renderHook(({ space }) => ({
    location: useLocation(), navigate: useNavigate(), desktop: useWindows(space),
  }), { wrapper, initialProps: { space: first } });

  expect(result.current.location.pathname).toBe('/market');
  rerender({ space: second });
  expect(result.current.location.pathname).toBe('/');
  expect(result.current.desktop.windows).toEqual([]);
  act(() => { void result.current.navigate('/market'); });
  const secondRect = { ...rect, x: 20 };
  act(() => result.current.desktop.update(position(result.current.desktop.windows, 'market', secondRect)));
  act(() => { void result.current.navigate('/nodes'); });

  rerender({ space: first });
  expect(result.current.location.pathname).toBe('/market');
  expect(result.current.desktop.windows).toMatchObject([
    { path: '/approvals', minimised: true }, { path: '/market', rect },
  ]);
  rerender({ space: second });
  expect(result.current.location.pathname).toBe('/nodes');
  expect(result.current.desktop.windows).toMatchObject([{ path: '/market', rect: secondRect }, { path: '/nodes' }]);
});

it('seeds a Space from its selected hub layout and keeps local changes on re-entry', () => {
  const layout: SavedSpaceLayout = {
    id: 'incident', name: 'Incident', kind: 'desktop', layout: 'one', split: 0.6, wallpaper: 'contour', slots: [], display_id: null,
    windows: [{ path: '/approvals', rect, minimised: true, maximised: false }],
  };
  const space = { id: 'work', active_layout_id: layout.id, saved_layouts: [layout] };
  const { result, rerender } = renderHook(({ active }) => ({
    location: useLocation(), navigate: useNavigate(), desktop: useWindows(active),
  }), { wrapper, initialProps: { active: space as Parameters<typeof useWindows>[0] } });
  expect(result.current.desktop.windows).toMatchObject([{ path: '/approvals', minimised: true }]);
  act(() => { void result.current.navigate('/market'); });
  rerender({ active: { id: 'home' } });
  rerender({ active: space });
  expect(result.current.location.pathname).toBe('/market');
  expect(result.current.desktop.windows).toMatchObject([{ path: '/approvals', minimised: true }, { path: '/market' }]);
});

it('waits for the active hub Space before restoring a focused window', () => {
  desktop.spacesEnabled = true;
  const storage = personStorage('owner')!;
  storage.setItem('shell.windows', JSON.stringify([{ path: '/market', rect }]));
  storage.setItem('shell.windows.work', JSON.stringify([{ path: '/nodes', rect }]));
  const { result, rerender } = renderHook(({ active }) => ({
    location: useLocation(), windows: useWindows(active).windows,
  }), { wrapper, initialProps: { active: undefined as Parameters<typeof useWindows>[0] } });

  expect(result.current.location.pathname).toBe('/');
  expect(result.current.windows).toEqual([]);
  rerender({ active: { id: 'work' } });
  expect(result.current.location.pathname).toBe('/nodes');
  expect(result.current.windows.map(window => window.path)).toEqual(['/nodes']);
});

function openWhileWaiting() {
  desktop.spacesEnabled = true;
  personStorage('owner')!.setItem('shell.windows.work', JSON.stringify([{ path: '/market', rect }, { path: '/nodes', rect }]));
  const hook = renderHook(({ active }) => ({ navigate: useNavigate(), desktop: useWindows(active) }),
    { wrapper, initialProps: { active: undefined as Parameters<typeof useWindows>[0] } });
  act(() => { void hook.result.current.navigate('/nodes'); });
  expect(hook.result.current.desktop.windows).toMatchObject([{ path: '/nodes', maximised: false }]);
  return hook;
}

it('keeps what the person did to a window while the Space was still on its way', () => {
  const { result, rerender } = openWhileWaiting();
  const id = result.current.desktop.windows[0]!.id;
  act(() => result.current.desktop.update(toggleMax(result.current.desktop.windows, id)));
  rerender({ active: { id: 'work' } });
  expect(result.current.desktop.windows).toMatchObject([{ path: '/market', rect, maximised: false }, { path: '/nodes', maximised: true }]);
  // Kept once: the next Space opens its own window as it remembers it.
  personStorage('owner')!.setItem('shell.windows.home', JSON.stringify([{ path: '/nodes', rect }]));
  rerender({ active: { id: 'home' } });
  expect(result.current.desktop.windows).toMatchObject([{ path: '/nodes', rect, maximised: false }]);
});

it('keeps the place a window was moved to while the Space was still on its way', () => {
  const { result, rerender } = openWhileWaiting();
  const id = result.current.desktop.windows[0]!.id, moved = { ...rect, x: 20 };
  act(() => result.current.desktop.update(position(result.current.desktop.windows, id, moved)));
  rerender({ active: { id: 'work' } });
  expect(result.current.desktop.windows).toMatchObject([{ path: '/market', rect }, { path: '/nodes', rect: moved }]);
});

it('opens a window nobody touched as the Space remembers it', () => {
  const { result, rerender } = openWhileWaiting();
  rerender({ active: { id: 'work' } });
  expect(result.current.desktop.windows).toMatchObject([{ path: '/market', rect }, { path: '/nodes', rect, maximised: false }]);
});
