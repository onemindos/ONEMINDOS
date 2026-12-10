// SPDX-License-Identifier: Apache-2.0
import type { OneMind, operations } from '@onemind/sdk';
import { fileLocation, fileLocationPath } from '../../files/location';
import { getJson } from '../../pages/records';
import { toRoute } from '../routes';
import { routeFor } from '../wm/ScreenRoutes';

type SearchHits = operations['search.query']['responses'][200]['content']['application/json'];
export type HubAction = { name: string; effect: 'read' | 'write' | 'destructive'; route: string };
export type HubSearchResult = { id: string; label: string; detail: string; path?: string; action?: HubAction };

const ACTION_LINK = 'onemind://action/';

/** The action an `action` hit stands for, read from its link. Nothing runs here. */
export function searchHitAction(link: string): HubAction | undefined {
  if (!link.startsWith(ACTION_LINK)) return undefined;
  const url = new URL(link.replace('onemind://', 'https://onemind.invalid/'));
  const effect = url.searchParams.get('effect');
  const route = url.searchParams.get('route') ?? '';
  if (effect !== 'read' && effect !== 'write' && effect !== 'destructive') return undefined;
  return /^(GET|POST) \/v1\/[a-z0-9/_.-]+$/.test(route)
    ? { name: decodeURIComponent(url.pathname.slice('/action/'.length)), effect, route } : undefined;
}

const FILE_LINK = 'onemind://app/files/open';

export function searchHitPath(link: string): string | undefined {
  if (link === FILE_LINK || link.startsWith(`${FILE_LINK}?`)) {
    const target = fileLocation(new URLSearchParams(link.slice(FILE_LINK.length)));
    return target ? fileLocationPath(target) : undefined;
  }
  const path = toRoute(link);
  return path && routeFor(path) ? path : undefined;
}

export async function searchHits(sdk: OneMind, query: string, signal?: AbortSignal, types?: string): Promise<SearchHits> {
  signal?.throwIfAborted();
  const text = query.trim();
  if (!text) return [];
  if ([...text].length > 200) throw new Error('Search accepts up to 200 characters.');
  // The SDK owns the network timeout. A canceled Ask discards an answer that is still in flight.
  const params = new URLSearchParams({ q: text, limit: '50' });
  if (types) params.set('types', types);
  const hits = await getJson<SearchHits>(sdk, `/v1/search?${params}`);
  signal?.throwIfAborted();
  if (!Array.isArray(hits)) throw new Error('The hub returned an invalid search result list.');
  return hits.filter(hit => hit && typeof hit.id === 'string' && typeof hit.provider === 'string'
    && typeof hit.type === 'string' && typeof hit.title === 'string' && typeof hit.link === 'string'
    && (hit.subtitle == null || typeof hit.subtitle === 'string'));
}

export async function searchHub(sdk: OneMind, query: string, signal?: AbortSignal): Promise<HubSearchResult[]> {
  return (await searchHits(sdk, query, signal)).map(hit => ({
    id: `${hit.provider}:${hit.id}`, label: hit.title || 'Untitled',
    detail: typeof hit.subtitle === 'string' && hit.subtitle ? hit.subtitle : hit.type,
    path: searchHitPath(hit.link), action: hit.type === 'action' ? searchHitAction(hit.link) : undefined,
  }));
}
