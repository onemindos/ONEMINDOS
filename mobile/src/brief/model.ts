// SPDX-License-Identifier: Apache-2.0
// The brief and the moments rail on the phone (ONEMIND-EXPERIENCE §2.4 and §2.8). Pure rules only, so the
// OneMind sheet (G1l), the Brief screen and the widgets all word the same box facts the same way.
import type { BriefSection, LegacyBriefing, Moment, MomentList } from '@onemind/sdk';
import type { RootParams } from '../nav';
import type { Tone } from '../ui/bits';
import { formatAgo, secondsSince } from '../lib/time';

/** A phone screen a box link opens. Links the phone has no screen for stay plain text, never a fake door. */
export type PhoneTarget =
  | { name: 'Tabs'; params: { screen: 'Approvals' } }
  | { name: 'BuiltinApp'; params: RootParams['BuiltinApp'] }
  | { name: 'Inbox' | 'Activity' | 'Backups' | 'OsUpdates' | 'Agents' | 'Nodes'; params?: undefined };

const SCREENS: Record<string, PhoneTarget> = {
  '/approvals': { name: 'Tabs', params: { screen: 'Approvals' } },
  '/alerts': { name: 'Inbox' },
  '/feed': { name: 'Activity' },
  '/backups': { name: 'Backups' },
  '/updates': { name: 'OsUpdates' },
  '/agents': { name: 'Agents' },
  '/machines': { name: 'Nodes' },
};

/** Map a box link (`href` in the brief or a moment) to the phone screen that shows the same thing. */
export function phoneTarget(href: string | null | undefined): PhoneTarget | null {
  if (!href) return null;
  const path = href.split(/[?#]/)[0] ?? '';
  const screen = SCREENS[path];
  if (screen) return screen;
  const record = /^\/apps\/([a-z][a-z0-9_]{0,39})\/records\/([0-9a-f-]{36})$/.exec(path);
  if (record?.[1] && record[2]) return { name: 'BuiltinApp', params: { id: record[1], recordId: record[2] } };
  const app = /^\/apps\/([a-z][a-z0-9_]{0,39})$/.exec(path);
  return app?.[1] ? { name: 'BuiltinApp', params: { id: app[1] } } : null;
}

export const SECTION_TONE: Record<BriefSection['state'], Tone> = {
  ok: 'ok', attention: 'warn', empty: 'neutral', unavailable: 'bad', not_set_up: 'neutral',
};

/** Words, not colour alone (principle 9). */
export const SECTION_WORD: Record<BriefSection['state'], string> = {
  ok: 'All good', attention: 'Needs a look', empty: 'Nothing new', unavailable: 'Could not read', not_set_up: 'Not set up',
};

/** Why the brief is plain facts, said once at the top. Null when Legacy worded it or simply was not asked. */
export function plainFactsNote(brief: Pick<LegacyBriefing, 'legacy' | 'worded_by'>, asked: boolean): string | null {
  if (brief.legacy === 'not_set_up') return 'Legacy is not set up, so this brief is the plain facts.';
  if (asked && brief.worded_by === 'rules') return 'Legacy could not word it just now, so this brief is the plain facts.';
  return null;
}

/** "read 2 min ago" from a box time, or null when the source gave no time. */
export function ageOf(asOf: string | null | undefined, now: number): string | null {
  if (!asOf) return null;
  const seconds = secondsSince(asOf, now);
  return seconds === null ? null : formatAgo(seconds);
}

export const MOMENT_WORD: Record<Moment['class'], string> = { attention: 'Needs a look', timely: 'Soon', info: 'For you' };
export const MOMENT_TONE: Record<Moment['class'], Tone> = { attention: 'warn', timely: 'info', info: 'neutral' };
const MODE_NAME: Record<MomentList['mode'], string> = {
  calm: 'Calm', focus: 'Focus', away: 'Away', night: 'Night', ops: 'Ops', omni: 'Omni',
};

/** The rail never shows more than five, whatever a box sends (the box already caps it). */
export const RAIL_MAX = 5;

/** The line under the rail that says what the mode is holding back, so a quiet rail is never a mystery. */
export function heldNote(list: Pick<MomentList, 'mode' | 'held' | 'more'>): string | null {
  const parts: string[] = [];
  if (list.held > 0) parts.push(`${MODE_NAME[list.mode]} is holding ${list.held} ${list.held === 1 ? 'card' : 'cards'}.`);
  if (list.more > 0) parts.push(`${list.more} more after these.`);
  return parts.length ? parts.join(' ') : null;
}

/** The brief's time of day for a local notification title; the lock screen shows only this line. */
export function briefTitle(period: 'morning' | 'evening'): string {
  return `Your ${period} brief is ready`;
}
