// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it, vi } from 'vitest';
import { FilesApi, type Entry } from '../../files/api';
import { changeFiles, undoFiles } from './fileActions';

const date = '2026-12-26T00:00:00Z';
const file = (i: number): Entry => ({ name: `fixture-${i}.txt`, path: `/fixture-${i}.txt`, type: 'file', mtime: date, size: 20 });
describe('Files cursor reads', () => {
  it('reads all 2,000 entries and leaves authentication on each cursor request', async () => {
    const all = Array.from({ length: 2000 }, (_, i) => file(i));
    const received: string[] = [];
    const fetch = vi.fn<typeof globalThis.fetch>(async (input, init) => {
      const url = new URL(String(input), window.location.origin);
      const after = url.searchParams.get('cursor') ?? '0';
      const start = Number(after);
      received.push(after);
      expect(url.pathname).toBe('/v1/files/list');
      expect(url.searchParams.get('root')).toBe('home:fixture');
      expect(url.searchParams.get('limit')).toBe('500');
      expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer fixture-token');
      return new Response(JSON.stringify(all.slice(start, start + 500)), {
        headers: {
          'Content-Type': 'application/json',
          ...(start < 1500 ? { Link: `</v1/files/list?root=home%3Afixture&path=%2F&limit=500&cursor=${start + 500}>; rel="next"` } : {}),
        },
      });
    });
    const api = new FilesApi('fixture-token', fetch);
    expect(await api.folder('home:fixture', '/')).toEqual(all);
    expect(received).toEqual(['0', '500', '1000', '1500']);
  });

  it('does not present a looping folder cursor as a complete list', async () => {
    const api = new FilesApi('fixture-token');
    vi.spyOn(api, 'listPage').mockResolvedValueOnce({ entries: [file(1)], next: 'again' }).mockResolvedValueOnce({ entries: [file(2)], next: 'again' });
    await expect(api.folder('home:fixture', '/')).rejects.toThrow('Could not read the whole folder');
  });

  it('uses the next Link and stops at the last newest-first page without repeating an entry', async () => {
    const row = (i: number) => ({ ...file(i), id: 'id' + i, root: 'home:fixture', changed_at: date, parent_id: null });
    const received: Array<string | null> = [];
    const fetch = vi.fn<typeof globalThis.fetch>(async (input, init) => {
      const url = new URL(String(input), window.location.origin);
      const cursor = url.searchParams.get('cursor');
      expect(url.origin).toBe(window.location.origin);
      expect(url.pathname).toBe('/v1/files/recent');
      expect(url.searchParams.get('limit')).toBe('100');
      expect(url.searchParams.has('root')).toBe(false);
      expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer fixture-token');
      received.push(cursor);
      return new Response(JSON.stringify(cursor ? [row(2), row(1)] : [row(3), row(2)]), {
        headers: { 'Content-Type': 'application/json', ...(!cursor && {
          Link: '<https://example.invalid/v1/files/recent?limit=100&cursor=page-two>; rel="next"',
        }) },
      });
    });
    const api = new FilesApi('fixture-token', fetch);
    expect((await api.recent())?.map(item => item.id)).toEqual(['id3', 'id2', 'id1']);
    expect(received).toEqual([null, 'page-two']);
  });

  it('keeps the cursor refusal for an account that did not receive that cursor', async () => {
    const fetch = vi.fn<typeof globalThis.fetch>(async (input, init) => {
      const url = new URL(String(input), window.location.origin);
      expect(url.searchParams.get('cursor')).toBe('fixture-owner-next');
      expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer fixture-adult');
      return new Response(JSON.stringify({ error: 'conflict', reason: 'invalid_cursor', message: 'invalid recent files cursor' }), {
        status: 422, headers: { 'Content-Type': 'application/json' },
      });
    });
    const api = new FilesApi('fixture-adult', fetch);
    await expect(api.recentPage('fixture-owner-next')).rejects.toMatchObject({ status: 422, reason: 'invalid_cursor' });
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it('does not read the retired preview object or treat a cursor loop as complete', async () => {
    const api = new FilesApi('fixture-token', vi.fn(async () => new Response(JSON.stringify({ files: [], next_cursor: null }), {
      headers: { 'Content-Type': 'application/json' },
    })));
    await expect(api.recent()).rejects.toThrow('invalid recent file list');
    const recent = vi.spyOn(api, 'recentPage').mockResolvedValue({ entries: [], next: 'again' });
    await expect(api.recent()).rejects.toThrow('Could not read the whole recent files list');
    expect(recent.mock.calls).toEqual([[undefined], ['again']]);
  });

  it.each(['', 'fixture-token'])('leaves the thumbnail request in its own sign-in mode (%j)', async token => {
    const fetch = vi.fn<typeof globalThis.fetch>(async (input, init) => {
      expect(new URL(String(input), window.location.origin).pathname).toBe('/v1/files/thumbnail');
      const headers = new Headers(init?.headers);
      expect(headers.get('Authorization')).toBe(token ? 'Bearer fixture-token' : null);
      return new Response(new Uint8Array([255, 216, 255, 217]), { headers: { 'Content-Type': 'image/jpeg' } });
    });
    await expect(new FilesApi(token, fetch).thumbnail('home:fixture', '/picture.jpg', 128))
      .resolves.toMatchObject({ type: 'image/jpeg', size: 4 });
    expect(fetch).toHaveBeenCalledTimes(1);
  });
});

describe('Files partial operations', () => {
  it('undoes only the confirmed trash operations', async () => {
    const api = new FilesApi('fixture-token');
    vi.spyOn(api, 'trash').mockResolvedValueOnce('trs_first').mockRejectedValueOnce(new Error('Denied'));
    const restore = vi.spyOn(api, 'restore').mockResolvedValue(undefined);
    const result = await changeFiles(api, { root: 'home:fixture', entries: [file(1), file(2)] }, 'trash');
    expect(result.completed).toBe(1);
    expect(result.failed).toEqual(['fixture-2.txt: Denied']);
    const reversed = await undoFiles(api, result.undo);
    expect(restore.mock.calls).toEqual([['trs_first']]);
    expect(reversed).toEqual({ completed: 1, failed: [], undo: [] });
  });

  it('does not undo over a changed destination', async () => {
    const api = new FilesApi('fixture-token');
    const moved = { ...file(1), root: 'shared', path: '/Team/fixture-1.txt' };
    const move = vi.spyOn(api, 'move').mockResolvedValueOnce(moved);
    vi.spyOn(api, 'stat').mockResolvedValue({ ...moved, size: 50 });
    const result = await changeFiles(api, { root: 'home:fixture', entries: [file(1)] }, { root: 'shared', path: '/Team' });
    const reversed = await undoFiles(api, result.undo);
    expect(move).toHaveBeenCalledTimes(1);
    expect(reversed.failed).toEqual(['The moved file has changed. It was left where it is.']);
    expect(reversed.completed).toBe(0);
  });
});
