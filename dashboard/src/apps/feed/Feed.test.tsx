// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';
import { Feed } from './Feed';

afterEach(() => vi.unstubAllGlobals());

it('reads recent audit events and applies real kind, place and node filters', async () => {
  const requests: URL[] = [];
  vi.stubGlobal('fetch', vi.fn(async (input: string) => {
    const url = new URL(input);
    requests.push(url);
    const body = url.pathname === '/v1/audit/verify' ? { head: { seq: 251 } }
      : [{ seq: 250, ts: '2026-12-01T16:00:00Z', event: url.searchParams.get('event') || 'work.created' }];
    return new Response(JSON.stringify(body), { headers: { 'Content-Type': 'application/json' } });
  }));
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'),
    knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}>
    <Feed />
  </SessionProvider></MemoryRouter>);
  const user = userEvent.setup();
  expect(await screen.findByText(/work.created/)).toBeVisible();
  await user.type(screen.getByLabelText('Kind'), 'work.finished');
  await user.type(screen.getByLabelText('Place ID'), 'studio');
  await user.type(screen.getByLabelText('Node ID'), 'edge_a');
  await user.click(screen.getByRole('button', { name: 'Apply filters' }));
  expect(await screen.findByText(/work.finished/)).toBeVisible();
  const query = requests.filter((url) => url.pathname === '/v1/audit/events').at(-1)?.searchParams;
  expect(Object.fromEntries(query ?? [])).toMatchObject({
    event: 'work.finished', place_id: 'studio', node_id: 'edge_a', after_seq: '51', limit: '200',
  });
});
