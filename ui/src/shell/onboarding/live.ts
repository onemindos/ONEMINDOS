// SPDX-License-Identifier: Apache-2.0
// Shapes shared by the live parts of setup (Atlas v1): the real basemap slot, and the real states the
// wizard shows as they happen. Everything here comes from the box; nothing is invented for the show.
import type { ReactNode } from 'react';

/** A thing the owner's answers put on the map, placed at the saved place. */
export interface BasemapPin {
  id: string;
  kind: 'box' | 'space' | 'phone';
  label: string;
  /** Its own position (a phone that shared one, with permission). Without it the pin sits at the saved place. */
  at?: { lat: number; lon: number };
}

export interface BasemapProps {
  /** The place the owner named; the map flies there when it changes. */
  location?: { lat: number; lon: number };
  pins: BasemapPin[];
  reduced: boolean;
  /** What to show while the map loads, and in place of it when the tiles cannot be read (then an "Add map data" card). */
  fallback: ReactNode;
  /** Say which one is showing: the box's real tiles, or the drawn stand-in. */
  onStatus: (status: 'real' | 'stand-in') => void;
}

/**
 * The host's real map for the setup pane (the dashboard renders MapLibre GL from the box's PMTiles pack).
 * @onemind/ui draws the fallback itself, so the same component works with or without tiles.
 */
export type SetupBasemap = (props: BasemapProps) => ReactNode;

export type SetupBasemapProps = BasemapProps;

/** Reach from anywhere, as the box reports it now (GET /v1/mesh). */
export interface ReachStatus {
  mode: string;
  control: 'up' | 'down' | 'off';
}

export function reachSentence(r: ReachStatus | undefined): string | undefined {
  if (!r) return undefined;
  if (r.mode === 'off' || r.control === 'off') return 'Reach from anywhere is off on this box. Switch it on in Network.';
  if (r.control === 'up') return 'Reach from anywhere is on, and the box reports its mesh is up.';
  return 'Reach from anywhere is switched on, but the box reports its mesh is not up yet.';
}
