// SPDX-License-Identifier: Apache-2.0
import { nextCursor, type OneMind, type components, type operations } from '@onemind/sdk';
import { useGateway, viaSdk } from '../lib/gateway';
import { usePoll, type Polled } from '../lib/hooks';
import { useSignedIn } from '../session';

export type BuiltinApp = operations['builtinapps.list']['responses'][200]['content']['application/json'][number];
export type BuiltinRecord = components['schemas']['BuiltinRecord'];
export type RecordInput = components['schemas']['RecordInput'];
type RecordUpdate = components['schemas']['RecordUpdate'];
type RecordRequest = operations['builtinapps.request_record_change']['requestBody']['content']['application/json'];
type Action = components['schemas']['Action'];
export type RecordCounts = components['schemas']['RecordCounts'];
export type ManyChanges = components['schemas']['ManyChanges']['changes'];
export type ChangeAnswer = components['schemas']['ChangeAnswer'];
export type RecordOrder = 'changed' | 'created' | 'title';

export function useBuiltinClient() {
  return useGateway(useSignedIn().token);
}

/**
 * Registry for the Apps space, dock, launcher and panel picker. The gateway filters by account.
 * With `wanted` false nothing is asked and `data` stays undefined.
 */
export function useBuiltinApps(wanted = true): Polled<BuiltinApp[]> {
  const { mock } = useSignedIn();
  const client = useBuiltinClient();
  const { data, error, loading, fetchedAt, asked, reload } = usePoll<BuiltinApp[] | undefined>(
    () => mock ? Promise.resolve([]) : !wanted ? Promise.resolve(undefined)
      : viaSdk(() => client.call<BuiltinApp[]>({ method: 'GET', path: '/v1/builtin-apps' })),
    mock || !wanted ? 0 : 30_000,
  );
  return { data, error, loading, fetchedAt, asked, reload };
}

export interface RecordFilters { place?: string; tag?: string; order?: RecordOrder; sharedWithMe?: boolean }

function query(q: string, cursor?: string, filters?: RecordFilters) {
  const params = new URLSearchParams();
  if (q) params.set('q', q);
  if (cursor) params.set('cursor', cursor);
  if (filters?.place) params.set('place_id', filters.place);
  if (filters?.tag) params.set('tag', filters.tag);
  if (filters?.order) params.set('order', filters.order);
  if (filters?.sharedWithMe) params.set('shared_with_me', 'true');
  return params.size ? `?${params}` : '';
}

export async function listRecords(client: OneMind, app: string, q: string, cursor?: string, filters?: RecordFilters) {
  const { body, headers } = await viaSdk(() => client.callWithHeaders<BuiltinRecord[]>({
    method: 'GET', path: `/v1/builtin-apps/${encodeURIComponent(app)}/records${query(q, cursor, filters)}`,
  }));
  return { records: body, next: nextCursor(headers) };
}
/** The person's own deleted items, the last deleted first unless another order is asked for. */
export async function listDeletedRecords(client: OneMind, app: string, q: string, cursor?: string, order?: RecordOrder) {
  const { body, headers } = await viaSdk(() => client.callWithHeaders<BuiltinRecord[]>({
    method: 'GET', path: `/v1/builtin-apps/${encodeURIComponent(app)}/deleted-records${query(q, cursor, { order })}`,
  }));
  return { records: body, next: nextCursor(headers) };
}
export function countRecords(client: OneMind, app: string) {
  return viaSdk(() => client.call<RecordCounts>({ method: 'GET', path: `/v1/builtin-apps/${encodeURIComponent(app)}/record-counts` }));
}
/** Bring a deleted item back, or make the content of an earlier version (`from_version`) the newest one. */
export function restoreRecord(client: OneMind, app: string, id: string, body: components['schemas']['BringBack']) {
  return viaSdk(() => client.call<BuiltinRecord>({
    method: 'POST', path: `/v1/builtin-apps/${encodeURIComponent(app)}/records/${encodeURIComponent(id)}/restore`, body,
  }));
}
/** Change up to 100 items at once. Each change has its own answer; a refused one stops no other. */
export function changeRecords(client: OneMind, app: string, changes: ManyChanges) {
  return viaSdk(() => client.call<ChangeAnswer[]>({
    method: 'POST', path: `/v1/builtin-apps/${encodeURIComponent(app)}/record-changes`, body: { changes },
  }));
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
