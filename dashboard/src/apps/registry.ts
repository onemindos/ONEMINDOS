// SPDX-License-Identifier: Apache-2.0
import { nextCursor, type OneMind, type components, type operations } from '@onemind/sdk';
import { useGateway, viaSdk } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';

export type BuiltinApp = operations['builtinapps.list']['responses'][200]['content']['application/json'][number];
export type BuiltinRecord = components['schemas']['BuiltinRecord'];
export type RecordInput = components['schemas']['RecordInput'];
type RecordUpdate = components['schemas']['RecordUpdate'];
type RecordRequest = operations['builtinapps.request_record_change']['requestBody']['content']['application/json'];
type Action = components['schemas']['Action'];

export function useBuiltinClient() {
  return useGateway(useSignedIn().token);
}

/** Registry for the Apps space, dock, launcher and panel picker. The gateway filters by account. */
export function useBuiltinApps() {
  const { mock } = useSignedIn();
  const client = useBuiltinClient();
  return usePoll<BuiltinApp[]>(
    () => mock ? Promise.resolve([]) : viaSdk(() => client.call<BuiltinApp[]>({ method: 'GET', path: '/v1/builtin-apps' })),
    mock ? 0 : 30_000,
  );
}

export interface RecordFilters { place?: string; tag?: string }

function query(q: string, cursor?: string, filters?: RecordFilters) {
  const params = new URLSearchParams();
  if (q) params.set('q', q);
  if (cursor) params.set('cursor', cursor);
  if (filters?.place) params.set('place_id', filters.place);
  if (filters?.tag) params.set('tag', filters.tag);
  return params.size ? `?${params}` : '';
}

export async function listRecords(client: OneMind, app: string, q: string, cursor?: string, filters?: RecordFilters) {
  const { body, headers } = await viaSdk(() => client.callWithHeaders<BuiltinRecord[]>({
    method: 'GET', path: `/v1/builtin-apps/${encodeURIComponent(app)}/records${query(q, cursor, filters)}`,
  }));
  return { records: body, next: nextCursor(headers) };
}
export async function listAllRecords(client: OneMind, app: string, q = '') {
  const records: BuiltinRecord[] = [];
  const cursors = new Set<string>();
  let cursor: string | undefined;
  do {
    const page = await listRecords(client, app, q, cursor);
    records.push(...page.records);
    cursor = page.next;
    if (cursor) {
      if (cursors.has(cursor)) throw new Error('The hub returned a repeated record page.');
      cursors.add(cursor);
    }
  } while (cursor);
  return records;
}
export function getRecord(client: OneMind, app: string, id: string) {
  return viaSdk(() => client.call<BuiltinRecord>({
    method: 'GET', path: `/v1/builtin-apps/${encodeURIComponent(app)}/records/${encodeURIComponent(id)}`,
  }));
}
export function createRecord(client: OneMind, app: string, body: RecordInput, key: string) {
  return viaSdk(() => client.call<BuiltinRecord>({
    method: 'POST', path: `/v1/builtin-apps/${encodeURIComponent(app)}/records`, body,
    headers: { 'Idempotency-Key': key },
  }));
}
export function updateRecord(client: OneMind, app: string, id: string, body: RecordUpdate) {
  return viaSdk(() => client.call<BuiltinRecord>({
    method: 'PUT', path: `/v1/builtin-apps/${encodeURIComponent(app)}/records/${encodeURIComponent(id)}`, body,
  }));
}
export function deleteRecord(client: OneMind, app: string, id: string, version: number) {
  return viaSdk(() => client.call<void>({
    method: 'DELETE', path: `/v1/builtin-apps/${encodeURIComponent(app)}/records/${encodeURIComponent(id)}?version=${version}`,
  }));
}
export async function recordHistory(client: OneMind, app: string, id: string, cursor?: string) {
  const { body, headers } = await viaSdk(() => client.callWithHeaders<BuiltinRecord[]>({
    method: 'GET', path: `/v1/builtin-apps/${encodeURIComponent(app)}/records/${encodeURIComponent(id)}/history${query('', cursor)}`,
  }));
  return { records: body, next: nextCursor(headers) };
}
export function requestRecordChange(client: OneMind, app: string, body: RecordRequest, key: string) {
  return viaSdk(() => client.call<Action>({
    method: 'POST', path: `/v1/builtin-apps/${encodeURIComponent(app)}/record-requests`, body,
    headers: { 'Idempotency-Key': key },
  }));
}

export function getRecordRequest(client: OneMind, app: string, id: string) {
  return viaSdk(() => client.call<RecordRequest>({
    method: 'GET', path: `/v1/builtin-apps/${encodeURIComponent(app)}/record-requests/${encodeURIComponent(id)}`,
  }));
}
