// SPDX-License-Identifier: Apache-2.0
// Page only, until the hub hands out the Desktop Space itself (WO-100). The page puts it first and opens it; the hub
// never hears of it: it is taken out again before a save, and a save that would then change nothing is not sent.
import type { OneMind } from '@onemind/sdk';
import type { Space, SpacesDocument } from './model';

type SpacesApi = Pick<OneMind['me']['spaces'], 'get' | 'save'>;

export const DESKTOP_ID = 'desktop';
/** Only while the page is served from the source (the live view); a built dashboard and the tests show the hub's own list. */
export const PAGE_DESKTOP = import.meta.env.MODE === 'development';
const DESKTOP: Space = {
  id: DESKTOP_ID, name: 'Desktop', place_id: null, kind: 'desktop', layout: 'one', split: 0.5, wallpaper: 'default', slots: [],
};

/** What a person sees: Desktop first. `open` is the Space they were in; without one, Desktop opens. */
function seen(doc: SpacesDocument, open: string | undefined): SpacesDocument {
  const known = doc.spaces.some(space => space.id === open);
  return { ...doc, active_space_id: open && known ? open : DESKTOP_ID, spaces: [DESKTOP, ...doc.spaces] };
}

/** What the hub is told: its own Spaces only, and the Space it had open while the person is on Desktop. */
function told(doc: SpacesDocument, before: SpacesDocument): SpacesDocument {
  const spaces = doc.spaces.filter(space => space.id !== DESKTOP_ID);
  const has = (id: string) => spaces.some(space => space.id === id);
  const active = [doc.active_space_id, before.active_space_id].find(has) ?? spaces[0]!.id;
  return { ...doc, active_space_id: active, spaces };
}

/** `openNow` says which Space the person is in, so a second read (a new token, "Reload from hub") does not move them. */
export function desktopFirst(api: SpacesApi, openNow: () => string | undefined): SpacesApi {
  let stored: SpacesDocument | undefined;
  return {
    async get() {
      const answer = await api.get();
      // Not a Spaces document, or a hub that has the Desktop itself: leave it as it is.
      if (!Array.isArray(answer.spaces?.spaces) || answer.spaces.spaces.some(space => space.id === DESKTOP_ID)) {
        stored = undefined;
        return answer;
      }
      stored = answer.spaces;
      return { ...answer, spaces: seen(stored, openNow()) };
    },
    async save(doc, etag) {
      if (!stored) return api.save(doc, etag);
      const next = told(doc, stored);
      if (JSON.stringify(next) === JSON.stringify(stored)) return { spaces: doc, etag };
      const answer = await api.save(next, etag);
      stored = answer.spaces;
      return { ...answer, spaces: seen(stored, doc.active_space_id) };
    },
  };
}
