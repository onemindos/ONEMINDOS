// SPDX-License-Identifier: Apache-2.0
// "How is the hub?", answered in one place. Every Home and "Installed" read this one answer; none of
// them works it out from a date. It looks at what became of the questions the page asked:
//   connecting  the page has just loaded, or was just woken, and waits for its first answers (at most 10 s)
//   answering   the hub answers
//   late        the hub answers, but a list on the screen is long overdue
//   silent      nobody answered, or ten seconds passed without any answer
// In plain words: "Honest state" in ui/src/home/README.md.
import type { HubState } from '@onemind/ui';
import { ApiError } from '../api/types';
import { STALE_AFTER_S } from '../lib/time';

/** The longest the page may say "connecting", and the longest it waits for an answer. */
export const CONNECT_MS = 10_000;
/** Home says nothing about connecting before this. */
export const QUIET_MS = 1_000;
/** The clock ticks every second. A gap this long means the machine slept or the browser held the page. */
export const PAUSE_MS = 5_000;

/**
 * True when nobody answered: no connection, or the proxy in front of a stopped hub said so (a bare 502, 503
 * or 504). An error the hub wrote itself, a refusal included, is an answer.
 */
export function noAnswer(e: ApiError | undefined): boolean {
  if (!e) return false;
  return e.code === 'network' || (e.code === 'unknown' && [502, 503, 504].includes(e.status));
}

/** What became of the requests for one list (ms on the steady clock, lib/steadyClock.ts). */
export interface Asked {
  /** The last time the hub answered, with the list or with an error of its own. */
  answeredAt?: number;
  /** The last time a request ended without an answer. */
  missedAt?: number;
  /** When the oldest request still without an answer was sent. */
  waitingSince?: number;
  /** When the list on the screen was fetched. */
  fetchedAt?: number;
  /** How often the page asks for it. */
  everyMs: number;
}

/** Since when the page has been asking, and whether that began after a pause. */
export interface Watch {
  now: number;
  since: number;
  woke: boolean;
}

export function latest(times: Array<number | undefined>): number | undefined {
  const known = times.filter((t): t is number => t !== undefined);
  return known.length ? Math.max(...known) : undefined;
}

export function hubState({ now, since, woke }: Watch, lists: Asked[]): HubState {
  const heard = latest(lists.map((l) => l.answeredAt));
  const missed = latest(lists.map((l) => l.missedAt));
  // After a load every list has its say first; after a pause the next answer is enough.
  const settled = woke ? heard !== undefined && heard >= since : lists.every((l) => l.answeredAt !== undefined || l.missedAt !== undefined);
  if (!settled && now - since < CONNECT_MS) return 'connecting';
  if (heard === undefined || heard < since) return 'silent';
  if (missed !== undefined && missed > heard) return 'silent';
  const unanswered = (l: Asked) => {
    if (l.waitingSince === undefined) return false;
    const from = Math.max(l.waitingSince, since);
    return now - from >= CONNECT_MS && heard < from;
  };
  if (lists.some(unanswered)) return 'silent';
  const overdue = (l: Asked) => l.fetchedAt !== undefined && now - Math.max(l.fetchedAt, since) >= l.everyMs + STALE_AFTER_S * 1000;
  return lists.some(overdue) ? 'late' : 'answering';
}
