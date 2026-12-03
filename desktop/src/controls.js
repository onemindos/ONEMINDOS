// SPDX-License-Identifier: Apache-2.0
// The popover's top bar (Lane H, H5a): box and path, mode chip, Needs you, search, Stop. Pure
// functions only, so node --test can check the words and the rules; app.js draws them. The words match
// the hub and the phone (dashboard shell/modes, shell/stop; phone G1).

import { needsYou, pathBadge } from './format.js';

export const MODE_LABELS = { calm: 'Calm', focus: 'Focus', away: 'Away', night: 'Night', ops: 'Ops', omni: 'Omni' };
/** What an owner may choose here. Omni lasts thirty minutes and needs a passkey, so it is hub-only. */
export const MODE_CHOICES = ['calm', 'focus', 'away', 'night', 'ops'];

/** The mode chip: label, and whether this person may change it. `null` when the box reports no mode. */
export function modeChip(st, owner) {
  if (!st || !st.mode) return null;
  return {
    text: MODE_LABELS[st.mode] || st.mode,
    mode: st.mode,
    editable: owner === true,
    title: owner === true ? 'Choose the mode of your box' : 'The mode of your box. Only an owner changes it.',
    // Omni is shown but never offered: it needs a passkey on the hub.
    choices: MODE_CHOICES.map((id) => ({ id, text: MODE_LABELS[id], selected: id === st.mode })),
  };
}

export const STOP_SCOPES = [
  { id: 'everything', text: 'Everything', note: 'Blocks AI agents and holds waiting approvals.' },
  { id: 'agents', text: 'AI agents', note: 'Agents cannot act until you resume.' },
  { id: 'physical', text: 'Physical outputs', note: 'Nothing that moves or switches in the real world runs.' },
  { id: 'network', text: 'Network', note: 'Holds network changes the box would make.' },
];

export const STOP_DURATIONS = [
  { id: '15m', text: '15 minutes' },
  { id: '1h', text: '1 hour' },
  { id: 'until_resumed', text: 'Until I resume' },
];

export const STOP_DEFAULT = { scope: 'everything', duration: '1h' };

/** The sentence the confirm sheet shows: what stops, for how long, and how it ends. */
export function stopConsequence(scope, duration) {
  const s = STOP_SCOPES.find((x) => x.id === scope);
  const d = STOP_DURATIONS.find((x) => x.id === duration);
  if (!s || !d) return '';
  const ends = duration === 'until_resumed' ? 'It stays on until you resume it on your hub, which asks for your passkey.' : `It lifts by itself after ${d.text}, or sooner if you resume it on your hub.`;
  return `${s.text}: ${s.note} ${ends}`;
}

/** Errors only these controls can meet, in plain words. */
export function controlError(code) {
  const map = {
    permission_denied: 'Only an owner can do that.',
    invalid_stop: 'That Stop choice is not valid.',
    invalid_mode: 'That mode cannot be set from here. Use the hub for Omni.',
    invalid_query: 'Type a word or two to search for.',
    link_refused: 'That result cannot be opened here.',
    hub_needs_join: 'Join this box with its link first. Search opens the hub window.',
  };
  return map[code] || null;
}

/**
 * What the bar shows for one box. `needs` counts approvals and open alerts (Needs you), so the pill
 * appears only when something waits. The path dot is green on the home network, amber on the mesh and
 * red when the box does not answer.
 */
export function barModel(b, owner) {
  const st = b.status;
  const online = !!(st && st.reachable);
  const path = pathBadge(b);
  const tone = !st ? 'neutral' : !online ? 'bad' : path ? path.tone : 'ok';
  return {
    name: (st && st.name) || b.name,
    dot: tone,
    path: path ? path.text : online ? 'Home network' : '',
    pathTitle: path ? path.title : '',
    online,
    needs: online ? needsYou(st).count : 0,
    mode: online ? modeChip(st, owner) : null,
  };
}

/** The next box when the name is clicked, so a second box is reachable from the same bar. */
export function nextBox(boxes, i) {
  return boxes.length ? (i + 1) % boxes.length : 0;
}
