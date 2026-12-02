// SPDX-License-Identifier: Apache-2.0
// The rules every small surface keeps (founder, 2026-12-02; docs/learning/app-surfaces.md). They are code, not
// only prose, so a future watch or car screen cannot quietly break them: its tests import these.
export type SurfaceId = 'wear-os' | 'apple-watch' | 'android-auto' | 'carplay';

/** What a person can ask by voice. Approving and stopping are never among them. */
export type VoiceIntent = 'ask' | 'read-brief' | 'read-needs-you' | 'approve' | 'deny' | 'stop' | 'resume';

export const VOICE_NEVER: readonly VoiceIntent[] = ['approve', 'deny', 'stop', 'resume'];

/** Voice never approves or stops: those need a person's hands (a hold on the watch, a step-up on the phone). */
export function voiceMayDo(intent: VoiceIntent): boolean {
  return !VOICE_NEVER.includes(intent);
}

/** Stopping on a watch is a deliberate hold, never a tap. */
export const WATCH_STOP_HOLD_MS = 1500;

export function stopHoldComplete(heldMs: number): boolean {
  return Number.isFinite(heldMs) && heldMs >= WATCH_STOP_HOLD_MS;
}

export interface SurfaceRules {
  /** Which surfaces may put Stop on screen at all. The car never does. */
  stop: 'hold' | 'never';
  /** The surface only reads; it files no request and decides nothing. */
  readOnly: boolean;
  voice: boolean;
}

export const SURFACE_RULES: Record<SurfaceId, SurfaceRules> = {
  'wear-os': { stop: 'hold', readOnly: false, voice: true },
  'apple-watch': { stop: 'hold', readOnly: false, voice: true },
  'android-auto': { stop: 'never', readOnly: true, voice: true },
  carplay: { stop: 'never', readOnly: true, voice: true },
};
