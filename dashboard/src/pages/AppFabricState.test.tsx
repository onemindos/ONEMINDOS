// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import { AppStateList } from './AppFabricState';

const row = { app: 'immich', node: 'pi5', state: 'needs_attention' as const, version: '1.2.0', update_available: true,
  risk: 'write', revision: 2, drift: ['wrong_node'], updated_at: '2026-12-02T10:00:00Z' };

it('names the machine, the state and the drift, and says nothing was changed', () => {
  render(<AppStateList nameFor={() => 'Pi-garage'} view={{ source: 'kv', items: [row], reason: '' }} />);
  expect(screen.getByText('Needs attention')).toBeVisible();
  expect(screen.getByText('Update available')).toBeVisible();
  expect(screen.getByText(/on Pi-garage/)).toBeVisible();
  expect(screen.getByText(/runs on a machine you did not pick/)).toBeVisible();
  expect(screen.getByText(/Nothing was changed/)).toBeVisible();
});

it('says when it reads the box database instead of the shared copy, and has an honest empty state', () => {
  const { rerender } = render(<AppStateList nameFor={(id) => id} view={{ source: 'local', items: [row], reason: 'NATS is not connected' }} />);
  expect(screen.getByText(/NATS is not connected/)).toBeVisible();
  rerender(<AppStateList nameFor={(id) => id} view={{ source: 'kv', items: [], reason: '' }} />);
  expect(screen.getByText(/No app has an approved state yet/)).toBeVisible();
});
