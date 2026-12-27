// SPDX-License-Identifier: Apache-2.0
// Ambient mode (B3, research/ONEMIND-EXPERIENCE.md §3.2; founder 2026-12-02: ON for the Dell's own screen). After a
// quiet spell the box's screen shows a large disc, one plain line, its places and the clock. A wall screen is seen by
// people walking past, so by default it shows no names and no counts; the owner can allow the personal brief line.

/** How long nobody touches the screen before ambient mode starts. */
export const AMBIENT_IDLE_MS = 2 * 60_000;

/** How often the page asks who has the keyboard while a frame inside it holds it (no event tells it then). */
export const FRAME_LOOK_MS = 1000;

const PREF = 'onemind.ambient';
const PRIVATE = 'onemind.ambient.brief';

function read(key: string): string | null {
  try { return window.localStorage.getItem(key); } catch { return null; }
}

/** On by default for the box's own screen; a person's browser elsewhere never goes ambient on its own. */
export function ambientEnabled(kiosk: boolean, pref: string | null = read(PREF)): boolean {
  return kiosk && pref !== 'off';
}

/** The personal brief line (it greets by name and counts) shows only when the owner allowed it on this screen. */
export function briefAllowed(pref: string | null = read(PRIVATE)): boolean {
  return pref === 'on';
}

/** The clock's text in the viewer's own time zone. */
export function clockText(ms: number, locale?: string): { time: string; date: string } {
  const d = new Date(ms);
  return {
    time: d.toLocaleTimeString(locale, { hour: 'numeric', minute: '2-digit' }),
    date: d.toLocaleDateString(locale, { weekday: 'long', month: 'long', day: 'numeric' }),
  };
}
