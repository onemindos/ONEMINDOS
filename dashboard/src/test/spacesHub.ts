// SPDX-License-Identifier: Apache-2.0
import type { SpacesDocument } from '@onemind/sdk';

/** The Spaces document a new person gets from the box: the Spaces desktop is on. */
export function newSpacesDocument(overrides: Partial<SpacesDocument> = {}): SpacesDocument {
  const base = { place_id: null, kind: 'panels', layout: 'one', split: 0.6, wallpaper: 'default' } as const;
  return {
    version: 1, active_space_id: 'overview', classic_desktop: false, display_pins: {},
    spaces: [{ ...base, id: 'overview', name: 'Overview', wallpaper: 'dusk', slots: [] }, { ...base, id: 'home', name: 'Home', slots: [] }],
    ...overrides,
  };
}

/** Answer GET /v1/me/spaces like the box does, with a revision header. */
export function spacesResponse(doc: SpacesDocument = newSpacesDocument()): Response {
  return Response.json(doc, { headers: { ETag: '"1"' } });
}
