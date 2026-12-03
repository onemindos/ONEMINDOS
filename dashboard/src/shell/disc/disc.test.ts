// SPDX-License-Identifier: Apache-2.0
import { expect, it } from 'vitest';
import { DISC_READER, DISC_SENTENCE, DISC_STATES, DISC_WORD, pickDisc } from './disc';

const live = { stopped: false, reachable: true, waiting: false };

it('is calm when nothing applies and offline when the box is silent', () => {
  expect(pickDisc(live)).toBe('calm');
  expect(pickDisc({ ...live, reachable: false })).toBe('unreachable');
});

it('follows the fixed priority, one state at a time', () => {
  const all = { stopped: true, reachable: false, listening: true, answering: true, waiting: true, working: true, moving: true };
  const seen: string[] = [];
  const s = { ...all };
  for (const clear of ['stopped', 'reachable', 'listening', 'answering', 'waiting', 'working'] as const) {
    seen.push(pickDisc(s));
    (s as Record<string, boolean>)[clear] = clear === 'reachable';
  }
  seen.push(pickDisc(s));
  expect(seen).toEqual(['stopped', 'unreachable', 'listening', 'answering', 'waiting', 'working', 'moving']);
});

it('a stop wins even when the box cannot be reached', () => {
  expect(pickDisc({ ...live, stopped: true, reachable: false })).toBe('stopped');
});

it('has words for every state, and none of them is a number', () => {
  expect(DISC_STATES).toHaveLength(8);
  for (const s of DISC_STATES) {
    expect(DISC_WORD[s]).toMatch(/^[A-Z][A-Za-z ]+$/);
    expect(DISC_READER[s]).toMatch(/^[A-Z]/);
    expect(DISC_SENTENCE[s]).not.toMatch(/\d/);
  }
});
