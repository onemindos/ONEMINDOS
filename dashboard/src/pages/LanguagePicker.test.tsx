// SPDX-License-Identifier: Apache-2.0
// Settings > Appearance > Language: what a person sees before choosing, what a choice changes, and whose it is.
// "de" and "fr" are registered by this test only and carry no translations: English is the one language that ships (#431).
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '../App';
import { MockApi } from '../api/mock';
import type { Principal } from '../api/types';
import { availableLocales, formatDate, formatNumber, getLocale, registerLocale, setLocale, unregisterLocale } from '../i18n';
import { LocaleProvider } from '../i18n/LocaleProvider';
import { localeStore } from '../i18n/localeStore';
import { SessionProvider } from '../session';
import { LockScreen } from '../shell/lock/LockScreen';
import { seriousViolations } from '../test/helpers';
import { LanguagePicker } from './LanguagePicker';

// These journeys never open the map or launch its browser worker.
vi.mock('maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url', () => ({ default: '/worker.js' }));

const T = { timeout: 5000 };
const SAMPLE = new Date(2026, 11, 31, 18, 5);
const original = Object.getOwnPropertyDescriptor(window, 'localStorage');
let kept: Map<string, string>;
const saved = () => [...kept].filter(([key]) => key.endsWith(':ui.locale'));
const twoLanguages = () => { registerLocale('de', 'Deutsch', {}); registerLocale('fr', 'Français', {}); };

beforeEach(() => {
  kept = new Map(); // Node 25 and later shadow jsdom's localStorage (test/setup.ts)
  Object.defineProperty(window, 'localStorage', { configurable: true, value: {
    getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => void kept.set(k, v),
    removeItem: (k: string) => void kept.delete(k), clear: () => kept.clear(), key: (i: number) => [...kept.keys()][i] ?? null,
    get length() { return kept.size; },
  } satisfies Storage });
  vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['en-US']);
});
afterEach(() => {
  unregisterLocale('de');
  unregisterLocale('fr');
  setLocale('en');
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  if (original) Object.defineProperty(window, 'localStorage', original);
  else delete (window as { localStorage?: Storage }).localStorage;
});

function picker(role: Principal['role'] = 'owner') {
  window.sessionStorage.setItem('onemind.token', 'test-a');
  return render(<MemoryRouter>
    <SessionProvider deps={{ mock: true, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => ({ id: 'test-a', kind: 'person', role }) }}>
      <LocaleProvider person="test-a"><LanguagePicker /></LocaleProvider>
    </SessionProvider>
  </MemoryRouter>);
}
const choice = () => screen.findByRole('combobox', { name: 'Interface language' }, T);

describe('before choosing', () => {
  it('shows how each language writes a date and a number, and saves nothing', async () => {
    twoLanguages();
    picker();
    await choice();
    const rows = within(screen.getByRole('list', { name: 'Preview' })).getAllByRole('listitem');
    expect(rows.map((row) => row.lang)).toEqual(['en', 'de', 'fr']);
    rows.forEach((row, i) => {
      const { id, label } = availableLocales()[i]!;
      expect(row.textContent).toContain(label);
      expect(row.textContent).toContain(new Intl.DateTimeFormat(id, { dateStyle: 'full', timeStyle: 'short' }).format(SAMPLE));
      expect(row.textContent).toContain(new Intl.NumberFormat(id).format(1234567.5));
    });
    expect(await seriousViolations()).toEqual([]);
    expect(saved()).toEqual([]);
    expect(getLocale()).toBe('en');
  });

  it('previews only compatible region and clock preferences, and keeps a supported explicit tag', async () => {
    registerLocale('en-US-u-hc-h23', 'US English', {});
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['en-Latn-GB-u-ca-buddhist-hc-h12-nu-arab']);
    try {
      picker();
      await choice();
      const rows = within(screen.getByRole('list', { name: 'Preview' })).getAllByRole('listitem');
      const options = { dateStyle: 'full', timeStyle: 'short' } as const;
      expect(rows[0]).toHaveAttribute('lang', 'en');
      expect(rows[0]!.textContent).toContain(new Intl.DateTimeFormat('en-GB-u-hc-h12', options).format(SAMPLE));
      expect(rows[0]!.textContent).toContain(new Intl.NumberFormat('en').format(1234567.5));
      expect(rows[1]).toHaveAttribute('lang', 'en-US-u-hc-h23');
      expect(rows[1]!.textContent).toContain(new Intl.DateTimeFormat('en-US-u-hc-h23', options).format(SAMPLE));
      expect(saved()).toEqual([]);
    } finally {
      unregisterLocale('en-US-u-hc-h23');
    }
  });

  it('leaving the choice with the keyboard changes nothing', async () => {
    twoLanguages();
    picker();
    const select = await choice();
    await userEvent.tab();
    expect(select).toHaveFocus();
    await userEvent.keyboard('{Escape}');
    await userEvent.tab();
    expect(select).not.toHaveFocus();
    expect(select).toHaveValue('en');
    expect(saved()).toEqual([]);
    expect(document.documentElement.lang).toBe('en');
  });
});

it('keeps the signed-out formatter and lock clock on their original defaults', () => {
  vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['en-GB-u-ca-buddhist-hc-h23-nu-arab']);
  vi.spyOn(Date, 'now').mockReturnValue(SAMPLE.getTime());
  const options = { timeStyle: 'short' } as const;
  const { container } = render(
    <LocaleProvider person={null}><LockScreen summary={{ boxName: 'Test box', waiting: 0 }} mock /></LocaleProvider>,
  );
  const clock = container.querySelector('time');
  expect(document.documentElement.lang).toBe('en');
  expect(clock?.getAttribute('datetime')).toBe(SAMPLE.toISOString());
  expect(clock?.textContent).toBe(new Intl.DateTimeFormat('en', options).format(SAMPLE));
  expect(formatDate(SAMPLE, { ...options, hour12: true })).toBe(
    new Intl.DateTimeFormat('en', { ...options, hour12: true }).format(SAMPLE),
  );
  expect(saved()).toEqual([]);
});

describe('what ships', () => {
  it('offers English alone and says so, also to a person whose saved language or browser is another', async () => {
    vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['de-AT', 'zxx']);
    localeStore('test-a').save('zxx');
    picker();
    const select = await choice();
    expect(within(select).getAllByRole('option').map((o) => o.textContent)).toEqual(['English']);
    expect(select).toHaveValue('en');
    expect(screen.getByText(/^English is the only language so far\./)).toBeVisible();
    expect(document.documentElement.lang).toBe('en');
    expect(saved()).toEqual([['onemind.person.test-a:ui.locale', 'zxx']]); // the wish is not written over
  });
});

describe('a choice', () => {
  it.each(['owner', 'child'] as const)('is the %s’s own: it asks the hub nothing', async (role) => {
    twoLanguages();
    const fetch = vi.fn(() => Promise.reject(new TypeError('Failed to fetch')));
    vi.stubGlobal('fetch', fetch);
    picker(role);
    await userEvent.selectOptions(await choice(), 'de');
    expect(await choice()).toHaveValue('de');
    expect(saved()).toEqual([['onemind.person.test-a:ui.locale', 'de']]);
    expect(formatNumber(1234567.5)).toBe('1.234.567,5');
    expect(screen.getByRole('option', { name: 'Français' })).toHaveAttribute('lang', 'fr');
    expect(fetch).not.toHaveBeenCalled();
  });

  it('is there again after a reload without the hub, and falls back when the language is gone', async () => {
    twoLanguages();
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new TypeError('Failed to fetch'))));
    const first = picker();
    await userEvent.selectOptions(await choice(), 'fr');
    first.unmount();
    setLocale('en'); // a new page starts in English until the person is known
    const second = picker();
    expect(await choice()).toHaveValue('fr');
    second.unmount();
    unregisterLocale('fr');
    picker();
    expect(await choice()).toHaveValue('en');
    expect(document.documentElement.lang).toBe('en');
  });
});

describe('two owners on one browser', () => {
  const { jsdom } = globalThis as unknown as { jsdom: { reconfigure(to: { url: string }): void } };
  const home = window.location.href;
  afterEach(() => { sessionStorage.clear(); jsdom.reconfigure({ url: home }); });

  /** The demo hub, with two made-up owners who sign in by name. */
  function makeApi(token: string) {
    const id = token || 'nobody';
    const api = new MockApi(token ? 'owner-demo' : '');
    const me = api.me.bind(api);
    const login = new MockApi('').loginPassword.bind(new MockApi(''));
    return Object.assign(api, {
      me: async () => ({ ...(await me()), principal: { id, kind: 'person' as const, role: 'owner' as const, display_name: id, username: id } }),
      loginPassword: async (body: { username: string; password: string }) =>
        ({ ...(await login({ username: 'owner', password: body.password })), access_token: body.username }),
    });
  }
  async function switchTo(name: string) {
    await userEvent.click(await screen.findByRole('button', { name: 'OneMind menu' }, T));
    await userEvent.click(within(screen.getByRole('group', { name: 'Leave' })).getByRole('button', { name: 'Switch person' }));
    expect(await screen.findByRole('heading', { level: 1, name: 'Switch person' }, T)).toBeVisible();
    expect(document.documentElement.lang).toBe('en'); // nobody is signed in: the browser's language
    expect(screen.queryByRole('combobox', { name: 'Interface language' })).toBeNull();
    await userEvent.type(screen.getByLabelText('Name'), name);
    await userEvent.type(screen.getByLabelText('Password'), 'demo-password');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
  }

  it('each keeps their own language through Switch person and the sign-in form', async () => {
    twoLanguages();
    jsdom.reconfigure({ url: 'https://onemind.local/' }); // not the box's own screen, which has no Switch person
    vi.stubGlobal('fetch', vi.fn(async () => new Response(null, { status: 404 })));
    window.sessionStorage.setItem('onemind.token', 'test-a');
    render(<MemoryRouter initialEntries={['/settings/appearance']}>
      <SessionProvider deps={{ mock: false, makeApi, knownPrincipal: (id) => (id ? { id, kind: 'person', role: 'owner' } : undefined) }}>
        <App mock={false} />
      </SessionProvider>
    </MemoryRouter>);
    await userEvent.selectOptions(await choice(), 'de');
    expect(document.documentElement.lang).toBe('de');

    await switchTo('test-b');
    expect(await choice()).toHaveValue('en');
    await userEvent.selectOptions(await choice(), 'fr');
    expect(Object.fromEntries(saved())).toEqual({ 'onemind.person.test-a:ui.locale': 'de', 'onemind.person.test-b:ui.locale': 'fr' });

    await switchTo('test-a');
    expect(await choice()).toHaveValue('de');
    expect(document.documentElement.lang).toBe('de');
  }, 30_000);
});
