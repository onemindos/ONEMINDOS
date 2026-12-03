// SPDX-License-Identifier: Apache-2.0
// The first-run wizard asks the box whether a phone used its pairing code: GET /v1/fabric/join-tickets.
import { expect, it, vi } from 'vitest';
import { HttpApi } from './client';

const pairing = { payload: 'p', code: 'ABCD-EFGH-JKMP', expiresAt: '2030-01-01T00:10:00Z', ticketId: 'tkt_phone' };
const ticket = (extra = {}) => ({ ticket_id: 'tkt_phone', role: 'phone', labels: {}, created_by: 'x', created_at: '2030-01-01T00:00:00Z',
  expires_at: '2030-01-01T00:10:00Z', used_at: null, used_by_node_id: null, revoked: false, ...extra });
const api = (list: unknown[]) => new HttpApi({ token: 'test-only', fetchFn: vi.fn(async () => Response.json(list)) });

it('is false until the box records the code as used, then true', async () => {
  expect(await api([ticket()]).phonePaired(pairing)).toBe(false);
  expect(await api([ticket({ used_at: '2030-01-01T00:03:00Z' })]).phonePaired(pairing)).toBe(true);
});

it('does not count another ticket, a worker ticket or a revoked one', async () => {
  const used = { used_at: '2030-01-01T00:03:00Z' };
  expect(await api([ticket({ ...used, ticket_id: 'other' })]).phonePaired(pairing)).toBe(false);
  expect(await api([ticket({ ...used, role: 'worker' })]).phonePaired(pairing)).toBe(false);
  expect(await api([ticket({ ...used, revoked: true })]).phonePaired(pairing)).toBe(false);
});
