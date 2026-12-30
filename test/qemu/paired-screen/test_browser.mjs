// SPDX-License-Identifier: Apache-2.0
import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import { allow, endpoint, ready } from './browser.mjs';

test('only the armed first in-context wizard navigation GET passes', () => {
  const doc = { isBlocked: true, context: 'page', navigation: 'nav', redirectCount: 0,
    request: { method: 'GET', url: 'http://127.0.0.1:18080/' } };
  assert.equal(allow(doc, 0, 'page', true), true);
  assert.equal(allow(doc, 1, 'page', true), false);
  assert.equal(allow(doc, 0, 'page', false), false);
  for (const event of [
    { ...doc, navigation: null }, { ...doc, context: 'other' }, { ...doc, isBlocked: false },
    { ...doc, redirectCount: 1 }, { ...doc, request: { ...doc.request, method: 'POST' } },
    { ...doc, request: { ...doc.request, url: 'https://example.invalid/' } },
    { ...doc, request: { ...doc.request, url: 'http://127.0.0.1:18080/setup' } },
  ]) assert.equal(allow(event, 0, 'page', true), false);
});

test('only boolean landmark evidence and a private driver endpoint are accepted', () => {
  assert.equal(ready({ type: 'boolean', value: true }), true);
  assert.equal(ready({ type: 'boolean', value: false }), false);
  assert.equal(ready({ type: 'string', value: 'true' }), false);
  assert.equal(endpoint('ws://127.0.0.1:18082/session/fake'), 'ws://127.0.0.1:18082/session/fake');
  for (const url of ['ws://127.0.0.1:18081/session/fake', 'ws://example.invalid:18082/session/fake',
    'ws://127.0.0.1:18082/session/fake?unsafe=1', 'ws://user@127.0.0.1:18082/session/fake']) {
    assert.throws(() => endpoint(url));
  }
});
