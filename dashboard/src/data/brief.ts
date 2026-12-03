// SPDX-License-Identifier: Apache-2.0
// The OneMind brief on Overview is on by default with one tap off (founder decision 2026-12-02 #5).
// Its switch lives in the person's own Home document (/v1/me/home), as a closed welcome tip, so it follows
// the person to every screen and device. The first run also saves the theme there, which the phone and
// desktop apps take their look from.
import { OneMindError, type OneMind } from '@onemind/sdk';

export const BRIEF_OFF = 'overview-brief';

type HomeApi = OneMind['me']['home'];
type HomeView = Awaited<ReturnType<HomeApi['get']>>['home'];

export function briefOn(home: Pick<HomeView, 'seen'> | undefined): boolean {
  return !home?.seen?.welcome_tips_closed?.includes(BRIEF_OFF);
}

/** One read-modify-write of the Home document, retried on a stale ETag (412) like the recent list. */
export async function saveHomePrefs(api: HomeApi, prefs: { brief?: boolean; theme?: 'system' | 'light' | 'dark' }): Promise<void> {
  for (let attempt = 0; ; attempt++) {
    const { home, etag } = await api.get();
    const closed = (home.seen?.welcome_tips_closed ?? []).filter((id) => id !== BRIEF_OFF);
    const tips = prefs.brief === undefined ? home.seen?.welcome_tips_closed ?? [] : prefs.brief ? closed : [...closed, BRIEF_OFF];
    // The hub always returns a resolved appearance; only its theme changes here.
    const appearance = prefs.theme && home.appearance ? { ...home.appearance, theme: prefs.theme } : home.appearance;
    try {
      await api.save({ ...home, ...(appearance ? { appearance } : {}), seen: { ...home.seen, welcome_tips_closed: tips } }, etag);
      return;
    } catch (error) {
      if (!(error instanceof OneMindError && error.status === 412 && attempt < 2)) throw error;
    }
  }
}
