// SPDX-License-Identifier: Apache-2.0
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { applyLook, boxLook, cleanDevice, effectiveScheme } from '../src/look.js';

const set = (accent) => ({ accent, hover: '#111111', text: '#ffffff', soft: '#eeeeee' });
const LOOK = { mode: 'dark', accent_id: 'onemind', accent_name: 'OneMind Red', light: set('#b8141f'), dark: set('#ff6a6f') };

function fakeRoot() {
  const attrs = {};
  const props = {};
  return {
    attrs,
    props,
    style: { fontSize: '', setProperty: (k, v) => (props[k] = v), removeProperty: (k) => delete props[k] },
    setAttribute: (k, v) => (attrs[k] = v),
    removeAttribute: (k) => delete attrs[k],
  };
}

test('the override wins over the box, and the box wins over the computer', () => {
  assert.equal(effectiveScheme('dark', { scheme: 'box' }, false), 'dark');
  assert.equal(effectiveScheme('light', { scheme: 'dark' }, false), 'dark');
  assert.equal(effectiveScheme('dark', { scheme: 'system' }, false), 'light');
  assert.equal(effectiveScheme('system', { scheme: 'box' }, true), 'dark');
  assert.equal(effectiveScheme(undefined, { scheme: 'box' }, false), 'light');
});

test('applies the box accent for the scheme in use, live', () => {
  const root = fakeRoot();
  const r = applyLook(root, LOOK, { scheme: 'box', textScale: 1 }, false);
  assert.deepEqual(r, { scheme: 'dark', accent: '#ff6a6f' });
  assert.equal(root.attrs['data-theme'], 'dark');
  assert.equal(root.props['--om-color-accent'], '#ff6a6f');
  applyLook(root, { ...LOOK, mode: 'light' }, { scheme: 'box', textScale: 1 }, false);
  assert.equal(root.attrs['data-theme'], 'light');
  assert.equal(root.props['--om-color-accent'], '#b8141f');
});

test('system dark mode leaves the CSS media query in charge but still picks the matching accent', () => {
  const root = fakeRoot();
  const r = applyLook(root, { ...LOOK, mode: 'system' }, { scheme: 'system', textScale: 1 }, true);
  assert.equal('data-theme' in root.attrs, false);
  assert.equal(r.scheme, 'dark');
  assert.equal(root.props['--om-color-accent-text'], '#ffffff');
});

test('larger text scales the root font; standard text clears it', () => {
  const root = fakeRoot();
  applyLook(root, LOOK, { scheme: 'box', textScale: 1.3 }, false);
  assert.equal(root.style.fontSize, '130%');
  applyLook(root, LOOK, { scheme: 'box', textScale: 1 }, false);
  assert.equal(root.style.fontSize, '');
});

test('a box with no look keeps the tokens and clears anything applied before', () => {
  const root = fakeRoot();
  applyLook(root, LOOK, { scheme: 'box', textScale: 1 }, false);
  applyLook(root, null, { scheme: 'box', textScale: 1 }, false);
  assert.deepEqual(root.props, {});
  assert.equal('data-theme' in root.attrs, false);
});

test('stored overrides are read back strictly', () => {
  assert.deepEqual(cleanDevice('{"scheme":"dark","textScale":1.15}'), { scheme: 'dark', textScale: 1.15 });
  assert.deepEqual(cleanDevice('{"scheme":"neon","textScale":9}'), { scheme: 'box', textScale: 1 });
  assert.deepEqual(cleanDevice('{nope'), { scheme: 'box', textScale: 1 });
  assert.deepEqual(cleanDevice(null), { scheme: 'box', textScale: 1 });
});

test('the active look is the first reachable box that serves one', () => {
  assert.equal(boxLook([{ reachable: false, appearance: LOOK }, { reachable: true, appearance: null }]), null);
  assert.equal(boxLook([{ reachable: true, appearance: null }, { reachable: true, appearance: LOOK }]), LOOK);
});
