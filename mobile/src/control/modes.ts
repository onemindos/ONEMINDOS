// SPDX-License-Identifier: Apache-2.0
// G1d: the hub mode (C10, core/onemind_core/routers/desktop_mode.py) on the phone. The labels and one-line hints match
// the hub's mode sheet (dashboard/src/shell/modes). A mode is a shared display setting of the box: it changes no
// action, data or approval rule. Anyone signed in reads it; only the owner changes it; Omni asks for a passkey.
import { OP, type Features } from '../api/client';
import type { HubMode, ModeState, Principal } from '../api/types';

export const MODES: HubMode[] = ['calm', 'focus', 'away', 'night', 'ops', 'omni'];

export const MODE_LABELS: Record<HubMode, string> = {
  calm: 'Calm', focus: 'Focus', away: 'Away', night: 'Night', ops: 'Ops', omni: 'Omni',
};

export const MODE_HINTS: Record<HubMode, string> = {
  calm: 'Everyday view', focus: 'Focused work', away: 'Away from your place',
  night: 'Dim the desktop', ops: 'Operations view', omni: 'Emergency display · 30 minutes',
};

/** The mode in force now. An Omni whose half hour has run out reads as the mode before it, as the hub does. */
export function effectiveMode(state: ModeState | undefined, nowMs: number): HubMode | undefined {
  if (!state) return undefined;
  if (state.mode !== 'omni') return state.mode;
  const ends = state.expires_at ? Date.parse(state.expires_at) : NaN;
  return Number.isFinite(ends) && ends > nowMs ? 'omni' : state.previous_mode ?? 'calm';
}

/** Whole minutes of Omni left (rounded up), or undefined when Omni is not on. */
export function omniMinutesLeft(state: ModeState | undefined, nowMs: number): number | undefined {
  if (effectiveMode(state, nowMs) !== 'omni' || !state?.expires_at) return undefined;
  return Math.max(1, Math.ceil((Date.parse(state.expires_at) - nowMs) / 60_000));
}

/**
 * - `unsupported`: the box does not serve the mode route;
 * - `read`: the mode is shown, but only the owner may change it;
 * - `owner`: the mode can be changed from the phone.
 */
export type ModeAccess = 'unsupported' | 'read' | 'owner';

export function modeAccess(principal: Principal | undefined, features: Features): ModeAccess {
  if (!features.has(OP.mode)) return 'unsupported';
  return principal?.kind === 'person' && principal.role === 'owner' && features.has(OP.modeSet) ? 'owner' : 'read';
}
