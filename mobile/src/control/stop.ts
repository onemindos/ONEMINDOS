// SPDX-License-Identifier: Apache-2.0
// G1c: the phone's Stop (C9 scoped software Stop, core/onemind_core/routers/stop.py). The words and rules match the
// hub's Stop page (dashboard/src/pages/StopHolds.tsx): only the owner may apply or release a Stop, applying is never
// one tap (it is a two-second hold), and releasing asks for the owner's passkey on the hub's side.
import { OP, type Features } from '../api/client';
import type { GeoSite, Principal, StopDuration, StopLevel, StopRequest, StopScope, StopView } from '../api/types';

export const LEVELS: Record<StopLevel, { label: string; hint: string }> = {
  pause: { label: 'Pause', hint: 'AI agents stop asking and waiting approvals are held. Rules stay as they are.' },
  freeze: { label: 'Freeze', hint: 'Waiting approvals are denied and running work is halted where the box can.' },
  safe_state: { label: 'Safe state', hint: 'Everything Freeze does, and devices are told to go to their safe position.' },
};

export const DURATIONS: Record<StopDuration, string> = { '15m': '15 minutes', '1h': '1 hour', until_resumed: 'Until I resume' };

/** The kinds of thing the hub accepts for a scoped Stop (CATEGORIES in routers/stop.py), in the hub's words. */
export const CATEGORIES = {
  agents: 'AI agents',
  physical: 'Physical actions',
  actions: 'Requested actions',
  apps: 'Apps',
  machines: 'Machines',
  sessions: 'Other sessions',
  tokens: 'Agent and plugin tokens',
  network: 'Network',
} as const;
export type Category = keyof typeof CATEGORIES;

/** One thing the sheet can stop: everything, a place the box knows, or one kind of thing. */
export interface StopChoice {
  key: string;
  label: string;
  scope: StopScope;
  group: 'everything' | 'place' | 'kind';
}

export const EVERYTHING: StopChoice = { key: 'everything', label: 'Everything', scope: { kind: 'everything' }, group: 'everything' };

/** The places the box really has (its sites and their areas). No site on the box: no place choices. */
export function placeChoices(sites: GeoSite[] | undefined): StopChoice[] {
  const out: StopChoice[] = [];
  for (const site of sites ?? []) {
    out.push({ key: `place:${site.id}`, label: site.name, scope: { kind: 'place', id: site.id }, group: 'place' });
    for (const area of site.areas ?? []) {
      out.push({ key: `place:${area.id}`, label: `${site.name} · ${area.name}`, scope: { kind: 'place', id: area.id }, group: 'place' });
    }
  }
  return out;
}

export function kindChoices(): StopChoice[] {
  return (Object.keys(CATEGORIES) as Category[]).map((id) => ({
    key: `category:${id}`, label: CATEGORIES[id], scope: { kind: 'category', id }, group: 'kind',
  }));
}

/** What the person is told before they hold, so nothing a Stop does (or does not undo) is a surprise. */
export function consequence(choice: StopChoice, level: StopLevel): string {
  const strict = level !== 'pause';
  const id = choice.scope.kind === 'category' ? choice.scope.id : undefined;
  if (id === 'sessions') return 'This signs out every other session. Resume does not sign them back in.';
  if (id === 'tokens') return 'This revokes agent and plugin tokens. Resume does not restore them.';
  if (id === 'apps') return 'This stops the installed apps until you resume.';
  if (id === 'machines') return 'This pauses the machines until you resume.';
  if (choice.scope.kind === 'everything' && strict) {
    return 'This blocks AI agents, denies waiting approvals, signs out other sessions, revokes agent and plugin tokens, stops apps and pauses machines. Resume does not restore sessions or tokens.';
  }
  if (choice.scope.kind === 'everything') return 'This blocks AI agents and holds waiting approvals until you resume.';
  return strict ? 'This denies matching approvals that are waiting and holds new ones.' : 'This holds matching approvals at the box.';
}

export function stopRequest(choice: StopChoice, level: StopLevel, duration: StopDuration): StopRequest {
  return { scope: choice.scope, level, duration };
}

/** How a Stop the box reports reads on the phone; a place id the phone has no name for is shown as it is. */
export function scopeLabel(scope: StopScope, places: StopChoice[]): string {
  if (scope.kind === 'everything') return EVERYTHING.label;
  if (scope.kind === 'category' && scope.id && scope.id in CATEGORIES) return CATEGORIES[scope.id as Category];
  if (scope.kind === 'place') return places.find((p) => p.scope.id === scope.id)?.label ?? `Place ${scope.id ?? ''}`.trim();
  if (scope.kind === 'started_by') return `Started by ${scope.id ?? 'unknown'}`;
  return `${scope.kind.replace('_', ' ')} ${scope.id ?? ''}`.trim();
}

export function activeStops(rows: StopView[] | undefined): StopView[] {
  return (rows ?? []).filter((r) => r.active);
}

/** "3 of 4 confirmed": the box lists every target and whether it confirmed the stop; the phone never rounds up. */
export function confirmation(stop: StopView): { confirmed: number; total: number; all: boolean } {
  const confirmed = stop.targets.filter((t) => t.status === 'confirmed').length;
  return { confirmed, total: stop.targets.length, all: stop.targets.length > 0 && confirmed === stop.targets.length };
}

/**
 * What this sign-in may do with Stop on this box:
 * - `unsupported`: the box does not serve the scoped Stop routes (an older box);
 * - `not-owner`: only the owner may apply or release a Stop (the hub answers 403 to everyone else);
 * - `owner`: the full sheet.
 */
export type StopAccess = 'unsupported' | 'not-owner' | 'owner';

export function stopAccess(principal: Principal | undefined, features: Features): StopAccess {
  if (!features.has(OP.stopList) || !features.has(OP.stopApply)) return 'unsupported';
  return principal?.kind === 'person' && principal.role === 'owner' ? 'owner' : 'not-owner';
}
