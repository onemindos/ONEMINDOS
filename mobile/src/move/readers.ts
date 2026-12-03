// SPDX-License-Identifier: Apache-2.0
// Move to OneMind on the phone (P7): turn what the phone's own Contacts and Calendar hold into the box's
// /v1/move items, and seal a password export for the Vault. Pure functions, so tests run without native modules.
import type { MoveContactIn, MoveEventIn, SealedInput, SecretsPublicKey } from '../api/types';
import { fromB64url } from '../lib/device';
import { seal as sealBytes, sealedContext } from '../lib/seal';

/** The fields Move to OneMind reads from one phone contact (expo-contacts, legacy API). */
export interface PhoneContact {
  id?: string;
  name?: string;
  company?: string;
  note?: string;
  phoneNumbers?: Array<{ number?: string }>;
  emails?: Array<{ email?: string }>;
  addresses?: Array<{ street?: string; city?: string; region?: string; postalCode?: string; country?: string }>;
}

/** The fields read from one calendar event occurrence (expo-calendar, legacy API). */
export interface PhoneEvent {
  id: string;
  title?: string;
  startDate: string | Date;
  endDate: string | Date;
  allDay?: boolean;
  location?: string | null;
  notes?: string | null;
}

const clip = (s: string | undefined | null, n: number) => (s ?? '').trim().slice(0, n);
const nonEmpty = (xs: Array<string | undefined>) => xs.map((x) => (x ?? '').trim()).filter((x) => x.length > 0);

export function contactIn(c: PhoneContact): MoveContactIn | undefined {
  if (!c.id) return undefined;
  const address = (a: NonNullable<PhoneContact['addresses']>[number]) =>
    nonEmpty([a.street, a.city, a.region, a.postalCode, a.country]).join(', ');
  return {
    source_id: c.id.slice(0, 1024),
    name: clip(c.name, 200),
    phones: nonEmpty((c.phoneNumbers ?? []).map((p) => p.number)).slice(0, 20).map((p) => p.slice(0, 80)),
    emails: nonEmpty((c.emails ?? []).map((e) => e.email)).slice(0, 20).map((e) => e.slice(0, 254)),
    addresses: nonEmpty((c.addresses ?? []).map(address)).slice(0, 10).map((a) => a.slice(0, 1024)),
    organization: clip(c.company, 200),
    notes: clip(c.note, 20_000),
  };
}

/** One occurrence of an event. A repeating event comes over as each time inside the range read. */
export function eventIn(e: PhoneEvent): MoveEventIn | undefined {
  const start = new Date(e.startDate);
  const end = new Date(e.endDate);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return undefined;
  return {
    source_id: `${e.id}@${start.toISOString()}`.slice(0, 1024),
    title: clip(e.title, 200),
    starts_at: start.toISOString(),
    ends_at: end.toISOString(),
    all_day: !!e.allDay,
    location: clip(e.location, 1024),
    notes: clip(e.notes, 20_000),
  };
}

export function chunks<T>(xs: T[], size: number): T[][] {
  const out: T[][] = [];
  for (let i = 0; i < xs.length; i += size) out.push(xs.slice(i, i + size));
  return out;
}

/** The box opens part i with this context (core builtin_apps/vault/importer.py `import_context`). */
export const vaultImportContext = (index: number) => sealedContext(`@vault/import/${index}`);
export const PART_BYTES = 60 * 1024; // under the box's 64 KiB sealed limit
export const MAX_PARTS = 64;

/** Seal a password export to the box key in parts. The clear text exists only inside this function. */
export async function sealExport(
  text: string,
  key: SecretsPublicKey,
  seal: typeof sealBytes = sealBytes,
): Promise<SealedInput[]> {
  const bytes = new TextEncoder().encode(text);
  if (bytes.length === 0) throw new Error('The export file is empty');
  if (bytes.length > PART_BYTES * MAX_PARTS) throw new Error('The export is larger than the Vault imports at once; split it');
  const box = fromB64url(key.key);
  const parts: SealedInput[] = [];
  for (let i = 0, at = 0; at < bytes.length; i++, at += PART_BYTES) {
    parts.push(await seal(box, bytes.subarray(at, at + PART_BYTES), vaultImportContext(i), key.key_id ?? undefined));
  }
  bytes.fill(0);
  return parts;
}

/** What kind an export file is, from its name only; the box reads the contents. */
export function fileKind(name: string): 'contacts' | 'calendar' | 'passwords' | undefined {
  const n = name.toLowerCase();
  if (n.endsWith('.vcf') || n.endsWith('.vcard')) return 'contacts';
  if (n.endsWith('.ics') || n.endsWith('.ical')) return 'calendar';
  if (n.endsWith('.csv')) return 'passwords';
  return undefined;
}
