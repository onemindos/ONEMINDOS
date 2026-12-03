// SPDX-License-Identifier: Apache-2.0
// The command and search sheet's pure logic (G1g): read "stop jellyfin" style commands, and decide where a search
// hit opens on the phone. A command never runs anything: it only becomes a request that waits in Needs you.
import type { SearchHit } from '../api/client';
import type { CatalogApp, LifecycleType } from '../api/types';
import { lifecycleOptions } from '../lib/manage';

const VERBS: Record<string, LifecycleType> = { start: 'app.start', stop: 'app.stop', restart: 'app.restart' };

export interface AppCommand {
  type: LifecycleType;
  app: CatalogApp;
}

const norm = (s: string) => s.trim().toLowerCase();

/** "start|stop|restart <app name or id>" for an installed app the hub would accept that change for right now. */
export function parseAppCommand(text: string, apps: CatalogApp[]): AppCommand | undefined {
  const m = /^(start|stop|restart)\s+(.+)$/i.exec(text.trim());
  if (!m) return undefined;
  const type = VERBS[m[1]!.toLowerCase()]!;
  const app = apps.find((a) => a.installed && [a.name, a.id].some((x) => norm(x) === norm(m[2]!)));
  return app && lifecycleOptions(app).includes(type) ? { type, app } : undefined;
}

export type HitTarget =
  | { screen: 'Tips'; params: { id: string } }
  | { screen: 'BuiltinApp'; params: { id: string } }
  | { screen: 'Files'; params?: undefined };

/** Where a hit opens in the phone app. Undefined means this phone has no screen for it (the sheet then says so). */
export function hitTarget(hit: Pick<SearchHit, 'link'>): HitTarget | undefined {
  const m = /^onemind:\/\/app\/([a-z0-9-]+)(?:\/([^?#]*))?/.exec(hit.link);
  if (!m) return undefined;
  const [, area, rest] = m;
  if (area === 'tips' && rest) return { screen: 'Tips', params: { id: decodeURIComponent(rest) } };
  if (area === 'files') return { screen: 'Files' };
  if (area === 'settings') {
    const app = rest?.split('/')[0];
    return app ? { screen: 'BuiltinApp', params: { id: decodeURIComponent(app) } } : undefined;
  }
  return area ? { screen: 'BuiltinApp', params: { id: area } } : undefined;
}
