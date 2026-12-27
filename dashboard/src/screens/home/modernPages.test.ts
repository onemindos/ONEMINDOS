// SPDX-License-Identifier: Apache-2.0
import { OneMind, OneMindError } from '@onemind/sdk';
import { expect, it, vi } from 'vitest';
import {
  availableCard, moveModernCard, openModernPages, pagesTransport, readBrowserArrangement, type ModernCard, type ModernPages,
} from './modernPages';
import { personalPagesKey } from './personalPages';

const scope = { personId: 'demo-person', boxId: 'demo-box' };
const key = personalPagesKey(scope.boxId, scope.personId)!;
const card = (id: string, x: number, y = 0): ModernCard => ({ id, size: 'regular', x, y, width: 4, height: 3 });
const home = (initialised = false, cards = [card('sys:files', 0), card('sys:apps', 4)]): ModernPages =>
  ({ version: 1, initialised, pages: [{ id: 'home', name: 'Home', cards }] });
const browser = { verifiedKey: key, first: [card('sys:files', 4, 3)], personal: [{
  id: 'personal', name: 'Personal', geometry: [], cards: [
    { id: 'file:root=shared&path=%2FPlans%2F%2B.txt', size: 'regular' as const },
    { id: 'website:saved', size: 'large' as const, content: { title: 'Guide', value: 'https://example.test/docs?q=home#start' } },
  ],
}] };
const mayCopy = () => true;
const stale = () => new OneMindError(412, 'stale_precondition', 'Home changed');

function synthetic(initial = home()) {
  let data = initial;
  let version = 0;
  const current = () => ({ data: structuredClone(data), etag: `"demo-${version}"` });
  const get = vi.fn(async () => current());
  const put = vi.fn(async (next: ModernPages, tag: string) => {
    if (tag !== current().etag) throw stale();
    version++;
    data = { ...structuredClone(next), initialised: true };
    return current();
  });
  const controller = new AbortController();
  return { get, put, controller, client: openModernPages({ get, put }, key, controller.signal) };
}

it('imports the matching verified arrangement once, retaining authoritative widgets and typed content', async () => {
  const { client, put } = synthetic();
  const result = await client.load(browser, mayCopy);
  expect(put).toHaveBeenCalledOnce();
  expect(put.mock.calls[0]?.[1]).toBe('"demo-0"');
  const pages = result.snapshot!.data.pages;
  expect(pages[0]?.cards).toEqual([card('sys:apps', 4), card('sys:files', 4, 3)]);
  expect(pages[1]?.cards).toMatchObject([
    { width: 4, height: 3, reference: { kind: 'file', location: { root: 'shared', path: '/Plans/+.txt' } } },
    { width: 8, height: 5, content: { kind: 'website', value: browser.personal[0]?.cards[1]?.content?.value } },
  ]);
  await client.load(browser, mayCopy);
  expect(put).toHaveBeenCalledOnce();
});

it('keeps existing and intentionally empty pages, and never imports unverified browser items', async () => {
  const existing = synthetic(home(true, []));
  expect((await existing.client.load(browser, mayCopy)).snapshot?.data).toEqual(home(true, []));
  expect(existing.put).not.toHaveBeenCalled();
  const denied = synthetic();
  expect((await denied.client.load(browser, () => false)).importIssue).toContain('still saved');
  expect(denied.put).not.toHaveBeenCalled();
});

it('rereads the winning first writer without replaying an import', async () => {
  const { client, get, put } = synthetic();
  const winner = { data: home(true, []), etag: '"winner"' };
  get.mockResolvedValueOnce({ data: home(), etag: '"first"' }).mockResolvedValue(winner);
  put.mockRejectedValueOnce(stale());
  expect((await client.load(browser, mayCopy)).snapshot).toEqual(winner);
  expect(put).toHaveBeenCalledOnce();
});

it('settles an ambiguous import with the returned hub state rather than replaying it', async () => {
  const { client, get, put } = synthetic();
  put.mockRejectedValueOnce(new OneMindError(0, 'network', 'Response lost'));
  expect((await client.load(browser, mayCopy)).importIssue).toContain('could not be confirmed');
  await client.load(browser, mayCopy);
  expect(get).toHaveBeenCalledTimes(3);
  expect(put).toHaveBeenCalledOnce();
});

it('reapplies only a later placement across concurrent saves and keeps redacted cards until removed', async () => {
  const { client, put } = synthetic(home(true, [card('sys:files', 0), card('sys:apps', 4), {
    ...card('redacted', 8), unavailable: true, reference: null, content: null,
  }]));
  const a = (await client.load(undefined, mayCopy)).snapshot!;
  const b = (await client.load(undefined, mayCopy)).snapshot!;
  await client.edit(a, doc => moveModernCard(doc, 'home', card('sys:files', 0, 3)));
  const merged = await client.edit(b, doc => moveModernCard(doc, 'home', card('sys:apps', 4, 6)));
  expect(put.mock.calls.map(call => call[1])).toEqual(['"demo-0"', '"demo-0"', '"demo-1"']);
  expect(merged.data.pages[0]?.cards).toMatchObject([{ id: 'redacted', unavailable: true }, card('sys:files', 0, 3), card('sys:apps', 4, 6)]);
  expect(availableCard(merged.data.pages[0]!.cards[0]!, mayCopy)).toBeUndefined();
  const later = await client.edit(b, doc => moveModernCard(doc, 'home', card('sys:files', 0, 9)));
  expect(later.data.pages[0]?.cards.find(item => item.id === 'sys:files')?.y).toBe(9);
  const removed = await client.edit(later, doc => ({ ...doc, pages: doc.pages.map(page => ({
    ...page, cards: page.cards.filter(item => item.id !== 'redacted'),
  })) }));
  expect(removed.data.pages[0]?.cards.some(item => item.id === 'redacted')).toBe(false);
});

it('rejects a foreign snapshot and stops after a stale response following logout', async () => {
  const first = synthetic(home(true));
  const second = synthetic(home(true));
  const snapshot = (await first.client.load(undefined, mayCopy)).snapshot!;
  await expect(second.client.edit(snapshot, doc => doc)).rejects.toThrow('another session');
  expect(second.put).not.toHaveBeenCalled();
  first.put.mockImplementationOnce(async () => { first.controller.abort(); throw stale(); });
  await expect(first.client.edit(snapshot, doc => doc)).rejects.toMatchObject({ name: 'AbortError' });
  expect(first.get).toHaveBeenCalledTimes(1);
});

it('reads only the signed-in person and box key and never scans legacy preferences', async () => {
  const storage = { getItem: vi.fn((name: string) => name === key ? JSON.stringify(browser.personal) : null) };
  expect(readBrowserArrangement(scope, storage)?.personal).toEqual(browser.personal);
  expect(readBrowserArrangement({ ...scope, personId: 'another-person' }, storage)).toBeUndefined();
  expect(readBrowserArrangement({ ...scope, boxId: 'another-box' }, storage)).toBeUndefined();
  expect(readBrowserArrangement({ boxId: scope.boxId }, storage)).toBeUndefined();
  expect(storage.getItem.mock.calls.every(([name]) => name.includes('onemind.home.'))).toBe(true);
  const { client, put } = synthetic();
  await client.load({ ...browser, verifiedKey: 'other-box/person' }, mayCopy);
  expect(put).not.toHaveBeenCalled();
});

it('round trips the response shape and quoted ETag through the current SDK', async () => {
  const data = home(true);
  const fetch = vi.fn<typeof globalThis.fetch>(async () => Response.json(data, { headers: { ETag: '"round-trip"' } }));
  const api = pagesTransport(new OneMind({ baseUrl: 'https://box.invalid', fetch }));
  const before = await api.get();
  expect(await api.put(before.data, before.etag)).toEqual({ data, etag: '"round-trip"' });
  const [url, request] = fetch.mock.calls[1]!;
  expect(new URL(String(url)).pathname).toBe('/v1/me/home/pages');
  expect(new Headers(request?.headers).get('If-Match')).toBe('"round-trip"');
  expect(JSON.parse(String(request?.body))).toEqual(data);
});
