// SPDX-License-Identifier: Apache-2.0
import { OneMindError, type OneMind } from '@onemind/sdk';
import { fileLocation } from '../../files/location';
import { HOME_LIMIT, PAGE_CARD_LIMIT, type HomeCard } from './document';
import { geometryKey, placeCard, reconcileLayout, type CardRect } from './freeLayout';
import { FIRST_PAGE, PAGE_LIMIT, personalPagesKey } from './personalPages';

type Size = NonNullable<HomeCard['size']>;
type Reference =
  | { kind: 'file'; location: { root: string; path: string } }
  | { kind: 'note' | 'machine' | 'screen' | 'app' | 'builtin' | 'settings'; id: string };
type Content = { kind: 'heading' | 'text' | 'website'; title: string; value?: string | null };
export type ModernCard = CardRect & { size: Size; reference?: Reference | null; content?: Content | null; unavailable?: boolean };
export interface ModernPage { id: string; name: string; cards: ModernCard[] }
export interface ModernPages { version: 1; initialised: boolean; pages: ModernPage[] }
export interface PagesSnapshot { data: ModernPages; etag: string }
type PagesLoad =
  | { snapshot: PagesSnapshot; importIssue?: string; fallback?: never }
  | { fallback: string; snapshot?: never; importIssue?: never };
export interface PagesTransport {
  get(): Promise<PagesSnapshot>;
  put(data: ModernPages, etag: string): Promise<PagesSnapshot>;
}

const widget = /^(sys:[a-z][a-z0-9-]{0,39}|app:[a-z0-9][a-z0-9-]{0,62}|node:[A-Za-z0-9._-]{1,64}|link:[a-z0-9][a-z0-9-]{0,39})$/;
const slug = /^[a-z0-9][a-z0-9-]{0,62}$/;
const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
// eslint-disable-next-line no-control-regex
const line = (value: string, max: number) => typeof value === 'string' && !!value.trim() && value.length <= max && !/[\x00-\x1f\x7f]/.test(value);

export function pagesTransport(sdk: Pick<OneMind, 'callWithHeaders'>): PagesTransport {
  const read = (result: { body: ModernPages; headers: Headers }): PagesSnapshot => {
    const nextTag = result.headers.get('etag');
    if (!nextTag || !/^"[^"\r\n]+"$/.test(nextTag)) throw new Error('Home pages did not return a valid ETag.');
    assertPages(result.body);
    return { data: result.body, etag: nextTag };
  };
  return {
    get: async () => read(await sdk.callWithHeaders<ModernPages>({ method: 'GET', path: '/v1/me/home/pages', retry: false })),
    put: async (body, etag) => read(await sdk.callWithHeaders<ModernPages>({
      method: 'PUT', path: '/v1/me/home/pages', retry: false, body, headers: { 'If-Match': etag },
    })),
  };
}

export interface BrowserArrangement {
  verifiedKey: string;
  first: CardRect[];
  personal?: { id: string; name: string; cards: BrowserCard[]; geometry: CardRect[] }[];
}
type BrowserCard = HomeCard & { content?: { title: string; value?: string } };

export function verifiedArrangement(
  scope: { boxId?: string; personId?: string },
  read: (exactKey: string) => Omit<BrowserArrangement, 'verifiedKey'> | undefined,
): BrowserArrangement | undefined {
  const key = personalPagesKey(scope.boxId, scope.personId);
  const data = key && read(key);
  return key && data ? { ...data, verifiedKey: key } : undefined;
}

export function readBrowserArrangement(
  scope: { boxId?: string; personId?: string },
  storage: Pick<Storage, 'getItem'>,
) {
  return verifiedArrangement(scope, key => {
    const readRects = (id: string): CardRect[] => {
      const rects: unknown = JSON.parse(storage.getItem(geometryKey(key, id)!) ?? '[]');
      if (!Array.isArray(rects) || rects.length > PAGE_CARD_LIMIT ||
        rects.some(rect => !rect || typeof rect.id !== 'string')) throw new Error('Invalid browser layout.');
      return rects;
    };
    const raw = storage.getItem(key);
    const first = readRects(FIRST_PAGE);
    if (raw === null) return first.length ? { first } : undefined;
    const pages: unknown = JSON.parse(raw);
    if (!Array.isArray(pages) || pages.length > PAGE_LIMIT) throw new Error('Invalid browser Home pages.');
    const personal = pages.map(page => {
      if (!page || typeof page.id !== 'string' || !/^[a-z0-9][a-z0-9-]{0,49}$/.test(page.id) || !line(page.name, 50) ||
        !Array.isArray(page.cards) || page.cards.length > PAGE_CARD_LIMIT ||
        page.cards.some((card: BrowserCard) => !card || typeof card.id !== 'string' ||
          (card.size !== 'regular' && card.size !== 'large'))) throw new Error('Invalid browser Home page.');
      return { id: page.id, name: page.name, cards: page.cards as BrowserCard[], geometry: readRects(page.id) };
    });
    return { first, personal };
  });
}

function referenceValid(ref: Reference): boolean {
  switch (ref.kind) {
    case 'file': return !!ref.location && ref.location.path !== '/' && !!fileLocation(new URLSearchParams(ref.location));
    case 'note': return uuid.test(ref.id);
    case 'machine': return /^(node|hub|vm):[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(ref.id);
    case 'screen': case 'app': case 'builtin': case 'settings': return slug.test(ref.id);
    default: return false;
  }
}

function contentValid(content: Content): boolean {
  if (!line(content.title, 80)) return false;
  if (content.kind === 'heading') return content.value == null;
  if (content.kind === 'text') return typeof content.value === 'string' && !!content.value.trim() && content.value.length <= 1200;
  const value = content.value;
  // eslint-disable-next-line no-control-regex
  if (content.kind !== 'website' || !value || value.length > 2048 || /[\s\\\x00-\x1f]/.test(value) || !URL.canParse(value)) return false;
  const url = new URL(value);
  return /^https:\/\//.test(value) && !!url.hostname && !url.username && !url.password && !/^https:\/\/[^/?#]*@/.test(value);
}

export function assertPages(doc: ModernPages) {
  if (doc?.version !== 1 || typeof doc.initialised !== 'boolean' || !Array.isArray(doc.pages) ||
    !doc.pages.length || doc.pages.length > PAGE_LIMIT + 1 ||
    doc.pages[0]?.id !== FIRST_PAGE || doc.pages[0].name !== 'Home') throw new Error('Unsupported Home pages document.');
  const ids = new Set<string>();
  for (const page of doc.pages) {
    if (!page || !/^[a-z0-9][a-z0-9-]{0,49}$/.test(page.id) || ids.has(page.id) || !line(page.name, 50) ||
      !Array.isArray(page.cards) || page.cards.length > PAGE_CARD_LIMIT) throw new Error('Invalid Home page.');
    ids.add(page.id);
    const widgets = page.cards.filter(card => card && widget.test(card.id)).length;
    if (page.id === FIRST_PAGE && (widgets > HOME_LIMIT || page.cards.length - widgets > HOME_LIMIT)) throw new Error('Home is full.');
    const seen = new Set<string>();
    for (const card of page.cards) {
      if (!card || !/^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$/.test(card.id) || seen.has(card.id) ||
        !['regular', 'large'].includes(card.size) || (card.reference && !referenceValid(card.reference)) ||
        (card.content && !contentValid(card.content)) ||
        ((card.unavailable || widget.test(card.id)) ? !!(card.reference || card.content) : !!card.reference === !!card.content) ||
        ![card.x, card.y, card.width, card.height].every(Number.isInteger) ||
        card.x < 0 || card.x + card.width > 12 || card.y < 0 || card.y > 512 ||
        card.width < 3 || card.height < 2 || card.height > 12) throw new Error('Invalid Home card.');
      seen.add(card.id);
    }
    const geometry = reconcileLayout(page.cards, page.cards);
    if (geometry.some(rect => !page.cards.includes(rect as ModernCard))) throw new Error('Home cards overlap.');
  }
}

/** The presenter must resolve the role and current record again before enabling a target. */
export function availableCard(card: ModernCard, mayUse: (card: ModernCard) => boolean) {
  return !card.unavailable && mayUse(card) ? card : undefined;
}

function convertCard(card: BrowserCard, rect: CardRect, index: number): ModernCard {
  if (widget.test(card.id)) return { ...rect, size: card.size ?? 'regular' };
  const [kind, ...tail] = card.id.split(':');
  const id = tail.join(':');
  const geometry = { ...rect, id: `imported:${index + 1}`, size: card.size ?? 'regular' };
  if (card.content && (kind === 'heading' || kind === 'text' || kind === 'website')) {
    return { ...geometry, content: { kind, ...card.content } };
  }
  if (kind === 'file') {
    const location = fileLocation(new URLSearchParams(id));
    if (location) return { ...geometry, reference: { kind, location } };
  } else if (kind === 'builtin' || kind === 'settings' || kind === 'machine' || kind === 'note') {
    return { ...geometry, reference: { kind, id } };
  }
  throw new Error('A browser card cannot be imported.');
}

export function composeImport(data: ModernPages, local: BrowserArrangement, mayCopy: (card: ModernCard) => boolean): ModernPages | undefined {
  if (data.initialised || (local.personal === undefined && !local.first.length)) return;
  const first = data.pages[0]!;
  const available = new Set(first.cards.filter(card => !card.unavailable).map(card => card.id));
  const preferred = new Map(local.first.filter(rect => available.has(rect.id)).map(rect => [rect.id, rect]));
  const geometry = reconcileLayout(first.cards, [
    ...first.cards.filter(card => card.unavailable),
    ...preferred.values(),
    ...first.cards.filter(card => !card.unavailable && !preferred.has(card.id)),
  ]);
  const personal = (local.personal ?? []).map(page => {
    if (new Set(page.cards.map(card => card.id)).size !== page.cards.length) throw new Error('Duplicate browser card IDs.');
    const layout = reconcileLayout(page.cards, page.geometry);
    if (page.geometry.some(rect => page.cards.some(card => card.id === rect.id) && !layout.includes(rect))) {
      throw new Error('A saved browser card position cannot be imported.');
    }
    return {
      id: page.id, name: page.name,
      cards: layout.map((rect, index) => {
        const card = convertCard(page.cards.find(item => item.id === rect.id)!, rect, index);
        if (!availableCard(card, mayCopy)) throw new Error('A browser card is unavailable. Your browser arrangement was kept.');
        return card;
      }),
    };
  });
  const imported = { ...data, pages: [{ ...first, cards: geometry.map(rect => ({
    ...first.cards.find(card => card.id === rect.id)!, ...rect,
  })) }, ...personal] };
  assertPages(imported);
  return imported;
}

/** Identity changes abort the session before any later request can start. */
export function openModernPages(api: PagesTransport, verifiedKey: string, signal: AbortSignal) {
  const owned = new WeakSet<PagesSnapshot>();
  let importAttempted = false;
  async function get() {
    signal.throwIfAborted();
    const result = await api.get();
    signal.throwIfAborted();
    owned.add(result);
    return result;
  }
  async function put(data: ModernPages, etag: string) {
    signal.throwIfAborted();
    assertPages(data);
    const result = await api.put(data, etag);
    signal.throwIfAborted();
    owned.add(result);
    return result;
  }
  return {
    async load(local: BrowserArrangement | (() => BrowserArrangement | undefined) | undefined, mayCopy: (card: ModernCard) => boolean): Promise<PagesLoad> {
      let current;
      try { current = await get(); }
      catch (error) {
        signal.throwIfAborted();
        if (status(error, 404)) return { fallback: 'Saved in this browser for your account on this box.' } as const;
        throw error;
      }
      if (importAttempted || current.data.initialised || !local) return { snapshot: current };
      let data;
      try {
        const arrangement = typeof local === 'function' ? local() : local;
        if (!arrangement || arrangement.verifiedKey !== verifiedKey) return { snapshot: current };
        data = composeImport(current.data, arrangement, mayCopy);
      }
      catch { return { snapshot: current, importIssue: 'Your browser arrangement could not be imported and is still saved in this browser.' }; }
      if (!data) return { snapshot: current };
      importAttempted = true;
      try { return { snapshot: await put(data, current.etag) }; }
      catch (error) {
        signal.throwIfAborted();
        // Never replay a migration. A reread also settles a lost response.
        const snapshot = await get();
        return { snapshot, importIssue: snapshot.data.initialised || status(error, 412) ? undefined : 'The import could not be confirmed. Your browser arrangement was kept.' };
      }
    },
    async edit(snapshot: PagesSnapshot, change: (fresh: ModernPages) => ModernPages): Promise<PagesSnapshot> {
      if (!owned.has(snapshot)) throw new Error('Home pages belong to another session.');
      for (let retry = 0; ; retry++) {
        signal.throwIfAborted();
        try { return await put(change(snapshot.data), snapshot.etag); }
        catch (error) {
          if (!status(error, 412) || retry === 2) throw error;
          snapshot = await get();
        }
      }
    },
  };
}

const status = (error: unknown, code: number) => error instanceof OneMindError && error.status === code;

/** Reapply only the requested card placement, leaving concurrent content and membership intact. */
export function moveModernCard(data: ModernPages, pageId: string, rect: CardRect): ModernPages {
  return { ...data, pages: data.pages.map(page => {
    if (page.id !== pageId || !page.cards.some(card => card.id === rect.id)) return page;
    return { ...page, cards: placeCard(page.cards, rect).map(next => ({
      ...page.cards.find(card => card.id === next.id)!, ...next,
    })) };
  }) };
}
