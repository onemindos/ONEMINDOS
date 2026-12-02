// SPDX-License-Identifier: Apache-2.0
import { OneMind } from '@onemind/sdk';
import { expect, it, vi } from 'vitest';
import { toRoute } from '../routes';
import { searchHitPath, searchHub } from './hubSearch';

it('uses the shared authenticated query and preserves a built-in record address', async () => {
  const fetch = vi.fn<typeof globalThis.fetch>(async () => Response.json([
    { id: 'rec1', type: 'note', provider: 'notes', title: 'My note', link: 'onemind://app/notes/records/rec1' },
    { id: 'bad', type: 'note', provider: 'notes', title: 'Outside', link: 'https://example.invalid/not-a-record' },
  ]));
  const sdk = new OneMind({ token: 'test-token', baseUrl: 'https://box.invalid', fetch });
  const results = await searchHub(sdk, '  note + one  ');
  expect(results).toEqual([
    { id: 'notes:rec1', label: 'My note', detail: 'note', path: '/apps/notes/records/rec1' },
    { id: 'notes:bad', label: 'Outside', detail: 'note', path: undefined },
  ]);
  const [input, options] = fetch.mock.calls[0]!;
  expect(new URL(String(input)).searchParams.get('q')).toBe('note + one');
  expect(new Headers(options?.headers).get('Authorization')).toBe('Bearer test-token');
  expect(toRoute(results[0]!.path!)).toBe('/apps/notes/records/rec1');
});

it('rejects an unsafe or ambiguous Files target and keeps legitimate filename characters', () => {
  const link = (args: string) => `onemind://app/files/open?${args}`;
  expect(searchHitPath(link('root=shared&path=%2FDocs%2F%E2%98%83.txt'))).toBe('/files?root=shared&path=%2FDocs%2F%E2%98%83.txt');
  for (const args of ['path=%2FDocs', 'root=shared&root=home%3Aother&path=%2FDocs', 'root=shared&path=%2F..%2FDocs',
    'root=shared&path=%2F%2Fexample.invalid', 'root=shared&path=%2FDocs%5Cescape', 'root=shared&path=%2FDocs%0Aescape']) {
    expect(searchHitPath(link(args))).toBeUndefined();
  }
  expect(searchHitPath('/v1/actions/example')).toBeUndefined();
});

it('discards a response when the search was canceled while it was in flight', async () => {
  const controller = new AbortController();
  const sdk = new OneMind({ baseUrl: 'https://box.invalid', fetch: async () => {
    controller.abort();
    return Response.json([]);
  } });
  await expect(searchHub(sdk, 'note', controller.signal)).rejects.toMatchObject({ name: 'AbortError' });
});
