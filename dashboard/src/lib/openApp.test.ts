// SPDX-License-Identifier: Apache-2.0
import { afterEach, describe, expect, it, vi } from 'vitest';
import { openApp, openScreenApp } from './openApp';

function fakeWindow() {
  const tab = { opener: 'x' as unknown, location: { href: '' }, close: vi.fn() };
  return { tab, win: { open: vi.fn(() => tab) } as unknown as Pick<Window, 'open'> };
}

describe('openApp (UMB-P02)', () => {
  it('sets the app-host sign-in cookie before the tab goes to the app', async () => {
    const { tab, win } = fakeWindow();
    const order: string[] = [];
    const api = { openAppSession: vi.fn(async () => { order.push(`session, tab at "${tab.location.href}"`); }) };
    await openApp(api, 'https://x.onemind.local/', win);
    expect(order).toEqual(['session, tab at ""']);
    expect(tab.location.href).toBe('https://x.onemind.local/');
    expect(tab.opener).toBeNull();
  });

  it('closes the tab and throws when the sign-in cookie cannot be set', async () => {
    const { tab, win } = fakeWindow();
    const api = { openAppSession: vi.fn(async () => { throw new Error('sign in first'); }) };
    await expect(openApp(api, 'https://x.onemind.local/', win)).rejects.toThrow('sign in first');
    expect(tab.close).toHaveBeenCalled();
    expect(tab.location.href).toBe('');
  });

  it('falls back to a plain open when the browser gave no tab', async () => {
    const open = vi.fn(() => null);
    await openApp({ openAppSession: async () => {} }, 'https://x.onemind.local/', { open } as unknown as Pick<Window, 'open'>);
    expect(open).toHaveBeenLastCalledWith('https://x.onemind.local/', '_blank', 'noopener');
  });
});

describe("openScreenApp, on the box's own screen", () => {
  const dom = (globalThis as unknown as { jsdom: { reconfigure(o: { url: string }): void } }).jsdom;
  const before = window.location.href;
  afterEach(() => { dom.reconfigure({ url: before }); vi.restoreAllMocks(); });

  it('opens nothing for a name that is no app id, or on a page at any other address', async () => {
    const open = vi.spyOn(window, 'open').mockReturnValue(null);
    await expect(openScreenApp('memos', 'Memos')).rejects.toThrow('own screen');
    dom.reconfigure({ url: 'http://localhost:8080/' });
    for (const id of ['', '../v1/me', 'Memos', 'a.b']) await expect(openScreenApp(id, 'x')).rejects.toThrow('own screen');
    expect(open).not.toHaveBeenCalled();
    await expect(openScreenApp('memos', 'Memos')).rejects.toThrow('Allow the app window');
  });
});
