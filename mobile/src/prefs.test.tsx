// SPDX-License-Identifier: Apache-2.0
// UMB-P07 (#144): the phone shows and changes the theme kept on the hub, and keeps the rest of the document.
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { Text } from 'react-native';
import { Features, OP } from './api/client';
import { ApiError, type AppearanceView, type HomeView } from './api/types';
import { PrefsProvider } from './prefs';
import { AppearanceSection } from './screens/AppearanceSection';
import { SessionProvider, useSession, type SessionDeps } from './session';
import type { Connection } from './storage';
import { v0Api } from './test/fakes';
import { font, setBoxAccent, setDeviceScheme, setTextScale, setThemeChoice, useIsDark, useTheme } from './ui/theme';
import { LOOK_KEY, parseLook } from './device/look';
import * as SecureStore from 'expo-secure-store';

const LIVE: Connection = { mode: 'live', hubUrl: 'https://hub.example', token: 't' };
const HOME: HomeView = {
  version: 3,
  layout: 'classic',
  appearance: { theme: 'dark', wallpaper: 'om-dusk-02', accent: 'wallpaper', density: 'compact', reduce_transparency: false, reduce_motion: 'system' },
  dock: ['sys:approvals', 'sys:apps'],
  grid: { order: [], hidden: [] },
  widgets: [],
  seen: {},
  updated_at: '2026-11-15T12:00:00Z',
};

function Gate({ children }: { children: React.ReactNode }) {
  const s = useSession().session;
  return s && s.features.source !== 'unknown' ? children : null;
}
function Dark() {
  return <Text testID="dark">{useIsDark() ? 'dark' : 'light'}</Text>;
}
function Accent() {
  return <Text testID="accent">{useTheme().accent}</Text>;
}

async function mount(over: Parameters<typeof v0Api>[0], served = true, ops: string[] = [OP.homeGet]) {
  const api = v0Api({ features: async () => new Features(served ? [OP.me, ...ops] : [OP.me], 'openapi'), ...over });
  const deps: SessionDeps = { load: async () => LIVE, save: async () => undefined, clear: async () => undefined, makeApi: () => api };
  await render(
    <SessionProvider deps={deps}>
      <Gate>
        <PrefsProvider>
          <Dark />
          <Accent />
          <AppearanceSection />
        </PrefsProvider>
      </Gate>
    </SessionProvider>,
  );
}

describe('hub-side preferences on the phone', () => {
  it('applies the theme from the hub and saves a change with If-Match, keeping the other fields', async () => {
    const saveHome = jest.fn(async (doc: unknown) => ({ home: { ...HOME, ...(doc as object) } as HomeView, etag: '"b"' }));
    await mount({ home: async () => ({ home: HOME, etag: '"a"' }), saveHome });
    await waitFor(() => expect(screen.getByTestId('dark').children.join('')).toBe('dark'));
    await fireEvent.press(await screen.findByTestId('theme-light'));
    await waitFor(() => expect(saveHome).toHaveBeenCalledTimes(1));
    const [doc, etag] = saveHome.mock.calls[0] as unknown as [HomeView, string];
    expect(etag).toBe('"a"');
    expect(doc.appearance?.theme).toBe('light');
    // Everything the phone does not edit is sent back unchanged, and the read-only timestamp is not.
    expect(doc.layout).toBe('classic');
    expect(doc.appearance?.wallpaper).toBe('om-dusk-02');
    expect(doc.dock).toEqual(['sys:approvals', 'sys:apps']);
    expect('updated_at' in doc).toBe(false);
    await waitFor(() => expect(screen.getByTestId('dark').children.join('')).toBe('light'));
  });

  it('when the desktop changed Home meanwhile (412) it reads again and applies only its own change', async () => {
    const theirs = { ...HOME, dock: ['sys:approvals'] };
    const saveHome = jest
      .fn()
      .mockRejectedValueOnce(new ApiError(412, 'stale_precondition', 'changed'))
      .mockImplementationOnce(async (doc: unknown) => ({ home: doc as HomeView, etag: '"c"' }));
    const home = jest.fn().mockResolvedValueOnce({ home: HOME, etag: '"a"' }).mockResolvedValueOnce({ home: theirs, etag: '"b"' });
    await mount({ home, saveHome });
    await fireEvent.press(await screen.findByTestId('theme-light'));
    await waitFor(() => expect(saveHome).toHaveBeenCalledTimes(2));
    const [doc, etag] = saveHome.mock.calls[1] as [HomeView, string];
    expect(etag).toBe('"b"');
    expect(doc.dock).toEqual(['sys:approvals']); // the desktop's change survived
    expect(doc.appearance?.theme).toBe('light');
  });

  it('shows nothing on a hub that keeps no preferences', async () => {
    await mount({}, false);
    expect(screen.queryByTestId('theme-light')).toBeNull();
    expect(screen.getByTestId('dark').children.join('')).toBe('light');
  });
});


const SET = { accent: '#b8141f', hover: '#9c0916', text: '#ffffff', soft: '#f3e3e2' };
const DARK_SET = { accent: '#ff6a6f', hover: '#fb9897', text: '#0d0e10', soft: '#41272a' };
const LOOK = (over: Partial<AppearanceView> = {}): AppearanceView => ({
  version: 1,
  mode: 'dark',
  accent: { id: 'onemind', name: 'OneMind Red', source: 'chosen', light: SET, dark: DARK_SET },
  wallpaper: { id: 'om-dusk-01' },
  density: 'comfortable',
  reduce_transparency: false,
  reduce_motion: 'system',
  brand: { name: 'OneMind OS', short_name: 'OneMind', box_name: 'Home', red: '#FF333A', logo_light: 'color', logo_dark: 'on-dark' },
  from_person: true,
  ...over,
});
const text = (id: string) => screen.getByTestId(id).children.join('');

describe('theme from the box', () => {
  afterEach(async () => {
    await act(async () => {
      setThemeChoice('system');
      setDeviceScheme('box');
      setBoxAccent(undefined);
      setTextScale(1);
    });
    jest.useRealTimers();
  });

  it('applies the box accent and mode live, and shows the accent source', async () => {
    const appearance = jest.fn().mockResolvedValue({ appearance: LOOK(), etag: '"a"' });
    await mount({ home: async () => ({ home: HOME, etag: '"h"' }), appearance }, true, [OP.homeGet, OP.appearanceGet]);
    await waitFor(() => expect(text('accent')).toBe(DARK_SET.accent)); // dark accent set, because the box says dark
    expect(text('dark')).toBe('dark');
    expect(await screen.findByText('OneMind Red')).toBeTruthy();
  });

  it('picks up a change made on the desktop when the hub answers a new look', async () => {
    jest.useFakeTimers();
    const appearance = jest
      .fn()
      .mockResolvedValueOnce({ appearance: LOOK(), etag: '"a"' })
      .mockResolvedValue({ appearance: LOOK({ mode: 'light' }), etag: '"b"' });
    await mount({ home: async () => ({ home: HOME, etag: '"h"' }), appearance }, true, [OP.homeGet, OP.appearanceGet]);
    await waitFor(() => expect(text('dark')).toBe('dark'));
    await act(async () => { jest.advanceTimersByTime(31_000); });
    await waitFor(() => expect(text('dark')).toBe('light'));
    expect(text('accent')).toBe(SET.accent);
  });

  it('keeps the phone as it is when the hub cannot be reached', async () => {
    const appearance = jest.fn().mockRejectedValue(new ApiError(0, 'network', 'down'));
    await mount({ home: async () => ({ home: HOME, etag: '"h"' }), appearance }, true, [OP.homeGet, OP.appearanceGet]);
    await waitFor(() => expect(appearance).toHaveBeenCalled());
    expect(text('accent')).not.toBe(SET.accent);
  });

  it('a per-device override wins over the box, is saved on the phone only, and larger text grows every size', async () => {
    const saveHome = jest.fn();
    const base = font.md;
    await mount({ home: async () => ({ home: HOME, etag: '"h"' }), saveHome, appearance: async () => ({ appearance: LOOK({ mode: 'dark' }), etag: '"a"' }) }, true, [OP.homeGet, OP.appearanceGet]);
    await waitFor(() => expect(text('dark')).toBe('dark'));
    await fireEvent.press(await screen.findByTestId('device-scheme-light'));
    await waitFor(() => expect(text('dark')).toBe('light'));
    await fireEvent.press(screen.getByTestId('text-scale-1.3'));
    await waitFor(() => expect(font.md).toBeCloseTo(base * 1.3, 1));
    await waitFor(() => expect(SecureStore.setItemAsync).toHaveBeenLastCalledWith(LOOK_KEY, JSON.stringify({ scheme: 'light', textScale: 1.3 }), expect.anything()));
    expect(saveHome).not.toHaveBeenCalled(); // nothing about the override reached the hub
    await fireEvent.press(screen.getByTestId('device-scheme-box'));
    await waitFor(() => expect(text('dark')).toBe('dark'));
  });

  it('works on a hub without it: Home still gives the theme, and the device override still shows', async () => {
    await mount({ home: async () => ({ home: HOME, etag: '"h"' }) });
    await waitFor(() => expect(text('dark')).toBe('dark'));
    expect(screen.getByTestId('device-scheme-box')).toBeTruthy();
  });
});

describe('the phone-only look record', () => {
  it('reads what it wrote and treats anything else as the default', () => {
    expect(parseLook(JSON.stringify({ scheme: 'dark', textScale: 1.15 }))).toEqual({ scheme: 'dark', textScale: 1.15 });
    expect(parseLook(JSON.stringify({ scheme: 'neon', textScale: 9 }))).toEqual({ scheme: 'box', textScale: 1 });
    expect(parseLook('{not json')).toEqual({ scheme: 'box', textScale: 1 });
    expect(parseLook(null)).toEqual({ scheme: 'box', textScale: 1 });
  });
});
