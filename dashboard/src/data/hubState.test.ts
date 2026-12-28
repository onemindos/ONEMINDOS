// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from 'vitest';
import { ApiError } from '../api/types';
import { hubState, noAnswer, type Asked } from './hubState';

const S = 1000;
const list = (a: Partial<Asked> = {}): Asked => ({ everyMs: 10 * S, ...a });
const got = (t: number, everyMs = 10 * S): Asked => ({ answeredAt: t, fetchedAt: t, everyMs });
const at = (now: number, lists: Asked[], woke?: number) => hubState({ now, since: woke ?? 0, woke: woke !== undefined }, lists);

describe('hubState after a page load', () => {
  it('is connecting until every list has answered or failed, for at most ten seconds', () => {
    const waiting = list({ waitingSince: 0 });
    expect(at(0, [waiting, waiting, waiting])).toBe('connecting');
    expect(at(2 * S, [got(S), waiting, list({ missedAt: S })])).toBe('connecting');
    expect(at(2 * S, [got(S), got(2 * S), got(2 * S)])).toBe('answering');
    expect(at(10 * S, [waiting, waiting, waiting])).toBe('silent');
    // One list never answers, the others do: the hub answers.
    expect(at(10 * S, [got(S), got(S), waiting])).toBe('answering');
  });

  it('is silent as soon as all have failed, and answering again after one answer', () => {
    const missed = list({ missedAt: 200 });
    expect(at(S, [missed, missed, missed])).toBe('silent');
    expect(at(12 * S, [missed, list({ missedAt: 200, answeredAt: 11 * S }), missed])).toBe('answering');
  });

  it('counts a refusal for the role, or any error of the hub itself, as an answer', () => {
    expect(at(S, [list({ answeredAt: 300 }), list({ answeredAt: 300 }), got(400)])).toBe('answering');
  });
});

describe('hubState later on', () => {
  it('is silent when a request failed because nobody answered, and none has answered since', () => {
    expect(at(60 * S, [got(50 * S), got(50 * S), list({ ...got(50 * S), missedAt: 60 * S })])).toBe('silent');
    expect(at(60 * S, [got(60 * S), got(50 * S), list({ ...got(50 * S), missedAt: 59 * S })])).toBe('answering');
  });

  it('is silent when the hub hangs: a request waits ten seconds and nobody answered meanwhile', () => {
    const hangs = list({ ...got(50 * S), waitingSince: 60 * S });
    expect(at(69 * S, [hangs, hangs, got(40 * S, 30 * S)])).toBe('answering');
    expect(at(70 * S, [hangs, hangs, got(40 * S, 30 * S)])).toBe('silent');
  });

  it('is late when one list is long overdue while others answer, never between two ordinary polls', () => {
    expect(at(131 * S, [got(130 * S), got(100 * S, 30 * S), got(130 * S)])).toBe('answering');
    expect(at(140 * S, [got(130 * S), got(80 * S, 30 * S), got(130 * S)])).toBe('late');
  });
});

describe('hubState after a pause', () => {
  const woke = 3600 * S;
  it('asks before it speaks: connecting until the next answer or ten seconds', () => {
    const old = got(5 * S);
    const lost = list({ ...old, missedAt: woke + 10 });
    expect(at(woke, [old, old, old], woke)).toBe('connecting');
    expect(at(woke + 9 * S, [lost, lost, list({ ...old, waitingSince: 6 * S })], woke)).toBe('connecting');
    expect(at(woke + 10 * S, [old, old, old], woke)).toBe('silent');
    // The other two lists are an hour old, but on their way: not late.
    expect(at(woke + S, [got(woke + 500), old, old], woke)).toBe('answering');
  });
});

it('noAnswer: no connection or a bare gateway error, never something the hub said itself', () => {
  expect(noAnswer(new ApiError(0, 'network', 'Failed to fetch'))).toBe(true);
  expect(noAnswer(new ApiError(502, 'unknown', 'HTTP 502'))).toBe(true);
  expect(noAnswer(new ApiError(500, 'unknown', 'HTTP 500'))).toBe(false);
  expect(noAnswer(new ApiError(403, 'permission_denied', 'not for your role'))).toBe(false);
  expect(noAnswer(new ApiError(0, 'unknown', 'The hub returned an invalid list'))).toBe(false);
  expect(noAnswer(undefined)).toBe(false);
});
