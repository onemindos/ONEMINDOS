// SPDX-License-Identifier: Apache-2.0
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { barModel, controlError, MODE_CHOICES, modeChip, nextBox, STOP_DEFAULT, STOP_DURATIONS, STOP_SCOPES, stopConsequence } from '../src/controls.js';

const up = { reachable: true, name: 'Home box', mode: 'focus', pending: [{ id: 'a1', kind: 'app.install' }], alerts: [{ id: 'x', severity: 'warning', title: 't', state: 'open' }] };

test('the mode chip is shown only when the box reports a mode, and edited only by an owner', () => {
  assert.equal(modeChip({}, true), null);
  assert.equal(modeChip(null, true), null);
  const c = modeChip(up, true);
  assert.equal(c.text, 'Focus');
  assert.equal(c.editable, true);
  assert.equal(modeChip(up, false).editable, false);
  assert.equal(modeChip(up, null).editable, false, 'unknown role is read-only');
  assert.deepEqual(c.choices.filter((x) => x.selected).map((x) => x.id), ['focus']);
});

test('Omni is never offered from the popover', () => {
  assert.ok(!MODE_CHOICES.includes('omni'));
  const c = modeChip({ mode: 'omni' }, true);
  assert.equal(c.text, 'Omni');
  assert.equal(c.choices.length, 5);
  assert.ok(c.choices.every((x) => !x.selected && x.id !== 'omni'));
});

test('the Stop sheet names the scope, the time and how it ends', () => {
  assert.equal(STOP_DEFAULT.scope, 'everything');
  for (const s of STOP_SCOPES) for (const d of STOP_DURATIONS) assert.ok(stopConsequence(s.id, d.id).startsWith(s.text), `${s.id} ${d.id}`);
  assert.match(stopConsequence('everything', 'until_resumed'), /passkey/);
  assert.match(stopConsequence('agents', '15m'), /15 minutes/);
  assert.equal(stopConsequence('kitchen', '1h'), '');
  assert.equal(stopConsequence('everything', '2h'), '');
});

test('every Stop scope the sheet offers is one the gateway accepts', () => {
  // routers/stop.py CATEGORIES, plus "everything".
  const gateway = new Set(['everything', 'agents', 'actions', 'apps', 'machines', 'sessions', 'tokens', 'network', 'physical']);
  for (const s of STOP_SCOPES) assert.ok(gateway.has(s.id), s.id);
});

test('the bar counts Needs you and colours the path dot', () => {
  const home = barModel({ id: 'b', name: 'x', status: up }, true);
  assert.equal(home.name, 'Home box');
  assert.equal(home.needs, 2);
  assert.equal(home.dot, 'ok');
  assert.equal(home.mode.text, 'Focus');
  const mesh = barModel({ id: 'b', name: 'x', mesh_url: 'https://m', route: 'mesh', status: up }, true);
  assert.equal(mesh.dot, 'warn');
  assert.equal(mesh.path, 'Mesh');
  const down = barModel({ id: 'b', name: 'Saved name', status: { ...up, reachable: false } }, true);
  assert.equal(down.dot, 'bad');
  assert.equal(down.needs, 0, 'an unreachable box reports nothing: no stale count');
  assert.equal(down.mode, null);
  assert.equal(barModel({ id: 'b', name: 'x', status: null }, null).dot, 'neutral');
  assert.equal(barModel({ id: 'b', name: 'x', status: { ...up, pending: [], alerts: [] } }, true).needs, 0);
});

test('the name cycles through the boxes', () => {
  assert.equal(nextBox([], 0), 0);
  assert.equal(nextBox([1], 0), 0);
  assert.equal(nextBox([1, 2, 3], 2), 0);
  assert.equal(nextBox([1, 2, 3], 0), 1);
});

test('control errors are plain words and unknown codes fall through', () => {
  assert.match(controlError('permission_denied'), /owner/);
  assert.equal(controlError('weird'), null);
});
