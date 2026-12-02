// SPDX-License-Identifier: Apache-2.0
import type { OneMind, components } from '@onemind/sdk';
import { fileLocation, fileLocationPath } from '../../files/location';
import { getJson } from '../../pages/records';
import { toRoute } from '../routes';
import { routeFor } from '../wm/ScreenRoutes';

type SearchHit = components['schemas']['SearchHit'];
export type HubSearchResult = { id: string; label: string; detail: string; path?: string };

const FILE_LINK = 'onemind://app/files/open';

export function searchHitPath(link: string): string | undefined {
  if (link === FILE_LINK || link.startsWith(`${FILE_LINK}?`)) {
    const target = fileLocation(new URLSearchParams(link.slice(FILE_LINK.length)));
    return target ? fileLocationPath(target) : undefined;
  }
  const path = toRoute(link);
  return path && routeFor(path) ? path : undefined;
}

export async function searchHits(sdk: OneMind, query: string, signal?: AbortSignal): Promise<SearchHit[]> {
  signal?.throwIfAborted();
  const text = query.trim();
  if (!text) return [];
  if ([...text].length > 200) throw new Error('Search accepts up to 200 characters.');
  // The SDK owns the network timeout. A canceled Ask discards an answer that is still in flight.
  const hits = await getJson<SearchHit[]>(sdk, `/v1/search?q=${encodeURIComponent(text)}&limit=50`);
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
    path: searchHitPath(hit.link),
  }));
}
