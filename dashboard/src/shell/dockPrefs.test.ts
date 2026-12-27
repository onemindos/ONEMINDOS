// SPDX-License-Identifier: Apache-2.0
import { beforeEach, expect, it } from 'vitest';
import { DEFAULT_PINS, EMPTY_PREFS, RECENT_LIMIT, dockView, loadDockPrefs, move, moveBefore, pin, pinnedIds, saveDockPrefs, touch, unpin } from './dockPrefs';

function memory(): Storage {
  const m = new Map<string, string>();
  return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => void m.set(k, v), removeItem: (k) => void m.delete(k),
    clear: () => m.clear(), key: () => null, get length() { return m.size; } };
}
// Node 25 shadows jsdom's localStorage (see test/setup.ts), so the test brings its own.
beforeEach(() => void Object.defineProperty(window, 'localStorage', { value: memory(), configurable: true }));

it('starts from the shipped pins and changes only what the person changes', () => {
  expect(pinnedIds(EMPTY_PREFS)).toEqual([...DEFAULT_PINS]);
  const p = unpin(EMPTY_PREFS, 'market');
  expect(pinnedIds(p)).toEqual(DEFAULT_PINS.filter((id) => id !== 'market'));
  expect(pinnedIds(pin(p, 'photos')).at(-1)).toBe('photos');
  expect(pin(p, 'home')).toBe(p);
});

it('keeps the first position when saved pins refer to the same app', () => {
  const saved = { pinned: ['files', 'app:library', 'home', 'library', 'fabric', 'fabric'], recent: [] };
  expect(pinnedIds(saved)).toEqual(['files', 'library', 'home', 'fabric', 'box-browser']);
  expect(pinnedIds(unpin(saved, 'library'))).toEqual(['files', 'home', 'fabric', 'box-browser']);
});

it('moves a pin earlier or later and stops at the ends', () => {
  expect(pinnedIds(move(EMPTY_PREFS, 'map', -1)).slice(0, 2)).toEqual(['map', 'home']);
  expect(pinnedIds(move(EMPTY_PREFS, 'home', 1)).slice(0, 2)).toEqual(['map', 'home']);
  expect(move(EMPTY_PREFS, 'home', -1)).toBe(EMPTY_PREFS);
  expect(move(EMPTY_PREFS, 'terminal', 1)).toBe(EMPTY_PREFS);
  expect(move(EMPTY_PREFS, 'unknown', 1)).toBe(EMPTY_PREFS);
});

it('drag and drop puts a pin before another or last', () => {
  expect(pinnedIds(moveBefore(EMPTY_PREFS, 'fabric', 'home'))[0]).toBe('fabric');
  expect(pinnedIds(moveBefore(EMPTY_PREFS, 'home', undefined)).at(-1)).toBe('home');
  expect(moveBefore(EMPTY_PREFS, 'home', 'home')).toBe(EMPTY_PREFS);
  expect(moveBefore(EMPTY_PREFS, 'home', 'nope')).toBe(EMPTY_PREFS);
});

it('keeps the recent list short, newest first, without pinned places', () => {
  let p = EMPTY_PREFS;
  for (const id of ['a', 'b', 'c', 'd', 'e', 'home']) p = touch(p, id);
  expect(p.recent).toEqual(['e', 'd', 'c', 'b']);
  expect(p.recent).toHaveLength(RECENT_LIMIT);
  expect(touch(p, 'c').recent).toEqual(['c', 'e', 'd', 'b']);
  expect(pin(p, 'e').recent).not.toContain('e');
});

it('draws pinned, then running, then recent, never twice and never an id that does not exist', () => {
  const prefs = touch(touch(EMPTY_PREFS, 'photos'), 'settings');
  const view = dockView(prefs, [...DEFAULT_PINS, 'photos', 'settings', 'usage'], ['usage', 'files', 'ghost']);
  expect(view.pinned).toEqual([...DEFAULT_PINS]);
  expect(view.dynamic).toEqual([
    { id: 'usage', running: true },
    { id: 'settings', running: false },
    { id: 'photos', running: false },
  ]);
  expect(dockView(EMPTY_PREFS, ['home'], []).pinned).toEqual(['home']);
});

it('gives an arranged dock the pins that came later, until the person takes them out', () => {
  const arranged = { pinned: ['files', 'home'], recent: [] };
  expect(pinnedIds(arranged)).toEqual(['files', 'home', 'box-browser']);
  const moved = move(arranged, 'box-browser', -1);
  expect(moved.pinned).toEqual(['files', 'box-browser', 'home']);
  expect(pinnedIds(moved)).toEqual(moved.pinned);
  const out = unpin(arranged, 'box-browser');
  saveDockPrefs('zeus', out);
  expect(pinnedIds(loadDockPrefs('zeus'))).toEqual(['files', 'home']);
  expect(pinnedIds(pin(loadDockPrefs('zeus'), 'photos'))).toEqual(['files', 'home', 'photos']);
  expect(pinnedIds(pin(out, 'box-browser'))).toEqual(['files', 'home', 'box-browser']);
  expect(pinnedIds(unpin(EMPTY_PREFS, 'box-browser'))).not.toContain('box-browser');
});

it('steps over a pin that is not there, so one press moves one visible place', () => {
  const shown = DEFAULT_PINS.filter((id) => id !== 'box-browser');
  const p = move(EMPTY_PREFS, 'terminal', -1, shown);
  expect(pinnedIds(p).filter((id) => shown.includes(id)).slice(-2)).toEqual(['terminal', 'notes']);
  expect(pinnedIds(p)).toContain('box-browser');
  expect(move(EMPTY_PREFS, 'notes', 1, ['home', 'notes'])).toBe(EMPTY_PREFS);
});

it('is remembered per person and survives broken storage', () => {
  saveDockPrefs('zeus', pin(EMPTY_PREFS, 'photos'));
  expect(pinnedIds(loadDockPrefs('zeus')).at(-1)).toBe('photos');
  expect(loadDockPrefs('amy')).toEqual(EMPTY_PREFS);
  expect(loadDockPrefs(undefined)).toEqual(EMPTY_PREFS);
  window.localStorage.setItem('onemind.person.zeus:dock.v1', '{"pinned":[1],"recent":[]}');
  expect(loadDockPrefs('zeus')).toEqual(EMPTY_PREFS);
  window.localStorage.setItem('onemind.person.zeus:dock.v1', 'not json');
  expect(loadDockPrefs('zeus')).toEqual(EMPTY_PREFS);
});
