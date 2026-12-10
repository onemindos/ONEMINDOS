// SPDX-License-Identifier: Apache-2.0
// G4: the phone's home screen. App shortcuts (long-press the icon; iPhone quick actions), widgets (Android) and
// pinned icons for a Space or an app (Android). Only links into this app are ever built, and widgets only
// ever hold a count or a few words the person chose, cleared when they disconnect from the box.
import * as QuickActions from 'expo-quick-actions';
import { homeNative, type HomeNative } from '../../modules/onemind-home';
import type { RootParams } from '../nav';

export type ShortcutId = 'ask-legacy' | 'needs-you' | 'map' | 'stop';
export interface ShortcutDef {
  id: ShortcutId;
  title: string;
  /** iOS SF symbol or built-in icon name (Android uses the app icon). */
  icon: string;
  url: string;
}

/**
 * "Scan to pair" is not here yet: scanning is only on the sign-in screen today, and a second box needs the
 * pairing work (G5). A shortcut that opens nothing would be worse than none.
 */
export const SHORTCUTS: ReadonlyArray<ShortcutDef> = [
  { id: 'ask-legacy', title: 'Ask Legacy', icon: 'compose', url: 'onemind://builtins/legacy' },
  { id: 'needs-you', title: 'Needs you', icon: 'task', url: 'onemind://approvals' },
  { id: 'map', title: 'Map', icon: 'location', url: 'onemind://map' },
  // Opens the two-second hold sheet; the shortcut itself stops nothing (N2).
  { id: 'stop', title: 'Stop everything', icon: 'pause', url: 'onemind://stop' },
];

export type Target =
  | { name: 'BuiltinApp'; params: RootParams['BuiltinApp'] }
  | { name: 'Tabs'; params: { screen: 'Approvals' | 'Map' | 'Ask' } }
  | { name: 'Tabs'; params: { screen: 'Spaces'; params: { space: string } } }
  /** Open the Stop hold sheet (lib/stopIntent). Never stops by itself. */
  | { name: 'StopSheet' };

/** Where a tapped shortcut goes. Unknown ids (an old or forged one) go nowhere. */
export function targetFor(id: string | undefined): Target | undefined {
  switch (id) {
    case 'ask-legacy': return { name: 'BuiltinApp', params: { id: 'legacy' } };
    case 'needs-you': return { name: 'Tabs', params: { screen: 'Approvals' } };
    case 'map': return { name: 'Tabs', params: { screen: 'Map' } };
    case 'stop': return { name: 'StopSheet' };
    default: return undefined;
  }
}

/** Publish the shortcuts; a platform or launcher that cannot show them is skipped, never an error. */
export async function publishShortcuts(qa: Pick<typeof QuickActions, 'isSupported' | 'setItems'> = QuickActions): Promise<boolean> {
  try {
    if (!(await qa.isSupported())) return false;
    await qa.setItems(SHORTCUTS.map(({ id, title, icon }) => ({ id, title, icon })));
    return true;
  } catch {
    return false;
  }
}

/** A link only into this app: `onemind://host/...`. */
export function appLink(path: string, query?: Record<string, string>): string {
  const q = query ? '?' + Object.entries(query).map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`).join('&') : '';
  return `onemind://${path.replace(/^\/+/, '')}${q}`;
}

export const spaceLink = (spaceId: string) => appLink('spaces', { space: spaceId });
export const appPageLink = (appId: string) => appLink(`apps/${encodeURIComponent(appId)}`);

export function canPinIcons(native: Pick<HomeNative, 'canPin'> | undefined = homeNative): boolean {
  try { return !!native?.canPin(); } catch { return false; }
}

/** Ask the launcher to pin an icon; the launcher asks the person. False when it cannot. */
export function pinToHome(id: string, label: string, url: string, native: Pick<HomeNative, 'pinShortcut'> | undefined = homeNative): boolean {
  if (!native || !url.startsWith('onemind://')) return false;
  try { return native.pinShortcut(id, label, url); } catch { return false; }
}

/** The widget count: the same number as the Needs you badge. */
export function saveNeedsYou(count: number, native: Pick<HomeNative, 'setNeedsYou'> | undefined = homeNative, now = Date.now()) {
  try { native?.setNeedsYou(Math.max(0, Math.floor(count)), now); } catch { /* a widget that cannot update stays as it was */ }
}

/** The Space widget: its name and a line or two the person can already see in the app. */
export function saveSpacePanel(title: string, lines: string[], native: Pick<HomeNative, 'setSpacePanel'> | undefined = homeNative, now = Date.now()) {
  try { native?.setSpacePanel(title, lines, now); } catch { /* as above */ }
}

export function clearWidgets(native: Pick<HomeNative, 'clear'> | undefined = homeNative) {
  try { native?.clear(); } catch { /* nothing to clear */ }
}
