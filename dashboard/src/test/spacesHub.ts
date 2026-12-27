// SPDX-License-Identifier: Apache-2.0
import type { DisplayView, SpacesDocument } from '@onemind/sdk';
import { screen, within } from '@testing-library/react';
import type { UserEvent } from '@testing-library/user-event';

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

export const reportedDisplays: DisplayView = {
  blank_after_minutes: 0, lock_after_minutes: 10, brightness_percent: null, monitors_known: true, outputs: [],
  apply: 'The screen picks the change up within a few seconds.',
  monitors: [
    { id: 'Wall TV Model', connector: 'HDMI-A-1', name: 'Wall TV', enabled: true, rotation: 'normal', modes: [] },
    { id: 'Desk Monitor Model', connector: 'HDMI-A-2', name: 'Desk monitor', enabled: true, rotation: 'normal', modes: [] },
    { id: 'Disabled Panel Model', connector: 'DP-1', name: 'Disabled panel', enabled: false, rotation: 'normal', modes: [] },
  ],
};

export const sameModelDisplays: DisplayView = {
  ...reportedDisplays,
  monitors: reportedDisplays.monitors.map(monitor => monitor.enabled ? { ...monitor, name: 'Wall TV' } : monitor),
};

/** The Space's name in the menu bar. */
export const spaceName = (name: string) => screen.getByRole('button', { name: `Space menu, current Space: ${name}` });

/** Open the menu under the Space's name with one click, the way a person does, and look inside it. */
export async function openSpaceMenu(user: UserEvent) {
  const name = await screen.findByRole('button', { name: /^Space menu, current Space: / });
  if (name.getAttribute('aria-expanded') !== 'true') await user.click(name);
  return within(screen.getByRole('group', { name: 'Space menu' }));
}

/** The chooser with the pictures of the layouts, from the link in the Control Centre (/spaces?chooser=1). */
export async function openSpaceChooser(user: UserEvent) {
  await user.click(screen.getByRole('button', { name: 'Control centre' }));
  await user.click(await screen.findByRole('link', { name: /^Spaces: / }));
  return within(await screen.findByRole('dialog', { name: 'Spaces' }));
}
