// SPDX-License-Identifier: Apache-2.0
// P1: turns what the phone already knows about the box into the disc's signals (pure, tested without React).
import type { Action, AlertRecord, ApiError, KillSwitch } from '../api/types';
import { isPending } from '../lib/approvals';
import type { DiscBusState } from './discBus';
import type { DiscMode, DiscSignals } from './discState';

/** The kinds of Stop the box may report (core/onemind_core/routers/stop.py): only `active` ones count. */
export interface StopRow {
  id?: string;
  active: boolean;
  scope?: { kind: string; id?: string | null };
}

/** `GET /v1/instance/mode` (C10), only the fields the disc reads. Declared here so this works before #1532 lands its own type. */
export interface ModeState {
  mode: string;
  expires_at?: string | null;
  previous_mode?: string | null;
}

/** Agent work in flight: an agent asked, a person (or a rule) said yes, and it has not finished. */
export function agentTasks(actions: Action[] | undefined): Action[] {
  return (actions ?? []).filter((a) => a.requested_by?.kind === 'agent' && (a.state === 'accepted' || a.state === 'dispatched'));
}

/** What waits for the person: a decision, or an open alert that is serious. Warnings and info stay in Inbox. */
export function somethingWaits(actions: Action[] | undefined, alerts: AlertRecord[] | undefined): boolean {
  return (actions ?? []).some(isPending) || (alerts ?? []).some((a) => a.state === 'open' && a.severity === 'critical');
}

/** The phone could not reach the box on any path: the last refresh failed at the network, not at the box. */
export function unreachable(error: ApiError | undefined): boolean {
  return error?.code === 'network';
}

/** An Omni that has run out reads as the mode before it, as the hub does. */
export function modeNow(state: ModeState | undefined, nowMs: number): DiscMode | undefined {
  if (!state) return undefined;
  if (state.mode !== 'omni') return state.mode as DiscMode;
  const ends = state.expires_at ? Date.parse(state.expires_at) : NaN;
  return Number.isFinite(ends) && ends > nowMs ? 'omni' : ((state.previous_mode ?? 'calm') as DiscMode);
}

export interface BoxReads {
  actions?: Action[];
  alerts?: AlertRecord[];
  error?: ApiError;
  kill?: KillSwitch;
  stops?: StopRow[];
  mode?: ModeState;
}

export function discSignals(box: BoxReads, bus: Pick<DiscBusState, 'listening' | 'answering' | 'movingIn'>, nowMs: number): DiscSignals {
  return {
    stopActive: box.kill?.on === true || (box.stops ?? []).some((s) => s.active),
    reachable: !unreachable(box.error),
    listening: bus.listening,
    answering: bus.answering,
    waiting: somethingWaits(box.actions, box.alerts),
    aiWorking: agentTasks(box.actions).length > 0,
    movingIn: bus.movingIn,
    mode: modeNow(box.mode, nowMs),
  };
}

/** The Stop in the box's words, for the screen reader and the state sheet. */
export function stopLabel(box: Pick<BoxReads, 'kill' | 'stops'>): string | undefined {
  const active = (box.stops ?? []).filter((s) => s.active);
  const first = active[0];
  if (first?.scope) return first.scope.kind === 'everything' ? 'Everything' : first.scope.kind === 'category' ? `${first.scope.id ?? 'a kind of thing'}` : first.scope.id ?? first.scope.kind;
  return box.kill?.on ? 'AI agents' : undefined;
}
