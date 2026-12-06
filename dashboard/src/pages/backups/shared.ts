// SPDX-License-Identifier: Apache-2.0
// Shared by the Backups page and its two forms. Backup reads are unconstrained in OpenAPI
// (`unknown`), so every value is validated here instead of trusting an invented interface.
import { useRef, useState } from 'react';
import { OneMind, OneMindError, uuid4, type paths } from '@onemind/sdk';
import { ApiError } from '../../api/types';

export function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('The hub returned an invalid backup record.');
  return value as Record<string, unknown>;
}
export function rows(value: unknown) {
  if (!Array.isArray(value)) throw new Error('The hub returned an invalid backup list.');
  return value.map(object);
}
export function text(value: unknown, absent = 'Not reported') { return typeof value === 'string' && value ? value : absent; }
export function strings(value: unknown): string[] { return Array.isArray(value) ? value.filter((v): v is string => typeof v === 'string') : []; }

/** Paths are typed against the generated OpenAPI, so a renamed route fails the typecheck. */
export type BackupPath = keyof paths;
export async function read(sdk: OneMind, path: BackupPath | `${BackupPath}?${string}` | `/v1/${string}`) {
  try { return await sdk.call<unknown>({ method: 'GET', path }); }
  catch (e) {
    if (e instanceof OneMindError) throw new ApiError(e.status, e.status === 401 ? 'unauthenticated' : e.status === 403 ? 'permission_denied' : 'unknown', e.message, e.reason);
    throw e;
  }
}

const ACTION_STATES = ['requested', 'awaiting_approval', 'accepted', 'dispatched', 'succeeded', 'failed', 'cancelled', 'expired', 'outcome_unknown'];
export interface Filed { id: string; state: string; body: Record<string, unknown> }

/**
 * File one change as an approval request (never an approval): `approve` is always false. One
 * idempotency key and one expiry live as long as the form body is unchanged, so a lost reply is
 * retried as the same request and can never become two. The body (which may hold credentials) lives
 * in memory only and is dropped on success.
 */
export function useFiling(sdk: OneMind) {
  const sending = useRef(false);
  const pending = useRef<{ key: string; sig: string; expires: string } | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  /** `method` DELETE files a removal: no body, the same one key per request, still an unapproved request. */
  const file = async (path: BackupPath | `/v1/${string}`, type: string, fields: Record<string, unknown>, method: 'POST' | 'DELETE' = 'POST'): Promise<Filed | undefined> => {
    if (sending.current) return undefined;
    sending.current = true; setBusy(true); setError('');
    const sig = method + path + JSON.stringify(fields);
    if (pending.current?.sig !== sig) pending.current = { key: uuid4(), sig, expires: new Date(sdk.hubNow() + 24 * 60 * 60 * 1000).toISOString() };
    const p = pending.current;
    const body = { ...fields, approve: false, expires_at: p.expires };
    try {
      const reply = object(await sdk.call<unknown>({ method, path, ...(method === 'POST' ? { body } : {}), retry: true, headers: { 'Idempotency-Key': p.key } }));
      if (typeof reply.id !== 'string' || !reply.id.trim() || reply.type !== type || reply.idempotency_key !== p.key
        || typeof reply.state !== 'string' || !ACTION_STATES.includes(reply.state)) throw new Error('The hub returned an incomplete or mismatched request reply');
      pending.current = undefined;
      return { id: reply.id, state: reply.state, body: reply };
    } catch (e) {
      if (e instanceof OneMindError && e.status === 409 && e.code === 'expired') pending.current = undefined;
      const why = e instanceof OneMindError && e.status === 403 ? 'Only the owner can file this.' : e instanceof Error ? e.message : String(e);
      setError(`${why}. Retry the same request; it may already have been filed.`);
      return undefined;
    } finally { sending.current = false; setBusy(false); }
  };
  return { file, busy, error };
}

/** A time the way a person reads it; the hub's own text when it is not a date. */
export function when(value: unknown, absent = 'Not reported'): string {
  if (typeof value !== 'string' || !value) return absent;
  const t = Date.parse(value);
  return Number.isNaN(t) ? value : new Date(t).toLocaleString();
}

/** Bytes in plain units (powers of 1000), the CLI's rule. */
export function bytes(n: unknown): string {
  if (typeof n !== 'number' || !Number.isFinite(n) || n < 0) return 'Not reported';
  const units = ['bytes', 'KB', 'MB', 'GB', 'TB'];
  let v = n, i = 0;
  while (v >= 1000 && i < units.length - 1) { v /= 1000; i++; }
  return i === 0 ? `${Math.trunc(v)} bytes` : `${v < 10 ? (Math.round(v * 10) / 10).toFixed(1) : Math.round(v)} ${units[i]}`;
}

/** The result of a backup run or restore in plain words. */
export const STATE_WORD: Record<string, { tone: 'ok' | 'bad' | 'warn' | 'neutral'; word: string }> = {
  running: { tone: 'neutral', word: 'Running now' }, succeeded: { tone: 'ok', word: 'Worked' }, partial: { tone: 'warn', word: 'Partly worked' },
  failed: { tone: 'bad', word: 'Did not work' }, refused: { tone: 'warn', word: 'Refused' }, none: { tone: 'neutral', word: 'No backup yet' },
  unavailable: { tone: 'warn', word: 'Could not be reached' }, awaiting_approval: { tone: 'warn', word: 'Waiting for approval' },
  rolled_back: { tone: 'warn', word: 'Undone automatically' }, cancelled: { tone: 'neutral', word: 'Cancelled' },
};
export const stateWord = (s: unknown) => STATE_WORD[typeof s === 'string' ? s : ''] ?? { tone: 'neutral' as const, word: text(s, 'Not reported') };
