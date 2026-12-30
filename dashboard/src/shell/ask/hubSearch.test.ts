// SPDX-License-Identifier: Apache-2.0
import { OneMind } from '@onemind/sdk';
import { expect, it, vi } from 'vitest';
import { toRoute } from '../routes';
import { searchHitAction, searchHitPath, searchHub } from './hubSearch';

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

it('reads an action hit from its link and refuses a link that names anything but a v1 route', async () => {
  const link = (effect: string, route: string) => `onemind://action/list_nodes?effect=${effect}&route=${encodeURIComponent(route)}`;
  expect(searchHitAction(link('read', 'GET /v1/nodes'))).toEqual({ name: 'list_nodes', effect: 'read', route: 'GET /v1/nodes' });
  expect(searchHitAction(link('write', 'POST /v1/actions'))?.effect).toBe('write');
  expect(searchHitAction(link('read', 'GET https://evil.invalid/x'))).toBeUndefined();
  expect(searchHitAction(link('shell', 'GET /v1/nodes'))).toBeUndefined();
  expect(searchHitAction('onemind://app/notes/records/1')).toBeUndefined();
  const fetch = vi.fn<typeof globalThis.fetch>(async () => Response.json([
    { id: 'list_nodes', type: 'action', provider: 'actions', title: 'List nodes', subtitle: 'Action, runs now', link: link('read', 'GET /v1/nodes') },
  ]));
  const results = await searchHub(new OneMind({ token: 't', baseUrl: 'https://box.invalid', fetch }), 'nodes');
  expect(results[0]).toMatchObject({ id: 'actions:list_nodes', action: { effect: 'read', route: 'GET /v1/nodes' } });
});

it('selects only eligible Files hits from the top bar, preserving encoding and older links', async () => {
  const file = 'onemind://app/files/open?root=home%3Atest&path=%2FDocs%2FA%2BB%26%23.txt';
  const folder = 'onemind://app/files/open?root=shared&path=%2FDocs';
  const fetch = vi.fn<typeof globalThis.fetch>(async () => Response.json([
    { id: 'file', type: 'file', provider: 'files', title: 'A+B&#.txt', link: file },
    { id: 'dir', type: 'folder', provider: 'files', title: 'Docs', link: folder },
    { id: 'other', type: 'file', provider: 'other', title: 'Other', link: file },
    { id: 'invalid', type: 'file', provider: 'files', title: 'Invalid', link: folder + '&root=shared' },
  ]));
  const results = await searchHub(new OneMind({ token: 'demo-token', baseUrl: 'https://box.invalid', fetch }), 'docs');
  const regular = '/files?root=home%3Atest&path=%2FDocs%2FA%2BB%26%23.txt';
  expect(results.map(result => result.path)).toEqual([regular + '&select=1', '/files?root=shared&path=%2FDocs', regular, undefined]);
  expect(results[0]?.label).toBe('A+B&#.txt');
  expect(searchHitPath(file)).toBe(regular);
  expect(toRoute(regular + '&select=1')).toBe(regular + '&select=1');
});
