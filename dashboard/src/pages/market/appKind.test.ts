// SPDX-License-Identifier: Apache-2.0
import { expect, it } from 'vitest';
import { marketAppKind } from './appKind';

it('labels only kinds the hub has identified', () => {
  const builtIn = new Set(['photos']);
  expect(marketAppKind({ id: 'photos' }, builtIn)).toBe('OneMind');
  expect(marketAppKind({ id: 'vaultwarden' }, builtIn)).toBe('Self-hosted');
  expect(marketAppKind({ id: 'vaultwarden' }, undefined)).toBeUndefined();
  expect(marketAppKind({ id: 'workbench', custom_source: { url: 'https://git.example.org/apps', ref: 'main', commit: 'a'.repeat(40), revision: 1 } }, undefined)).toBe('Your own');
});
