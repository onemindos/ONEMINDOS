// SPDX-License-Identifier: Apache-2.0
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { acceleratorFromEvent, shortcutError, shortcutLabel } from '../src/shortcut.js';

const ev = (code, mods = {}) => ({ code, ctrlKey: false, altKey: false, shiftKey: false, metaKey: false, ...mods });

test('a key press becomes the text Rust saves', () => {
  assert.equal(acceleratorFromEvent(ev('Space', { ctrlKey: true })), 'Control+Space');
  assert.equal(acceleratorFromEvent(ev('KeyK', { altKey: true, metaKey: true })), 'Alt+Super+K');
  assert.equal(acceleratorFromEvent(ev('Digit9', { ctrlKey: true, shiftKey: true })), 'Control+Shift+9');
  assert.equal(acceleratorFromEvent(ev('F12', { metaKey: true })), 'Super+F12');
});

test('typing keys, bare modifiers and odd keys are not taken', () => {
  assert.equal(acceleratorFromEvent(ev('KeyK')), null, 'no modifier');
  assert.equal(acceleratorFromEvent(ev('KeyK', { shiftKey: true })), null, 'Shift alone is typing');
  assert.equal(acceleratorFromEvent(ev('ControlLeft', { ctrlKey: true })), null, 'a modifier by itself');
  assert.equal(acceleratorFromEvent(ev('Enter', { ctrlKey: true })), null);
  assert.equal(acceleratorFromEvent(ev('F13', { ctrlKey: true })), null);
  assert.equal(acceleratorFromEvent({}), null);
});

test('the label uses Mac symbols on a Mac and words elsewhere', () => {
  assert.equal(shortcutLabel('Control+Space', 'MacIntel'), '⌃Space');
  assert.equal(shortcutLabel('Alt+Super+K', 'MacIntel'), '⌥⌘K');
  assert.equal(shortcutLabel('Control+Space', 'Win32'), 'Ctrl+Space');
  assert.equal(shortcutLabel('', 'MacIntel'), 'Off');
});

test('refusals have plain words', () => {
  assert.match(shortcutError('shortcut_taken'), /already uses/);
  assert.equal(shortcutError('nope'), null);
});
