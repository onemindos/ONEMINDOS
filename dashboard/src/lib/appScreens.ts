// SPDX-License-Identifier: Apache-2.0
// Where /apps/<id>/<route> leads. The app page (pages/AppRoute.tsx) and the name of its window
// (shell/windowIdentity.tsx) both ask here, so a window is always called after the page inside it.
import { SCREENS } from '../screens/registry';
import { builtInScreenPath } from './appLinks';

const SCREEN_PATHS: ReadonlyMap<string, string> = new Map(SCREENS.filter((s) => !s.path.includes(':')).map((s) => [s.id, s.path]));

/** What the app page says about an app this box does not have, or that this person may not see. */
export const APP_NOT_FOUND = 'App not found';

/**
 * The dashboard's own screen for an app address, or undefined when it has none. `always` is false when
 * a built-in app of the same id comes first and the screen is only what opens without it.
 */
export function appScreen(appId: string, route: string): { path: string; always: boolean } | undefined {
  const path = builtInScreenPath(appId, route, SCREEN_PATHS);
  // The native book catalogue shares an ID with the older Offline library screen.
  // Legacy's own screen is chat, agents and teams; its saved conversations are records under /apps/legacy/records.
  const savedLegacy = appId === 'legacy' && route.startsWith('records/');
  return path ? { path, always: appId !== 'library' && !savedLegacy } : undefined;
}
