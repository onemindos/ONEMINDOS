// SPDX-License-Identifier: Apache-2.0
import test from 'node:test';
import assert from 'node:assert/strict';
import { briefAge, briefSlot, hint, rows, STATES, submitText } from '../src/barview.js';

const view = (over = {}) => ({
  disc: 'calm', word: 'Calm', reader: 'OneMind. All calm.', box_name: 'Home box', key: 'Control+Space',
  brief: { text: 'Good morning, Zeus. 0 alerts · 0 approvals.', read_at: 1000 }, brief_note: null,
  needs: { text: 'Nothing needs you', active: false }, ai: null, pickup: null, moments: [], ...over,
});

test('the brief shows the box words with their age, or the plain reason there is none', () => {
  assert.deepEqual(briefSlot(view(), 1004), { text: 'Good morning, Zeus. 0 alerts · 0 approvals.', age: 'Read just now', note: false });
  assert.equal(briefAge({ read_at: 1000 }, 1042), 'Read 42 s ago');
  const none = briefSlot(view({ brief: null, brief_note: 'Your box is not reachable, so there is no brief.' }));
  assert.deepEqual(none, { text: 'Your box is not reachable, so there is no brief.', age: '', note: true });
  assert.equal(briefSlot(view({ brief: null })).text, 'No brief yet.');
});

test('rows: Needs you is always there, quiet when empty; the rest appear only when the box has them', () => {
  const calm = rows(view());
  assert.deepEqual(calm.map((r) => r.id), ['needs']);
  assert.equal(calm[0].go, null, 'nothing to open when nothing waits');
  const busy = rows(view({
    needs: { text: '2 decisions are waiting for you', active: true },
    ai: { text: '1 agent active in the last 24 hours', active: true },
    pickup: { text: 'Space Barn on the hub', active: true },
    moments: [1, 2, 3, 4].map((n) => ({ text: `m${n}`, active: true })),
  }));
  assert.deepEqual(busy.map((r) => r.id), ['needs', 'ai', 'pickup', 'moment-0', 'moment-1', 'moment-2']);
  assert.equal(busy[0].go, 'needs');
  assert.ok(busy.slice(1).every((r) => r.go === null), 'only Needs you opens something; nothing here approves');
});

test('the eight states match the nav contract order', () => {
  assert.deepEqual(STATES, ['stopped', 'unreachable', 'listening', 'answering', 'waiting', 'working', 'moving', 'calm']);
});

test('the hint shows the key the person chose, in the platform words', () => {
  assert.equal(hint(view(), 'MacIntel'), 'Enter opens the hub · Esc closes · ⌃Space closes');
  assert.equal(hint(view(), 'Win32'), 'Enter opens the hub · Esc closes · Ctrl+Space closes');
  assert.equal(hint(view({ key: '' }), 'Win32'), 'Enter opens the hub · Esc closes');
});

test('a blank field hands nothing over', () => {
  assert.equal(submitText('  open the barn  '), 'open the barn');
  assert.equal(submitText('   '), '');
  assert.equal(submitText(null), '');
});
