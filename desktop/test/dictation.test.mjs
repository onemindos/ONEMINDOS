// SPDX-License-Identifier: Apache-2.0
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { dictationCard, modelSize, shortcutLabel } from '../src/dictation.js';

const on = { enabled: true, shortcut: 'Control+Shift+Space', accessibility: false, can_open_accessibility: true, box_error: null };
const box = {
  state: 'no_model', message: 'The speech engine is running but no model is chosen. Pick an installed model.', kit: 'speech-kit',
  models: [
    { id: 'base', label: 'Whisper base', size_mb: 142, installed: true, active: false },
    { id: 'turbo', label: 'Whisper turbo', size_mb: 1620, installed: false, active: false },
    { id: 'small', label: 'Whisper small', size_mb: 466, installed: true, active: true },
  ],
};

test('sizes read in MB and GB', () => {
  assert.equal(modelSize(75), '75 MB');
  assert.equal(modelSize(1620), '1.6 GB');
});

test('the shortcut is shown with Mac symbols', () => {
  assert.equal(shortcutLabel('Control+Shift+Space'), '⌃⇧Space');
  assert.equal(shortcutLabel('Alt+D'), '⌥D');
});

test('the card shows the box status and models exactly as the box reported them', () => {
  const c = dictationCard({ ...on, box_status: box });
  assert.equal(c.status, box.message);
  assert.deepEqual(c.models.map((m) => [m.id, m.detail, m.canUse]), [
    ['base', '142 MB · installed', true],
    ['turbo', '1.6 GB · not installed', false],
    ['small', '466 MB · in use', false],
  ]);
  assert.equal(c.kit, 'speech-kit');
});

test('a box with no answer gets an honest line and no made-up models', () => {
  for (const [code, text] of [['no_box', /Pair a box/], ['engine_unavailable', /no speech engine/], ['weird', /did not answer/]]) {
    const c = dictationCard({ ...on, box_status: null, box_error: code });
    assert.match(c.status, text);
    assert.deepEqual(c.models, []);
  }
});

test('accessibility is explained only while dictation is on, on a Mac, and not yet allowed', () => {
  assert.equal(dictationCard({ ...on, box_status: box }).needsAccessibility, true);
  assert.equal(dictationCard({ ...on, accessibility: true, box_status: box }).needsAccessibility, false);
  assert.equal(dictationCard({ ...on, enabled: false, box_status: box }).needsAccessibility, false);
  assert.equal(dictationCard({ ...on, can_open_accessibility: false, box_status: box }).needsAccessibility, false);
  assert.match(dictationCard({ ...on, box_status: box }).accessibilityWhy, /never types until you allow/);
});
