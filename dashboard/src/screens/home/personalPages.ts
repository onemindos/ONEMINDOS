// SPDX-License-Identifier: Apache-2.0
import { useMemo, useSyncExternalStore } from 'react';
import { useHub } from '../../data/hub';
import { useSignedIn } from '../../session';
import { PAGE_CARD_LIMIT, type HomeCard } from './document';
import { validContent } from './pageContent';
import { localTargetValid } from './targets';

export interface PersonalPage { id: string; name: string; cards: HomeCard[] }
export const FIRST_PAGE = 'home';
export const PAGE_LIMIT = 20;
const CHANGED = 'onemind-home-pages-changed';

function starterPage(id: string, name: string, kinds: string[]): PersonalPage {
  return { id, name, cards: kinds.map(kind => ({ id: `sys:${kind}`, size: 'regular' })) };
}

const STARTERS = [
  starterPage('family', 'Family', ['notes', 'calendar', 'files']),
  starterPage('business', 'Business', ['notes', 'calendar', 'apps']),
  starterPage('this-box', 'This box', ['box-health', 'nodes', 'activity']),
];

/** Only the box identifier and signed-in person scope this local preference. */
export function personalPagesKey(boxId?: string, personId?: string): string | undefined {
  return boxId && personId ? `onemind.home.pages.v1:${JSON.stringify([boxId, personId])}` : undefined;
}

export function decodePages(raw: string | null): PersonalPage[] {
  if (raw === null) return STARTERS;
  const doc: unknown = JSON.parse(raw);
  if (!Array.isArray(doc) || doc.length > PAGE_LIMIT) throw new Error('Home pages have an unsupported format.');
  const pageIds = new Set<string>();
  for (const page of doc as PersonalPage[]) {
    if (!page || typeof page.id !== 'string' || !/^[a-z0-9-]{1,50}$/.test(page.id) || page.id === FIRST_PAGE || pageIds.has(page.id)
      || typeof page.name !== 'string' || !page.name.trim() || page.name.length > 50
      || !Array.isArray(page.cards) || page.cards.length > PAGE_CARD_LIMIT) throw new Error('Home pages have an unsupported format.');
    pageIds.add(page.id);
    const cardIds = new Set<string>();
    for (const card of page.cards) {
      if (!card || typeof card.id !== 'string' || !localTargetValid(card.id) || !validContent(card)
        || cardIds.has(card.id) || (card.size !== 'regular' && card.size !== 'large')) throw new Error('Home pages have an unsupported format.');
      cardIds.add(card.id);
    }
  }
  return doc as PersonalPage[];
}

function subscribe(notify: () => void) {
  window.addEventListener('storage', notify);
  window.addEventListener(CHANGED, notify);
  return () => {
    window.removeEventListener('storage', notify);
    window.removeEventListener(CHANGED, notify);
  };
}

function read(key?: string): string | null | undefined {
  if (!key) return undefined;
  try { return window.localStorage.getItem(key); }
  catch { return undefined; }
}

export function usePersonalPages() {
  const { account, principal } = useSignedIn();
  const hub = useHub();
  const actor = account ?? principal;
  const key = personalPagesKey(hub.instance.data?.hub_node_id, actor?.kind === 'person' ? actor.id : undefined);
  const raw = useSyncExternalStore(subscribe, () => read(key), () => undefined);
  const pages = useMemo(() => {
    if (raw === undefined) return undefined;
    try { return decodePages(raw); }
    catch { return undefined; }
  }, [raw]);
  function update(edit: (current: PersonalPage[]) => PersonalPage[]) {
    if (!key || !pages) throw new Error('Personal pages are unavailable in this browser.');
    const latest = read(key);
    if (latest === undefined) throw new Error('This browser could not read your personal pages.');
    const next = JSON.stringify(edit(decodePages(latest)));
    decodePages(next);
    try { window.localStorage.setItem(key, next); }
    catch { throw new Error('This browser could not save your personal pages.'); }
    window.dispatchEvent(new Event(CHANGED));
  }
  return { key, pages, update };
}
