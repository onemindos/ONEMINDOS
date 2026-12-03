// SPDX-License-Identifier: Apache-2.0
// UMB-P07 (#144): the person's Home preferences live on the hub, so the phone and the desktop match and a
// cleared browser loses nothing. Today the phone applies and edits the theme; the rest of the document
// (layout, dock, wallpaper) is carried through untouched when it saves, never dropped.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { AppState } from 'react-native';
import { OP } from './api/client';
import { ApiError, type AppearanceView, type HomeBody, type HomeView } from './api/types';
import { DEFAULT_LOOK, loadLook, saveLook, type DeviceLook } from './device/look';
import { useSignedIn } from './session';
import { setBoxAccent, setDeviceScheme, setTextScale, setThemeChoice } from './ui/theme';

/** How often the phone asks the hub whether the look changed while the app is open (the desktop may have changed it). */
export const LOOK_POLL_MS = 30_000;

type Theme = 'system' | 'light' | 'dark';

interface PrefsCtx {
  /** True when this hub keeps preferences (the route is in /openapi.json). */
  served: boolean;
  theme: Theme;
  /** Save a new theme; resolves with an error message when the hub refused, else undefined. */
  setTheme(theme: Theme): Promise<string | undefined>;
  /** What the box says the look is (theme from the box); undefined on a hub without it or before the first answer. */
  appearance?: AppearanceView;
  /** This phone's own override of the scheme and text size; never sent to the hub. */
  device: DeviceLook;
  setDevice(change: Partial<DeviceLook>): void;
}

const Ctx = createContext<PrefsCtx>({ served: false, theme: 'system', setTheme: async () => undefined, device: DEFAULT_LOOK, setDevice: () => undefined });

/** What PUT accepts: the document as read, without the read-only timestamp. */
function bodyOf(home: HomeView): HomeBody {
  const { updated_at: _ignored, ...rest } = home;
  return rest as HomeBody;
}

export function PrefsProvider({ children }: { children: ReactNode }) {
  const { api, features } = useSignedIn();
  const served = features.has(OP.homeGet);
  const [cur, setCur] = useState<{ home: HomeView; etag: string }>();
  const [appearance, setAppearance] = useState<AppearanceView>();
  const [device, setDeviceState] = useState<DeviceLook>(DEFAULT_LOOK);
  const lookEtag = useRef('');
  const boxLook = features.has(OP.appearanceGet);

  // This phone's own override: read once, applied before anything else so a large-text phone never flashes small.
  useEffect(() => {
    let live = true;
    void loadLook().then((l) => live && setDeviceState(l));
    return () => void (live = false);
  }, []);
  useEffect(() => {
    setDeviceScheme(device.scheme);
    setTextScale(device.textScale);
  }, [device]);
  useEffect(() => () => {
    setDeviceScheme('box');
    setTextScale(1);
  }, []);
  const setDevice = useCallback((change: Partial<DeviceLook>) => {
    setDeviceState((prev) => {
      const next = { ...prev, ...change };
      void saveLook(next).catch(() => undefined); // not saved = back to the default next start, still applied now
      return next;
    });
  }, []);

  // Theme from the box: read it, and read it again when the app comes forward and every LOOK_POLL_MS while open.
  useEffect(() => {
    if (!boxLook || !api.appearance) return;
    let live = true;
    const pull = () =>
      api.appearance!().then(
        (r) => {
          if (!live || r.etag === lookEtag.current) return;
          lookEtag.current = r.etag;
          setAppearance(r.appearance);
        },
        () => undefined, // an unreachable hub keeps the look the phone already has
      );
    void pull();
    const timer = setInterval(() => AppState.currentState !== 'background' && void pull(), LOOK_POLL_MS);
    const sub = AppState.addEventListener('change', (st) => st === 'active' && void pull());
    return () => {
      live = false;
      clearInterval(timer);
      sub.remove();
    };
  }, [api, boxLook]);

  useEffect(() => {
    if (!served) return;
    let live = true;
    api.home().then(
      (r) => live && setCur(r),
      () => undefined, // a hub that cannot answer keeps the phone's own theme
    );
    return () => void (live = false);
  }, [api, served]);

  // The box's look wins when the hub serves it; an older hub still gives the theme through Home.
  const theme: Theme = appearance?.mode ?? cur?.home.appearance?.theme ?? 'system';
  useEffect(() => {
    setThemeChoice(theme);
    return () => setThemeChoice('system');
  }, [theme]);
  useEffect(() => {
    setBoxAccent(appearance ? { id: appearance.accent.id, light: appearance.accent.light, dark: appearance.accent.dark } : undefined);
    return () => setBoxAccent(undefined);
  }, [appearance]);

  /** After a save, show the look the hub now serves without waiting for the next poll. */
  const refreshLook = useCallback(() => {
    void api.appearance?.().then((r) => { lookEtag.current = r.etag; setAppearance(r.appearance); }, () => undefined);
  }, [api]);

  const setTheme = useCallback(
    async (next: Theme) => {
      if (!cur) return 'Preferences are not loaded yet.';
      const save = (from: { home: HomeView; etag: string }) =>
        api.saveHome({ ...bodyOf(from.home), // The hub always sends every appearance field; the generated type marks them optional only for their defaults.
          appearance: { ...from.home.appearance, theme: next } as HomeBody['appearance'] }, from.etag);
      try {
        setCur(await save(cur));
        refreshLook();
        return undefined;
      } catch (e) {
        if (e instanceof ApiError && e.status === 412) {
          // Changed on another screen meanwhile: read it again and apply this one change on top.
          try {
            setCur(await save(await api.home()));
            refreshLook();
            return undefined;
          } catch (e2) {
            return e2 instanceof Error ? e2.message : 'Could not save.';
          }
        }
        return e instanceof Error ? e.message : 'Could not save.';
      }
    },
    [api, cur, refreshLook],
  );

  const value = useMemo(() => ({ served, theme, setTheme, appearance, device, setDevice }), [served, theme, setTheme, appearance, device, setDevice]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export const usePrefs = () => useContext(Ctx);
