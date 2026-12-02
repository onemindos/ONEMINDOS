// SPDX-License-Identifier: Apache-2.0
import { HttpApi, type FetchLike } from './client';

const make = (body = '[]') => {
  const fetchFn = jest.fn<ReturnType<FetchLike>, Parameters<FetchLike>>(async () => new Response(body));
  return { fetchFn, api: new HttpApi({ baseUrl: 'https://hub.test', token: 't', fetchFn }) };
};

it('searches a built-in app with the box\'s own q parameter, with or without a page cursor', async () => {
  const { api, fetchFn } = make();
  await api.builtinRecords('notes', undefined, 'trail map');
  await api.builtinRecords('notes', 'c 1', 'a&b');
  expect(fetchFn.mock.calls.map(([url]) => url)).toEqual([
    'https://hub.test/v1/builtin-apps/notes/records?q=trail%20map',
    'https://hub.test/v1/builtin-apps/notes/records?q=a%26b&cursor=c%201',
  ]);
});

it('edits a record with PUT and the version the edit started from', async () => {
  const { api, fetchFn } = make('{}');
  await api.updateBuiltinRecord('notes', 'r 1', { kind: 'note', title: 'T', body: '', version: 3 });
  const [url, init] = fetchFn.mock.calls[0]!;
  expect(url).toBe('https://hub.test/v1/builtin-apps/notes/records/r%201');
  expect(init?.method).toBe('PUT');
  expect(JSON.parse(String(init?.body))).toEqual({ kind: 'note', title: 'T', body: '', version: 3 });
});
