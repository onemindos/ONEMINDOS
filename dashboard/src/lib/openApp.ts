// SPDX-License-Identifier: Apache-2.0
// "Open" for an installed app (UMB-P02, #139). The app lives at its own name behind the OneMind
// sign-in, so before the new tab loads the gateway gives this browser the app-host cookie.
// Screens do not call this: they ask useOpenApp (appOpener.tsx), which knows whether the app opens from here at all.
import type { OneMindApi } from '../api/client';

/**
 * The tab opens first, inside the click, because browsers block a window opened after an await.
 * It goes to the app only once the sign-in cookie is set; if that fails the tab is closed and
 * the error is thrown, so a person never lands on a bare 401 page without knowing why.
 */
export async function openApp(api: Pick<OneMindApi, 'openAppSession'>, url: string, win: Pick<Window, 'open'> = window): Promise<void> {
  const tab = win.open('about:blank', '_blank');
  if (tab) tab.opener = null;
  try {
    await api.openAppSession?.();
  } catch (e) {
    tab?.close();
    throw e;
  }
  if (tab) tab.location.href = url;
  else win.open(url, '_blank', 'noopener');
}

/** Open the app relay in a window created directly by the dashboard gesture. */
export async function openScreenApp(id: string, title: string): Promise<void> {
  if (!/^[a-z0-9][a-z0-9-]{0,62}$/.test(id) || window.location.origin !== 'http://localhost:8080') {
    throw new Error('This app opens on the box’s own screen.');
  }
  const tab = window.open('about:blank', '_blank', 'popup');
  if (!tab) throw new Error('Allow the app window to open.');
  tab.opener = null;
  tab.document.title = title;
  tab.location.replace(`${window.location.origin}/.onemind/open-app/${id}`);
}
