// SPDX-License-Identifier: Apache-2.0
import { act, renderHook, screen } from '@testing-library/react';
import { ToastProvider } from '@onemind/ui';
import type { ReactNode } from 'react';
import { MemoryRouter, useLocation, useNavigate } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { personStorage } from '../../data/prefs';
import type { SavedSpaceLayout } from '../spaces/model';
import { LIMIT, position, toggleMax } from './store';
import { routeFor } from './ScreenRoutes';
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
afterEach(() => { desktop.spacesEnabled = false; vi.unstubAllGlobals(); });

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

const app = (n: number) => `/apps/a${n}`;
const apps = (count: number, from = 1) => Array.from({ length: count }, (_, i) => app(from + i));
const stored = (key: string) => (JSON.parse(personStorage('owner')!.getItem(key) ?? '[]') as { path: string }[]).map(item => item.path);
const seed = (key: string, paths: string[]) => personStorage('owner')!.setItem(key, JSON.stringify(paths.map(path => ({ path, rect }))));
type ActiveSpace = Parameters<typeof useWindows>[0];
const desk = (space: ActiveSpace) => renderHook(({ active }) => ({ location: useLocation(), navigate: useNavigate(), desktop: useWindows(active) }),
  { wrapper, initialProps: { active: space } });
const paths = (view: ReturnType<typeof desk>) => view.result.current.desktop.windows.map(item => item.path);

it('keeps every window when the ninth and the twelfth open, and after a reload', () => {
  const view = desk({ id: 'work' });
  for (const path of apps(12)) act(() => { void view.result.current.navigate(path); });
  expect(paths(view)).toEqual(apps(12));
  expect(stored('shell.windows.work')).toEqual(apps(12));
  view.unmount();
  const again = desk({ id: 'work' });
  expect(paths(again)).toEqual(apps(12));
  expect(again.result.current.location.pathname).toBe(app(12));
});

// What an older version saved: one window for all apps, one for each page Fabric is made of now, and one for each address of an app.
const OLD = [
  ['app', '/apps/notes', 'app:notes'], ['app, inside it', '/apps/calendar/records/1', 'app:calendar'], ['browser', '/browser/firefox', 'browser:firefox'],
  ['nodes', '/nodes', 'fabric'], ['machines', '/machines/web', 'fabric'], ['devices', '/devices', 'fabric'], ['onefleet', '/onefleet', 'fabric'],
  ['control-hub', '/control-hub', 'fabric'], ['add-machine', '/add-machine', 'fabric'], ['migrate', '/migrate', 'fabric'], ['fabric', '/fabric', 'fabric'],
  ['legacy', '/legacy', 'legacy'], ['app, Legacy', '/apps/legacy/records/1', 'legacy'], ['map', '/map', 'map'], ['app, OneMap', '/apps/map', 'map'],
  ['work', '/work', 'work'], ['app, Projects', '/apps/work', 'work'], ['library', '/library', 'library'], ['app, Library', '/apps/library', 'library'],
] as const;

it.each(OLD)('brings back the window saved as %s at %s', (_, path, id) => {
  desktop.spacesEnabled = true;
  seed('shell.windows.work', ['/market', path]);
  const view = desk({ id: 'work' });
  expect(view.result.current.desktop.windows.map(item => [item.id, item.path])).toEqual([['market', '/market'], [id, path]]);
  expect(view.result.current.desktop.windows[1]!.rect).toEqual(rect);
  expect(stored('shell.windows.work')).toEqual(['/market', path]);
});

it('brings back every one of them once, at the address used last', () => {
  desktop.spacesEnabled = true;
  seed('shell.windows.work', OLD.map(([, path]) => path));
  const view = desk({ id: 'work' });
  const last = new Map(OLD.map(([, path, id]) => [id as string, path as string]));
  const open = view.result.current.desktop.windows;
  expect(open.map(item => item.id).sort()).toEqual([...last.keys()].sort());
  for (const item of open) expect(item.path).toBe(last.get(item.id));
});

it('keeps the twelve windows of one Space while another is used', () => {
  seed('shell.windows.work', apps(12));
  seed('shell.windows.home', apps(11, 20));
  const view = desk({ id: 'work' });
  view.rerender({ active: { id: 'home' } });
  expect(paths(view)).toEqual(apps(11, 20));
  view.rerender({ active: { id: 'work' } });
  expect(paths(view)).toEqual(apps(12));
  expect(stored('shell.windows.home')).toEqual(apps(11, 20));
});

it('does not open the 41st window, closes none and says so in one message', () => {
  seed('shell.windows.work', apps(LIMIT));
  const view = desk({ id: 'work' });
  act(() => { void view.result.current.navigate('/market'); });
  act(() => { void view.result.current.navigate('/files'); });
  expect(paths(view)).toEqual(apps(LIMIT));
  expect(view.result.current.location.pathname).toBe(app(LIMIT));
  expect(view.result.current.desktop.active).toBe(`app:a${LIMIT}`);
  expect(screen.getAllByText('40 windows are open. Close one first.')).toHaveLength(1);
  // One that is open already comes to the front, and after closing one there is room.
  act(() => { void view.result.current.navigate(app(1)); });
  expect(paths(view)).toHaveLength(LIMIT);
  expect(view.result.current.desktop.active).toBe('app:a1');
  act(() => view.result.current.desktop.dismiss('app:a1'));
  act(() => { void view.result.current.navigate('/market'); });
  expect(paths(view)).toHaveLength(LIMIT);
  expect(view.result.current.desktop.active).toBe('market');
});

it('leaves the windows another tab opened on the saved list, and still forgets the ones closed here', () => {
  seed('shell.windows.work', apps(3));
  const old = desk({ id: 'work' });
  const other = desk({ id: 'work' });
  for (const path of apps(9, 4)) act(() => { void other.result.current.navigate(path); });
  expect(stored('shell.windows.work')).toHaveLength(12);
  act(() => old.result.current.desktop.dismiss('app:a1'));
  expect([...stored('shell.windows.work')].sort()).toEqual(apps(11, 2).sort());
  expect(paths(old)).toEqual(apps(2, 2));
});

/** A screen that can be made narrow and wide again. */
function display(narrow = false) {
  const listeners = new Set<() => void>();
  vi.stubGlobal('matchMedia', () => ({ get matches() { return narrow; }, addEventListener: (_: string, on: () => void) => listeners.add(on), removeEventListener: (_: string, on: () => void) => listeners.delete(on) }));
  return (to: boolean) => act(() => { narrow = to; listeners.forEach(tell => tell()); });
}

it('a tab that is narrow for a while loses no window', () => {
  const resize = display();
  seed('shell.windows.work', apps(12));
  const view = desk({ id: 'work' });
  resize(true);
  expect(paths(view)).toEqual([app(12)]);
  expect(stored('shell.windows.work')).toEqual(apps(12));
  // While it is narrow it has one window, as a phone does.
  act(() => { void view.result.current.navigate('/market'); });
  expect(paths(view)).toEqual(['/market']);
  resize(false);
  expect(paths(view)).toEqual([...apps(12), '/market']);
  expect(stored('shell.windows.work')).toEqual([...apps(12), '/market']);
});

it('keeps them waiting while another Space is looked at on the narrow screen', () => {
  const resize = display();
  seed('shell.windows.work', apps(12));
  seed('shell.windows.home', apps(3, 20));
  const view = desk({ id: 'work' });
  resize(true);
  view.rerender({ active: { id: 'home' } });
  expect(paths(view)).toEqual([app(22)]);
  // The window in front there waits too, although that Space was never seen wide.
  act(() => { void view.result.current.navigate('/market'); });
  view.rerender({ active: { id: 'work' } });
  expect(paths(view)).toEqual([app(12)]);
  resize(false);
  expect(paths(view)).toEqual(apps(12));
  expect(stored('shell.windows.work')).toEqual(apps(12));
  view.rerender({ active: { id: 'home' } });
  expect(paths(view)).toEqual([...apps(3, 20), '/market']);
  // Narrow a second time, with a window that was opened in between.
  resize(true);
  act(() => { void view.result.current.navigate('/files'); });
  resize(false);
  expect(paths(view)).toEqual([...apps(3, 20), '/market', '/files']);
});

it('a window closed on the narrow screen stays closed', () => {
  const resize = display();
  seed('shell.windows.work', apps(5));
  const view = desk({ id: 'work' });
  resize(true);
  act(() => view.result.current.desktop.dismiss('app:a5'));
  resize(false);
  expect([...paths(view)].sort()).toEqual(apps(4));
  expect([...stored('shell.windows.work')].sort()).toEqual(apps(4));
});

it('a phone, always narrow, has one window: the next takes the place of the last', () => {
  const resize = display(true);
  seed('shell.windows.work', apps(4));
  const view = desk({ id: 'work' });
  expect(paths(view)).toEqual([app(4)]);
  act(() => { void view.result.current.navigate('/market'); });
  act(() => { void view.result.current.navigate('/files'); });
  expect(paths(view)).toEqual(['/files']);
  expect(stored('shell.windows.work')).toEqual([...apps(3), '/files']);
  resize(false);
  expect(paths(view)).toEqual([...apps(3), '/files']);
});

it('looks an address up once', () => {
  expect(routeFor('/apps/looked-up-once')).toBe(routeFor('/apps/looked-up-once'));
  expect(routeFor('/apps/looked-up-once')?.window).toBe('app:looked-up-once');
  expect(routeFor('/apps/another')?.window).toBe('app:another');
});

it('gives the hub the eight windows used last and opens all twelve again in this browser', () => {
  const layout = (id: string, windows: SavedSpaceLayout['windows']): SavedSpaceLayout => ({ id, name: 'Big', kind: 'desktop', layout: 'one', split: 0.6, wallpaper: 'contour', slots: [], display_id: null, windows });
  seed('shell.windows.work', apps(12));
  const view = desk({ id: 'work' });
  const kept = view.result.current.desktop.captureSpaceWindows('big');
  expect(kept.windows.map(item => item.path)).toEqual(apps(8, 5));
  expect(kept.all).toBe(12);
  // What the hub answers has other objects and another order of the names.
  const answer = kept.windows.map(({ path, rect: { width, height, x, y }, maximised, minimised }) => ({ maximised, minimised, rect: { width, height, x, y }, path }));
  act(() => { for (const path of apps(12)) view.result.current.desktop.dismiss(`app:${path.slice(6)}`); });
  expect(paths(view)).toEqual([]);
  act(() => { view.result.current.desktop.restoreSpaceWindows(layout('big', answer)); });
  expect(paths(view)).toEqual(apps(12));
  // Saved again on another device: the hub's newer windows win.
  act(() => { view.result.current.desktop.restoreSpaceWindows(layout('big', answer.slice(0, 2))); });
  expect(paths(view)).toEqual(apps(2, 5));
  // Also when it is the same number of windows, with one of them moved.
  act(() => { view.result.current.desktop.restoreSpaceWindows(layout('big', answer.map((item, i) => i ? item : { ...item, rect: { ...item.rect, x: 9 } }))); });
  expect(paths(view)).toEqual(apps(8, 5));
  // A layout this browser never saved has what the hub has.
  act(() => { view.result.current.desktop.restoreSpaceWindows(layout('other', answer)); });
  expect(paths(view)).toEqual(apps(8, 5));
});

it('a layout opened beside other workspaces stays within the limit and says so', () => {
  const elsewhere = apps(LIMIT - 3).map(path => ({ path, rect, ws: 1 }));
  personStorage('owner')!.setItem('shell.windows.work', JSON.stringify(elsewhere));
  const view = desk({ id: 'work' });
  const windows = apps(5, 100).map(path => ({ path, rect, minimised: false, maximised: false }));
  act(() => { view.result.current.desktop.restoreSpaceWindows({ id: 'five', windows }); });
  // The other workspaces keep theirs, and of the layout the ones used last open.
  expect(paths(view)).toEqual([...apps(LIMIT - 3), ...apps(3, 102)]);
  expect(screen.getAllByText('40 windows are open. Close one first.')).toHaveLength(1);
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

it('keeps the size of a window enlarged early in a Space with more than eight saved windows', () => {
  desktop.spacesEnabled = true;
  seed('shell.windows.work', [...apps(6), '/nodes', ...apps(6, 7)]);
  const view = desk(undefined);
  act(() => { void view.result.current.navigate('/nodes'); });
  const id = view.result.current.desktop.windows[0]!.id;
  act(() => view.result.current.desktop.update(toggleMax(view.result.current.desktop.windows, id)));
  view.rerender({ active: { id: 'work' } });
  expect(paths(view)).toEqual([...apps(12), '/nodes']);
  expect(view.result.current.desktop.windows.filter(item => item.maximised).map(item => item.path)).toEqual(['/nodes']);
  expect(stored('shell.windows.work')).toEqual([...apps(12), '/nodes']);
});

it('does not take the first size a new window gives itself for the choice of a person', () => {
  desktop.spacesEnabled = true;
  seed('shell.windows.work', ['/market', '/files']);
  const view = desk(undefined);
  act(() => { void view.result.current.navigate('/files'); });
  act(() => view.result.current.desktop.update(position(view.result.current.desktop.windows, 'files', { ...rect, x: 20 }), true));
  view.rerender({ active: { id: 'work' } });
  expect(view.result.current.desktop.windows).toMatchObject([{ path: '/market', rect }, { path: '/files', rect }]);
});
