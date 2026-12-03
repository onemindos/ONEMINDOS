// SPDX-License-Identifier: Apache-2.0
import { appPageLink, canPinIcons, clearWidgets, pinToHome, publishShortcuts, saveNeedsYou, saveSpacePanel, SHORTCUTS, spaceLink, targetFor } from './homeScreen';

it('has the shortcuts that open something real, each with a distinct id', () => {
  expect(SHORTCUTS.map((x) => x.title)).toEqual(['Ask Legacy', 'Needs you', 'Map', 'Stop everything']);
  expect(new Set(SHORTCUTS.map((x) => x.id)).size).toBe(SHORTCUTS.length);
  for (const x of SHORTCUTS) expect(targetFor(x.id)).toBeDefined();
});

it('sends each shortcut to its place and nothing else anywhere', () => {
  expect(targetFor('needs-you')).toEqual({ name: 'Tabs', params: { screen: 'Approvals' } });
  expect(targetFor('map')).toEqual({ name: 'Tabs', params: { screen: 'Map' } });
  expect(targetFor('ask-legacy')).toEqual({ name: 'BuiltinApp', params: { id: 'legacy' } });
  expect(targetFor('stop')).toEqual({ name: 'StopSheet' });
  expect(targetFor('delete-everything')).toBeUndefined();
  expect(targetFor(undefined)).toBeUndefined();
});

it('publishes the shortcuts only where the launcher supports them, and never throws', async () => {
  const setItems = jest.fn(async () => undefined);
  expect(await publishShortcuts({ isSupported: async () => true, setItems })).toBe(true);
  expect(setItems).toHaveBeenCalledWith(SHORTCUTS.map(({ id, title, icon }) => ({ id, title, icon })));
  const none = jest.fn();
  expect(await publishShortcuts({ isSupported: async () => false, setItems: none })).toBe(false);
  expect(none).not.toHaveBeenCalled();
  expect(await publishShortcuts({ isSupported: async () => { throw new Error('no'); }, setItems: none })).toBe(false);
});

it('builds links only into this app', () => {
  expect(spaceLink('sp 1&x')).toBe('onemind://spaces?space=sp%201%26x');
  expect(appPageLink('hermes')).toBe('onemind://apps/hermes');
});

it('pins only an onemind link and only where the native side can', () => {
  const pin = jest.fn(() => true);
  expect(pinToHome('a', 'A', 'https://evil.example', { pinShortcut: pin })).toBe(false);
  expect(pin).not.toHaveBeenCalled();
  expect(pinToHome('a', 'A', 'onemind://apps/a', { pinShortcut: pin })).toBe(true);
  expect(pinToHome('a', 'A', 'onemind://apps/a', undefined)).toBe(false);
  expect(pinToHome('a', 'A', 'onemind://apps/a', { pinShortcut: () => { throw new Error('x'); } })).toBe(false);
  expect(canPinIcons(undefined)).toBe(false);
  expect(canPinIcons({ canPin: () => true })).toBe(true);
});

it('saves a whole, non-negative count and the Space words, and clears them', () => {
  const setNeedsYou = jest.fn();
  saveNeedsYou(3.9, { setNeedsYou }, 5);
  saveNeedsYou(-2, { setNeedsYou }, 6);
  expect(setNeedsYou.mock.calls).toEqual([[3, 5], [0, 6]]);
  const setSpacePanel = jest.fn();
  saveSpacePanel('Home', ['Approvals'], { setSpacePanel }, 7);
  expect(setSpacePanel).toHaveBeenCalledWith('Home', ['Approvals'], 7);
  const clear = jest.fn();
  clearWidgets({ clear });
  expect(clear).toHaveBeenCalled();
  expect(() => saveNeedsYou(1, undefined)).not.toThrow();
});
