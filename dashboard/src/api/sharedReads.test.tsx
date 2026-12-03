// SPDX-License-Identifier: Apache-2.0
import { render, waitFor } from '@testing-library/react';
import { useEffect } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { HttpApi, type FetchLike } from './client';

const me = { principal: { id: 'p1', kind: 'user', role: 'owner' }, setup_pending: false };
const paths = (f: ReturnType<typeof vi.fn<FetchLike>>) => f.mock.calls.map(([u, init]) => `${init?.method ?? 'GET'} ${new URL(u, 'https://hub.test').pathname}`);
const hub = () => vi.fn<FetchLike>(async (u, init) => {
  const path = new URL(u, 'https://hub.test').pathname;
  const body = path === '/v1/notifications' && (init?.method ?? 'GET') === 'GET' ? [] : me;
  return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } });
});

function Asker({ api }: { api: HttpApi }) {
  useEffect(() => { void api.me(); void api.notifications(); }, [api]);
  return null;
}

describe('shared reads (GET /v1/me, GET /v1/notifications)', () => {
  it('11 components mounting together cause one GET /v1/me (before: 11) and one GET /v1/notifications (before: 5)', async () => {
    const fetchFn = hub();
    const api = new HttpApi({ baseUrl: 'https://hub.test', token: 'test-only', fetchFn });
    render(<>{Array.from({ length: 11 }, (_, i) => <Asker key={i} api={api} />)}</>);
    await waitFor(() => expect(paths(fetchFn).filter((p) => p === 'GET /v1/me')).toHaveLength(1));
    expect(paths(fetchFn).filter((p) => p === 'GET /v1/notifications')).toHaveLength(1);
  });

  it('a write drops the shared answer, and a failed read is not remembered', async () => {
    const fetchFn = hub();
    const api = new HttpApi({ baseUrl: 'https://hub.test', token: 'test-only', fetchFn });
    await api.me();
    await api.me();
    expect(paths(fetchFn).filter((p) => p === 'GET /v1/me')).toHaveLength(1);
    await api.markAllRead();
    await api.me();
    expect(paths(fetchFn).filter((p) => p === 'GET /v1/me')).toHaveLength(2);
    fetchFn.mockImplementationOnce(async () => new Response('{}', { status: 500 }));
    const other = new HttpApi({ baseUrl: 'https://hub.test', token: 'test-only', fetchFn });
    await expect(other.notifications()).rejects.toBeTruthy();
    await other.notifications();
  });

  it('every write method drops the shared answer in the fetch wrapper (DELETE and POST, through req and sdkCall)', async () => {
    const fetchFn = hub();
    const api = new HttpApi({ baseUrl: 'https://hub.test', token: 'test-only', fetchFn });
    const writes: Array<() => Promise<unknown>> = [
      () => api.revokeSession('s1'),
      () => api.deny('a1'),
      () => api.approveOptions('a1'),
      () => api.markAllRead(),
    ];
    let reads = 1;
    await api.me();
    for (const write of writes) {
      await write().catch(() => undefined);
      await api.me();
      reads += 1;
      expect(paths(fetchFn).filter((p) => p === 'GET /v1/me')).toHaveLength(reads);
    }
  });

  it('a read that started while a write was in flight is not reused once the write settles', async () => {
    let release!: () => void;
    const held = new Promise<void>((r) => { release = r; });
    const base = hub();
    const fetchFn = vi.fn<FetchLike>(async (u, init) => {
      if ((init?.method ?? 'GET') !== 'GET') await held;
      return base(u, init);
    });
    const api = new HttpApi({ baseUrl: 'https://hub.test', token: 'test-only', fetchFn });
    const write = api.revokeSession('s1');
    await api.me(); // answered before the write lands: the old state
    release();
    await write;
    await api.me();
    expect(paths(fetchFn).filter((p) => p === 'GET /v1/me')).toHaveLength(2);
  });

  it('does not share across tokens', async () => {
    const fetchFn = hub();
    await new HttpApi({ baseUrl: 'https://hub.test', token: 'one', fetchFn }).me();
    await new HttpApi({ baseUrl: 'https://hub.test', token: 'two', fetchFn }).me();
    expect(paths(fetchFn).filter((p) => p === 'GET /v1/me')).toHaveLength(2);
  });

  it('asks again once the short window has passed', async () => {
    vi.useFakeTimers({ toFake: ['Date'] });
    try {
      const fetchFn = hub();
      const api = new HttpApi({ baseUrl: 'https://hub.test', token: 'test-only', fetchFn });
      await api.me();
      vi.setSystemTime(Date.now() + 3500);
      await api.me();
      expect(paths(fetchFn).filter((p) => p === 'GET /v1/me')).toHaveLength(2);
    } finally { vi.useRealTimers(); }
  });
});
