// SPDX-License-Identifier: Apache-2.0
// Typed client for the box's glance API (GET /v1/glance, core/onemind_core/routers/glance.py): the small summary
// a watch or a car reads. The types are written by hand until the glance route is in the generated SDK; the
// parser below checks every field of the real answer, so a box that answers something else is an error, not a
// half-filled screen. Nothing here invents data: a part the box could not read arrives as null and stays null.
import { PROTOCOL_HEADER, PROTOCOL_VERSION } from '../lib/protocol';

export const GLANCE_PATH = '/v1/glance';
export const GLANCE_SCHEMA = 'onemind.glance/v1';

export interface GlanceItem { id: string; kind: 'approval' | 'alert'; title: string; severity: string | null; at: string | null }
export interface GlanceNeeds { count: number; items: GlanceItem[]; unavailable: Array<'approvals' | 'alerts'> }
export interface GlanceStop { active: boolean; holds: number }
export interface GlanceMode { mode: string; expires_at: string | null }
export interface GlanceEvent { id: string; title: string; starts_at: string; ends_at: string }
export interface Glance {
  generated_at: string;
  role: string;
  needs_you: GlanceNeeds;
  /** Owner only: null for everyone else. */
  stop: GlanceStop | null;
  mode: GlanceMode | null;
  brief: string;
  /** not_set_up: the Calendar app is not on the box, so next_event is null for that reason. */
  calendar: 'ready' | 'not_set_up';
  next_event: GlanceEvent | null;
}

export class GlanceError extends Error {
  constructor(message: string, readonly status?: number) {
    super(message);
    this.name = 'GlanceError';
  }
}

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === 'object' && v !== null && !Array.isArray(v);

function str(o: Obj, key: string, where: string): string {
  const v = o[key];
  if (typeof v !== 'string') throw new GlanceError(`glance: ${where}.${key} is not text`);
  return v;
}
function optStr(o: Obj, key: string, where: string): string | null {
  const v = o[key];
  if (v === undefined || v === null) return null;
  if (typeof v !== 'string') throw new GlanceError(`glance: ${where}.${key} is not text`);
  return v;
}
function obj(v: unknown, where: string): Obj {
  if (!isObj(v)) throw new GlanceError(`glance: ${where} is not an object`);
  return v;
}

export function parseGlance(raw: unknown): Glance {
  const o = obj(raw, 'answer');
  if (o.schema !== GLANCE_SCHEMA) throw new GlanceError(`glance: unknown schema ${JSON.stringify(o.schema)}`);
  const needs = obj(o.needs_you, 'needs_you');
  if (!Number.isInteger(needs.count) || (needs.count as number) < 0) throw new GlanceError('glance: needs_you.count is not a count');
  if (!Array.isArray(needs.items) || !Array.isArray(needs.unavailable)) throw new GlanceError('glance: needs_you lists are missing');
  const items = needs.items.map((it, i): GlanceItem => {
    const row = obj(it, `needs_you.items[${i}]`);
    const kind = row.kind;
    if (kind !== 'approval' && kind !== 'alert') throw new GlanceError(`glance: needs_you.items[${i}].kind is unknown`);
    return { id: str(row, 'id', 'item'), kind, title: str(row, 'title', 'item'), severity: optStr(row, 'severity', 'item'), at: optStr(row, 'at', 'item') };
  });
  const unavailable = needs.unavailable.map((u) => {
    if (u !== 'approvals' && u !== 'alerts') throw new GlanceError('glance: needs_you.unavailable names an unknown part');
    return u;
  });
  let stop: GlanceStop | null = null;
  if (o.stop != null) {
    const s = obj(o.stop, 'stop');
    if (typeof s.active !== 'boolean' || !Number.isInteger(s.holds)) throw new GlanceError('glance: stop is malformed');
    stop = { active: s.active, holds: s.holds as number };
  }
  let mode: GlanceMode | null = null;
  if (o.mode != null) {
    const m = obj(o.mode, 'mode');
    mode = { mode: str(m, 'mode', 'mode'), expires_at: optStr(m, 'expires_at', 'mode') };
  }
  let next: GlanceEvent | null = null;
  if (o.next_event != null) {
    const e = obj(o.next_event, 'next_event');
    next = { id: str(e, 'id', 'next_event'), title: str(e, 'title', 'next_event'), starts_at: str(e, 'starts_at', 'next_event'), ends_at: str(e, 'ends_at', 'next_event') };
  }
  const calendar = o.calendar;
  if (calendar !== 'ready' && calendar !== 'not_set_up') throw new GlanceError('glance: calendar state is unknown');
  return {
    generated_at: str(o, 'generated_at', 'answer'),
    role: str(o, 'role', 'answer'),
    needs_you: { count: needs.count as number, items, unavailable },
    stop,
    mode,
    brief: str(o, 'brief', 'answer'),
    calendar,
    next_event: next,
  };
}

export type GlanceFetch = (input: string, init?: RequestInit) => Promise<Response>;

export interface GlanceClientOptions {
  hubUrl: string;
  /** Read at call time, so a renewed session is picked up. A watch gets a short-lived token from the phone. */
  token: () => string | null | Promise<string | null>;
  fetch?: GlanceFetch;
}

/** Reads the glance. Read-only by construction: this client has no method that changes the box. */
export class GlanceClient {
  private readonly base: string;
  private readonly doFetch: GlanceFetch;
  constructor(private readonly options: GlanceClientOptions) {
    this.base = options.hubUrl.trim().replace(/\/+$/, '');
    if (!/^https?:\/\/\S+$/.test(this.base)) throw new GlanceError('glance: the hub address must start with http:// or https://');
    this.doFetch = options.fetch ?? ((input, init) => fetch(input, init));
  }

  async get(): Promise<Glance> {
    const token = await this.options.token();
    if (!token) throw new GlanceError('glance: not signed in', 401);
    let response: Response;
    try {
      response = await this.doFetch(this.base + GLANCE_PATH, {
        headers: { Authorization: `Bearer ${token}`, 'OneMind-API-Version': '1', [PROTOCOL_HEADER]: String(PROTOCOL_VERSION) },
      });
    } catch {
      throw new GlanceError('glance: the box could not be reached');
    }
    if (!response.ok) throw new GlanceError(`glance: the box answered ${response.status}`, response.status);
    let body: unknown;
    try {
      body = await response.json();
    } catch {
      throw new GlanceError('glance: the answer is not JSON', response.status);
    }
    return parseGlance(body);
  }
}
