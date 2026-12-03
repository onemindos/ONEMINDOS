// SPDX-License-Identifier: Apache-2.0
// The floating bar's words (Lane H, H1). Pure functions, no page: bar.js draws, the rules live in
// src-tauri/src/bar.rs and disc.rs. Everything here says only what the box reported, with its age.
import { ago } from './format.js';
import { shortcutLabel } from './shortcut.js';

export const STATES = ['stopped', 'unreachable', 'listening', 'answering', 'waiting', 'working', 'moving', 'calm'];

/** "Read 4 s ago" for the brief line; empty when there is no brief. */
export function briefAge(brief, now = Date.now() / 1000) {
  if (!brief) return '';
  const a = ago(brief.read_at, now);
  return a === 'just now' ? 'Read just now' : `Read ${a}`;
}

/** What goes in the brief slot: the box's line, or the plain reason there is none. Never a made-up line. */
export function briefSlot(view, now = Date.now() / 1000) {
  if (view.brief) return { text: view.brief.text, age: briefAge(view.brief, now), note: false };
  return { text: view.brief_note || 'No brief yet.', age: '', note: true };
}

/** The rows under the field, in the design's order. A row the box cannot fill is left out, not faked. */
export function rows(view) {
  const out = [{ id: 'needs', ...view.needs, go: view.needs.active ? 'needs' : null }];
  if (view.ai) out.push({ id: 'ai', ...view.ai, go: null });
  if (view.pickup) out.push({ id: 'pickup', ...view.pickup, go: null });
  for (const [i, m] of (view.moments || []).slice(0, 3).entries()) out.push({ id: `moment-${i}`, ...m, go: null });
  return out;
}

/** The label a screen reader gets for the disc: the state in words. */
export function discLabel(view) {
  return view.reader;
}

/** The footer hint: what the keys do. The key is the person's own choice (changeable in the popover). */
export function hint(view, platform = '') {
  const key = view.key ? ` · ${shortcutLabel(view.key, platform)} closes` : '';
  return `Enter opens the hub · Esc closes${key}`;
}

/** Text of the field to hand over: trimmed, and nothing for a blank. */
export function submitText(value) {
  return String(value || '').trim();
}
