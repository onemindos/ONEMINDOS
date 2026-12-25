// SPDX-License-Identifier: Apache-2.0
// What Home says about the hub. The host decides the state (dashboard/src/data/hubState.ts); Home only
// words it. One line, in one live region, so a screen reader hears one message when the state changes.
import { useState, type ReactNode } from 'react';
import { formatAgo, secondsSince } from '../lib/time';
import type { HomeData, Loadable } from './types';

/** `Loadable.error` of a request nobody answered. The line about the hub speaks for it, not the tile. */
export const NO_ANSWER = 'network';
export const CONNECTING = 'Connecting to your box.';
export const NEVER_HEARD = { lead: 'Your box is not answering.', rest: 'Nothing has loaded yet.' };

export interface HubView {
  /** What is on the screen may be used: the hub answers, or the page is still collecting its first answers. */
  live: boolean;
  /** Silent, and there is nothing to call "last known". */
  neverHeard: boolean;
  /** "6 min ago"; empty when there is no time to tell. */
  ago: string;
  /** The clock the tiles' ages are read on: just after a pause, the moment of the last answer before it. */
  tilesNow: number;
}

export function hubView(hub: HomeData['hub'], now: number): HubView {
  const known = hub.observed_at !== undefined;
  return {
    live: hub.state === 'answering' || hub.state === 'connecting',
    neverHeard: hub.state === 'silent' && !known,
    ago: known ? formatAgo(secondsSince(hub.observed_at!, now)) : '',
    tilesNow: hub.held_at === undefined ? now : Date.parse(hub.held_at),
  };
}

/** What Home may not claim yet: a list that is not there. One this person may not read is not missing. */
export function notLoaded(l: Loadable<unknown>): boolean {
  return l.state === 'loading' || (l.state === 'error' && l.error !== 'permission_denied');
}

/** The live region: always on the page, empty while there is nothing to say. */
export function HubLine({ state, children }: { state: HomeData['hub']['state']; children?: ReactNode }) {
  const [was, setWas] = useState(state);
  const [back, setBack] = useState(false);
  if (was !== state) {
    setWas(state);
    setBack(state === 'answering' && was === 'silent');
  }
  return (
    <span role="status">
      {children}
      {back && !children && <span className="om-visually-hidden">Your box is answering again. </span>}
    </span>
  );
}
