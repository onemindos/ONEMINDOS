// SPDX-License-Identifier: Apache-2.0
// Several boxes on one phone (G5). Each paired box keeps its own sign-in in the secure store, under its own key;
// a small index lists them. The phone's own TLS trusts one box CA at a time, so switching re-pins that box's CA
// (public data) that was saved when the phone paired. Nothing here is sent anywhere.
import { sha256 } from '@noble/hashes/sha2.js';
import { bytesToHex, utf8ToBytes } from '@noble/hashes/utils.js';
import { loadPin, loadPinDer, restorePin, type BoxPin } from '../pair/pair';
import { defaultTrust, type BoxTrust } from '../pair/trust';
import { deleteSecret, loadSecret, saveSecret, type LiveConnection } from '../storage';

export interface BoxSummary {
  id: string;
  label: string;
  hubUrl: string;
  /** Every address the box gave when pairing, in the order to try: home network, then outside or mesh. */
  addresses: string[];
  savedAt: string;
}

interface BoxRecord extends BoxSummary {
  connection: LiveConnection;
  pin?: BoxPin;
  caDer?: string;
}

const INDEX = 'onemind.boxes.v1';
const recordKey = (id: string) => `onemind.box.v1.${id}`;
const MAX_BOXES = 12;

const originOf = (url: string) => {
  try {
    return new URL(url).origin;
  } catch {
    return url;
  }
};

const hostOf = (url: string) => {
  try {
    return new URL(url).host;
  } catch {
    return url;
  }
};

const idFor = (c: LiveConnection) => bytesToHex(sha256(utf8ToBytes(`onemind-box:${c.localAccount ?? originOf(c.hubUrl)}`))).slice(0, 16);

async function index(): Promise<BoxSummary[]> {
  try {
    const v = JSON.parse((await loadSecret(INDEX)) ?? '[]') as unknown;
    return Array.isArray(v) ? v.filter((b): b is BoxSummary => !!b && typeof (b as BoxSummary).id === 'string' && typeof (b as BoxSummary).hubUrl === 'string') : [];
  } catch {
    return [];
  }
}

const summary = (r: BoxRecord): BoxSummary => ({ id: r.id, label: r.label, hubUrl: r.hubUrl, addresses: r.addresses, savedAt: r.savedAt });

export const listBoxes = index;

export async function loadBox(id: string): Promise<BoxRecord | undefined> {
  try {
    const r = JSON.parse((await loadSecret(recordKey(id))) ?? 'null') as BoxRecord | null;
    return r && r.connection?.mode === 'live' ? r : undefined;
  } catch {
    return undefined;
  }
}

/** Keep (or refresh) the sign-in for the box this phone is connected to. */
export async function rememberBox(c: LiveConnection, label?: string, now = Date.now()): Promise<BoxSummary> {
  const id = idFor(c);
  const all = await index();
  const old = all.filter((b) => b.id === id || originOf(b.hubUrl) === originOf(c.hubUrl));
  const before = old.length ? await loadBox(old[0]!.id) : undefined;
  // The pin on the phone belongs to this box only when it answered at one of the pinned addresses.
  const live = await loadPin();
  const ours = live && (live.addresses.some((a) => originOf(a) === originOf(c.hubUrl)) || originOf(live.hubUrl) === originOf(c.hubUrl));
  const der = ours ? await loadPinDer() : undefined;
  const rec: BoxRecord = {
    id,
    label: label ?? before?.label ?? hostOf(c.hubUrl),
    hubUrl: c.hubUrl,
    addresses: [...new Set([c.hubUrl, ...(ours ? live.addresses : before?.addresses ?? [])])],
    savedAt: new Date(now).toISOString(),
    connection: c,
    ...(ours && der ? { pin: live, caDer: der } : before?.pin && before.caDer ? { pin: before.pin, caDer: before.caDer } : {}),
  };
  await saveSecret(recordKey(id), JSON.stringify(rec));
  for (const b of old) if (b.id !== id) await deleteSecret(recordKey(b.id));
  const next = [...all.filter((b) => !old.some((o) => o.id === b.id)), summary(rec)].slice(-MAX_BOXES);
  await saveSecret(INDEX, JSON.stringify(next));
  return summary(rec);
}

/** Forget one box: its sign-in and pinned CA leave this phone. */
export async function forgetBox(hubUrl: string): Promise<void> {
  const all = await index();
  const gone = all.filter((b) => originOf(b.hubUrl) === originOf(hubUrl));
  for (const b of gone) await deleteSecret(recordKey(b.id));
  await saveSecret(INDEX, JSON.stringify(all.filter((b) => !gone.includes(b))));
}

/** Pin this box's CA again (it is the one box CA the phone's own TLS trusts at a time). */
export async function pinBox(r: Pick<BoxRecord, 'pin' | 'caDer'>, trust: BoxTrust = defaultTrust()): Promise<void> {
  if (r.pin && r.caDer) await restorePin(r.pin, r.caDer, trust);
}

export type Probe = (url: string) => Promise<boolean>;

const reachable: Probe = async (url) => {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), 4_000);
  try {
    return (await fetch(`${url}/healthz`, { signal: ctl.signal, credentials: 'omit', redirect: 'error' })).ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
};

/** The first address that answers: the home network when at home, otherwise the mesh or outside address. */
export async function pickAddress(addresses: string[], probe: Probe = reachable): Promise<string | undefined> {
  for (const url of addresses) if (await probe(url)) return url;
  return undefined;
}

/**
 * Where a saved box went when its saved address stopped answering (#1719): the phone pairs over the box's LAN IP
 * (the code's hub), which DHCP can change, and keeps the box's own .local name and its mesh address next. Returns
 * the first other saved address that answers, or undefined when the saved address still answers (or none does).
 * The pinned CA is checked on every address by the phone's TLS, never the name alone.
 */
export async function movedHub(hubUrl: string, addresses: string[], probe: Probe = reachable): Promise<string | undefined> {
  if (!addresses.some((a) => originOf(a) === originOf(hubUrl)) || (await probe(hubUrl))) return undefined;
  return pickAddress(addresses.filter((a) => originOf(a) !== originOf(hubUrl)), probe);
}
