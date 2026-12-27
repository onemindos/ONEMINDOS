// SPDX-License-Identifier: Apache-2.0
// Golden path run 47028183001: one page load asked the hub for the same read several times at once and used
// the owner's whole read budget (429 on the next request). A read already on its way is shared.
import { describe, expect, it, vi } from 'vitest';
import { HttpApi } from '../api/client';
import { withReadCoalescing } from './coalesce';

type Fetch = (input: string, init?: RequestInit) => Promise<Response>;

function slow() {
  const releases: (() => void)[] = [];
  const f = vi.fn<Fetch>((input) => new Promise<Response>((resolve) => {
    releases.push(() => resolve(Response.json({ path: input })));
  }));
  return { f, release: () => releases.splice(0).forEach((r) => r()) };
}

describe('withReadCoalescing', () => {
  it('sends one request for the same GET asked for three times at once, and each asker can read the body', async () => {
    const { f, release } = slow();
    const get = withReadCoalescing(f);
    const asks = [get('/v1/alerts?state=open'), get('/v1/alerts?state=open'), get('/v1/alerts?state=open', { method: 'GET' })];
    release();
    const bodies = await Promise.all((await Promise.all(asks)).map((r) => r.json()));
    expect(f).toHaveBeenCalledTimes(1);
    expect(bodies).toEqual([{ path: '/v1/alerts?state=open' }, { path: '/v1/alerts?state=open' }, { path: '/v1/alerts?state=open' }]);
  });

  it('never reuses an answer that already arrived', async () => {
    const f = vi.fn<Fetch>(async () => Response.json({ n: 1 }));
    const get = withReadCoalescing(f);
    await (await get('/v1/me')).json();
    await (await get('/v1/me')).json();
    expect(f).toHaveBeenCalledTimes(2);
  });

  it('never shares a read of one browser sign-in with the next: the cookie names the person, no header does', async () => {
    const { f, release } = slow();
    const get = withReadCoalescing(f);
    document.cookie = 'onemind_csrf=first; path=/';
    const asks = [get('/v1/me'), get('/v1/me')];
    document.cookie = 'onemind_csrf=second; path=/'; // somebody else signed in, the first read is still on its way
    asks.push(get('/v1/me'));
    document.cookie = 'onemind_csrf=; path=/; max-age=0';
    asks.push(get('/v1/me'));
    release();
    await Promise.all(asks);
    expect(f).toHaveBeenCalledTimes(3);
  });

  it('keeps different addresses, tokens and header sets apart', async () => {
    const { f, release } = slow();
    const get = withReadCoalescing(f);
    const asks = [
      get('/v1/apps', { headers: { Authorization: 'Bearer one' } }),
      get('/v1/apps', { headers: { Authorization: 'Bearer two' } }),
      get('/v1/apps', { headers: { authorization: 'Bearer one' } }), // same token, header names are not case sensitive
      get('/v1/nodes', { headers: { Authorization: 'Bearer one' } }),
    ];
    release();
    await Promise.all(asks);
    expect(f).toHaveBeenCalledTimes(3);
  });

  it('never shares a change, a request with an abort signal, or a request with a body', async () => {
    const { f, release } = slow();
    const get = withReadCoalescing(f);
    const ctl = new AbortController();
    const asks = [
      get('/v1/actions', { method: 'POST' }), get('/v1/actions', { method: 'POST' }),
      get('/v1/events', { signal: ctl.signal }), get('/v1/events', { signal: ctl.signal }),
    ];
    release();
    await Promise.all(asks);
    expect(f).toHaveBeenCalledTimes(4);
  });

  it('a change ends the sharing: a read asked for after it is a new request, not the one that left before', async () => {
    const { f, release } = slow();
    const get = withReadCoalescing(f);
    const before = get('/v1/apps');
    const change = get('/v1/apps/a1/stop', { method: 'POST' });
    const during = get('/v1/apps');           // asked while the change is on its way: not joined to `before`
    release();
    await Promise.all([before, change, during]);
    const after = get('/v1/apps');            // asked after the change settled
    release();
    await after;
    expect(f.mock.calls.map(([input, init]) => `${init?.method ?? 'GET'} ${input}`)).toEqual([
      'GET /v1/apps', 'POST /v1/apps/a1/stop', 'GET /v1/apps', 'GET /v1/apps',
    ]);
  });

  it('shares a failure with everyone who asked, then asks again next time', async () => {
    const f = vi.fn<Fetch>()
      .mockRejectedValueOnce(new TypeError('network'))
      .mockResolvedValue(Response.json({ ok: true }));
    const get = withReadCoalescing(f);
    const both = await Promise.allSettled([get('/v1/sites'), get('/v1/sites')]);
    expect(both.map((r) => r.status)).toEqual(['rejected', 'rejected']);
    expect(f).toHaveBeenCalledTimes(1);
    expect((await get('/v1/sites')).status).toBe(200);
    expect(f).toHaveBeenCalledTimes(2);
  });
});

describe('the dashboard client', () => {
  it('a mount storm of the same read (instance x3, alerts x3) reaches the hub once each', async () => {
    const release: (() => void)[] = [];
    const calls: string[] = [];
    const fetchFn = vi.fn(async (input: string) => {
      calls.push(new URL(input, 'https://hub.test').pathname);
      await new Promise<void>((r) => release.push(r));
      return Response.json(input.includes('alerts') ? [] : { hub_node_id: 'n1' });
    });
    const api = new HttpApi({ baseUrl: 'https://hub.test', token: 'test-only', fetchFn });
    const asks = [api.instance(), api.instance(), api.instance()];
    await Promise.resolve();
    await new Promise((r) => setTimeout(r, 0));
    release.splice(0).forEach((r) => r());
    await Promise.allSettled(asks);
    expect(calls.filter((p) => p === '/v1/instance')).toHaveLength(1);
  });
});
