// SPDX-License-Identifier: Apache-2.0
// Place arrival (ONEMIND-EXPERIENCE 2.5): how the phone knows it is at one of the box's places, decided on the
// phone alone. Three signals, most private first: the home network, a place tag the person scanned, and an
// opt-in geofence. The position is only ever compared with the place's circle here; it is never sent anywhere.
import type { GeoSite } from '../api/types';
import type { PathKind } from '../lib/path';

export type ArrivalHow = 'tag' | 'network' | 'geofence';
export interface Arrival {
  site: GeoSite;
  how: ArrivalHow;
  /** Why the phone thinks so, in the person's words ("Shown because ..."). */
  line: string;
}
export interface Circle { lat: number; lon: number; radiusM: number }
export interface TagSeen { siteId: string; at: number }

/** A scanned tag stays valid this long, or until the person says they left. */
export const TAG_TTL_MS = 6 * 3_600_000;
const MIN_RADIUS_M = 50;
const MAX_RADIUS_M = 1000;
const MARGIN_M = 30;
const TAG_RE = /^onemind:\/\/place\/([a-z0-9][a-z0-9_-]{0,63})$/;

/** The id on a place tag (`onemind://place/<site id>`, a QR today and an NFC record later), or undefined for anything else. */
export function parseTag(text: string): string | undefined {
  return TAG_RE.exec(text.trim())?.[1];
}

export function tagText(siteId: string): string {
  return `onemind://place/${siteId}`;
}

export function distanceM(a: { lat: number; lon: number }, b: { lat: number; lon: number }): number {
  const rad = Math.PI / 180;
  const h = Math.sin(((b.lat - a.lat) * rad) / 2) ** 2
    + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(((b.lon - a.lon) * rad) / 2) ** 2;
  return 2 * 6_371_000 * Math.asin(Math.min(1, Math.sqrt(h)));
}

/** The circle the OS-style fence watches: the middle of the site's GPS anchors, reaching the farthest anchor plus a margin. */
export function siteCircle(site: GeoSite): Circle | undefined {
  const pts = site.anchors.filter((x) => Number.isFinite(x.lat) && Number.isFinite(x.lon));
  if (!pts.length) return undefined;
  const lat = pts.reduce((n, x) => n + x.lat, 0) / pts.length;
  const lon = pts.reduce((n, x) => n + x.lon, 0) / pts.length;
  const far = Math.max(...pts.map((x) => distanceM({ lat, lon }, x)));
  return { lat, lon, radiusM: Math.min(MAX_RADIUS_M, Math.max(MIN_RADIUS_M, far + MARGIN_M)) };
}

/** Inside only when the fix is good enough to say so: a vague fix never counts as arriving. */
export function insideSite(site: GeoSite, pos: { latitude: number; longitude: number; accuracyMeters: number }): boolean {
  const c = siteCircle(site);
  if (!c || pos.accuracyMeters > c.radiusM) return false;
  return distanceM({ lat: c.lat, lon: c.lon }, { lat: pos.latitude, lon: pos.longitude }) <= c.radiusM;
}

/** The sites whose circle holds the position, nearest centre first. */
export function sitesAt(sites: GeoSite[], pos: { latitude: number; longitude: number; accuracyMeters: number }): GeoSite[] {
  const here = { lat: pos.latitude, lon: pos.longitude };
  const dist = (s: GeoSite) => distanceM(siteCircle(s)!, here);
  return sites.filter((s) => insideSite(s, pos)).sort((a, b) => dist(a) - dist(b));
}

export interface Signals {
  sites: GeoSite[];
  /** How the phone reaches the box now (lib/path); only `lan` means "on the home network". */
  path?: PathKind;
  tag?: TagSeen;
  /** The site the last foreground fence check found the phone inside (only for places the person opted in). */
  fenced?: string;
  now: number;
}

/**
 * Where the phone is, or undefined. A scanned tag is the most explicit signal, then the fence, then the network.
 * The network only names a place when the box has exactly one: with several places a LAN address cannot say which,
 * and the card never guesses.
 */
export function resolveArrival({ sites, path, tag, fenced, now }: Signals): Arrival | undefined {
  const byId = (id?: string) => sites.find((s) => s.id === id);
  const tagged = tag && now - tag.at < TAG_TTL_MS && tag.at <= now + 60_000 ? byId(tag.siteId) : undefined;
  if (tagged) return { site: tagged, how: 'tag', line: `You scanned the ${tagged.name} tag.` };
  const near = byId(fenced);
  if (near) return { site: near, how: 'geofence', line: `You are near ${near.name} (your phone checked, nothing was sent).` };
  if (path === 'lan' && sites.length === 1) {
    return { site: sites[0]!, how: 'network', line: `You are on your home network, at ${sites[0]!.name}.` };
  }
  return undefined;
}

/** The place an action is about, when the box named one in its parameters (`place_id`, or `site_id`). */
export function actionPlace(params: Record<string, unknown>): string | undefined {
  const v = params.place_id ?? params.site_id;
  return typeof v === 'string' ? v : undefined;
}

/** The Space the person made for this place: the one whose `place_id` is the site, the active one first. */
export function spaceForPlace<T extends { id: string; place_id?: string | null }>(spaces: T[], siteId: string, activeId?: string): T | undefined {
  const mine = spaces.filter((s) => s.place_id === siteId);
  return mine.find((s) => s.id === activeId) ?? mine[0];
}
