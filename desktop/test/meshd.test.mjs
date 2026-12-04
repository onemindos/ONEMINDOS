// SPDX-License-Identifier: Apache-2.0
// The Settings row of the built-in mesh client (src/format.js meshdRow, src-tauri/src/meshd.rs).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { errorText, meshdRow, meshSteps } from '../src/format.js';

const joined = { id: 'b1', name: 'Home box', mesh_control: 'https://control.onemind.internal:8444', meshd_on: true, status: { name: 'Home box' } };
const status = (state, extra = {}) => ({ state, box_id: 'b1', ip: null, reason: null, bundled: true, ...extra });

test('not paired: an honest empty state and no switch', () => {
  const r = meshdRow({ state: 'off', bundled: true }, []);
  assert.equal(r.state, 'unpaired');
  assert.match(r.text, /Not paired/);
  assert.equal(r.disabled, true);
  assert.equal(r.box, null);
});

test('a build without the sidecar says so', () => {
  const r = meshdRow({ state: 'off', bundled: false }, [joined]);
  assert.equal(r.state, 'absent');
  assert.equal(r.disabled, true);
});

test('a box that never joined the mesh: off, switch disabled, says how to join', () => {
  const r = meshdRow(status('off', { box_id: null }), [{ id: 'b1', name: 'Home box' }]);
  assert.equal(r.state, 'not_joined');
  assert.match(r.text, /Ask your box/);
  assert.equal(r.disabled, true);
});

test('off, connecting, connected and error from the real state', () => {
  const off = meshdRow(status('off', { box_id: null }), [joined]);
  assert.deepEqual([off.state, off.on, off.disabled, off.box.id], ['off', false, false, 'b1']);
  const c = meshdRow(status('connecting'), [joined]);
  assert.deepEqual([c.state, c.on, c.tone], ['connecting', true, 'warn']);
  assert.match(c.text, /Connecting to Home box/);
  assert.equal(meshdRow(status('starting'), [joined]).text, c.text);
  const ok = meshdRow(status('connected', { ip: '100.64.0.7' }), [joined]);
  assert.deepEqual([ok.state, ok.on, ok.tone], ['connected', true, 'ok']);
  assert.equal(ok.text, 'Connected to Home box (100.64.0.7).');
  const err = meshdRow(status('error', { reason: 'mesh_key_refused' }), [joined]);
  assert.deepEqual([err.state, err.on, err.tone], ['error', false, 'bad']);
  assert.equal(err.text, `Error: ${errorText('mesh_key_refused')}`);
  const nk = meshdRow(status('needs_key'), [joined]);
  assert.match(nk.text, /Ask your box/);
  assert.equal(meshdRow(status('stopped'), [joined]).on, false);
});

test('the row follows the box the client runs for, never another box', () => {
  const other = { id: 'b2', name: 'Cabin', mesh_control: 'https://c.example:8444' };
  const r = meshdRow(status('connected', { box_id: 'b2', ip: '100.64.0.9' }), [joined, other]);
  assert.equal(r.box.id, 'b2');
  assert.match(r.text, /Connected to Cabin/);
  // Running for a box that is gone (unpaired): the row shows the remaining box as off.
  const gone = meshdRow(status('connected', { box_id: 'b9' }), [joined]);
  assert.deepEqual([gone.box.id, gone.state, gone.on], ['b1', 'off', false]);
});

test('every reason the client can give has plain words', () => {
  for (const code of ['meshd_off', 'meshd_connecting', 'meshd_needs_key', 'meshd_error', 'meshd_not_bundled', 'meshd_not_joined', 'meshd_start_failed', 'meshd_proxy_invalid', 'mesh_state_dir', 'mesh_ca_file', 'mesh_start_failed', 'mesh_proxy_failed', 'mesh_control_error', 'mesh_box_unknown']) {
    assert.notEqual(errorText(code), 'Something went wrong.', code);
  }
});

test('with the built-in client the join steps need no Tailscale app', () => {
  const m = meshSteps({ mesh: 'on', control: 'up', devices: [], ready: [], client_found: false, builtin: true });
  assert.equal(m.next, 'ask');
  assert.match(m.steps[1].detail, /Built into this app/);
  assert.equal(m.steps[1].done, true);
  assert.equal(meshSteps({ mesh: 'on', control: 'up', devices: [], ready: [], client_found: false }).next, 'client');
});
