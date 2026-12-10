// SPDX-License-Identifier: Apache-2.0
// Pair this phone with a box from its join QR (issue 716, FABRIC §4.3 onemind-join:v2). Steps:
//   1. read the scanned or typed code with the shared parser (sdk joinqr); refuse plain http and a code
//      this phone has already used (replay);
//   2. try hub, mdns, then alt. A different CA stops the join. Claim the one-use phone ticket
//      from the verified address before keeping its pin (trust.ts);
//   3. finish separately with a passkey or the owner-made enrolment code (POST /v1/auth/enrol).
// No token is pasted and no password leaves the phone except to the pinned box.
import { sha256 } from '@noble/hashes/sha2.js';
import { bytesToHex, utf8ToBytes } from '@noble/hashes/utils.js';
import { errorFrom, type FetchLike } from '../api/client';
import type { LoginResult } from '../api/types';
import { PROTOCOL_HEADER, PROTOCOL_VERSION } from '../lib/protocol';
import { fromB64url } from '../lib/device';
import { deleteSecret, loadSecret, saveSecret, type LiveConnection } from '../storage';
import { JoinQRError, parseJoinQR, type JoinQR } from './joinqr';
import { caSha256, defaultTrust, type BoxTrust } from './trust';

export type PairErrorKind = 'code' | 'insecure' | 'mismatch' | 'unreachable' | 'expired' | 'replay' | 'rejected' | 'unsupported' | 'rate_limited';

export class PairError extends Error {
  constructor(
    readonly kind: PairErrorKind,
    message: string,
  ) {
    super(message);
    this.name = 'PairError';
  }
}

/** What the phone keeps about the box it trusts (secure store; the CA itself is public data). */
export interface BoxPin {
  /** sha256 hex of the box CA, from the join QR. */
  ca: string;
  /** The address that answered first. */
  hubUrl: string;
  /** Every address in the code, in the order tried. */
  addresses: string[];
  mode: BoxTrust['mode'];
  pinnedAt: string;
}

const PIN = 'onemind.boxpin.v1';
const PIN_DER = 'onemind.boxpin.der.v1';
const SPENT = 'onemind.pair.spent.v1';
const SPENT_MAX = 64;

export async function loadPin(): Promise<BoxPin | undefined> {
  try {
    const p = JSON.parse((await loadSecret(PIN)) ?? 'null') as BoxPin | null;
    return p && typeof p.ca === 'string' && typeof p.hubUrl === 'string' ? p : undefined;
  } catch {
    return undefined;
  }
}

export async function forgetPin(trust: BoxTrust = defaultTrust()): Promise<void> {
  trust.clear();
  await deleteSecret(PIN);
  await deleteSecret(PIN_DER);
}

/** The pinned box CA (public data, base64url DER), kept so a phone with several boxes can pin the right one again. */
export async function loadPinDer(): Promise<string | undefined> {
  return (await loadSecret(PIN_DER)) ?? undefined;
}

/** Pin a box this phone paired with earlier (switching boxes). The app's own TLS trusts one box CA at a time. */
export async function restorePin(pin: BoxPin, caDer: string, trust: BoxTrust = defaultTrust()): Promise<void> {
  trust.pin(caDer);
  await saveSecret(PIN, JSON.stringify(pin));
  await saveSecret(PIN_DER, caDer);
}

const codeHash = (code: string) => bytesToHex(sha256(utf8ToBytes(`onemind-pair:${code.trim()}`)));

async function spent(): Promise<string[]> {
  try {
    const v = JSON.parse((await loadSecret(SPENT)) ?? '[]') as unknown;
    return Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [];
  } catch {
    return [];
  }
}

export async function wasUsed(code: string): Promise<boolean> {
  return (await spent()).includes(codeHash(code));
}

/** Remember a one-time code as used, so the same QR or enrolment code is never sent again from this phone. */
export async function markUsed(code: string): Promise<void> {
  const h = codeHash(code);
  const list = (await spent()).filter((x) => x !== h);
  await saveSecret(SPENT, JSON.stringify([...list, h].slice(-SPENT_MAX))).catch(() => undefined);
}

const PLAIN_HTTP = /(?:^|[?&])(?:hub|alt)=http(?::|%3a)/i;

/** Read a scanned or typed join code. Throws PairError. */
export async function readJoin(text: string): Promise<JoinQR> {
  const v = text.trim();
  let q: JoinQR;
  try {
    q = parseJoinQR(v);
  } catch (e) {
    if (e instanceof JoinQRError && e.reason === 'prefix')
      throw new PairError('code', 'Open Pairing text in Pair your phone on the box and paste the full text here. You can also scan the pairing QR.');
    if (e instanceof JoinQRError && (e.reason === 'hub' || e.reason === 'alt') && PLAIN_HTTP.test(v))
      throw new PairError('insecure', 'This code points at a plain http:// address. The phone pairs only over https, so nothing was sent.');
    throw new PairError('code', e instanceof Error ? e.message : String(e));
  }
  if (q.version !== 2) throw new PairError('code', 'This is an older machine join code (v1). On the box, show the code for a phone.');
  if (q.kind !== 'phone') throw new PairError('code', 'This join code is for a different kind of device. Show the Phone code on the box.');
  if (await wasUsed(q.code)) throw new PairError('replay', 'This code was already used on this phone. On the box, make a new one.');
  return q;
}

/** hub, then mdns (on the hub's port), then alt; no repeats. */
export function addresses(q: JoinQR): string[] {
  const port = /:(\d+)$/.exec(q.hub)?.[1];
  const mdns = q.mdns ? `https://${q.mdns}${port ? `:${port}` : ''}` : '';
  return [...new Set([q.hub, mdns, q.alt].filter(Boolean))];
}

const host = (url: string) => url.replace(/^https:\/\//, '');

/** Probe addresses in QR order. No code or credentials are sent on this connection. */
async function verifyBox(q: JoinQR, trust: BoxTrust, now: number): Promise<{ pin: BoxPin; caDer: string }> {
  const list = addresses(q);
  const failed: string[] = [];
  for (const url of list) {
    if (!url.startsWith('https://')) throw new PairError('insecure', `${url} is not https; nothing was sent.`);
    let p;
    try {
      p = await trust.probe(url);
    } catch {
      failed.push(host(url));
      continue;
    }
    let actual = '';
    try {
      actual = caSha256(fromB64url(p.caDer));
    } catch {
      /* unreadable: a mismatch below */
    }
    if (actual !== q.ca || p.servedCa !== q.ca)
      throw new PairError(
        'mismatch',
        `${host(url)} answered with a different box certificate than the code shows, so nothing was trusted or sent. If this is your box, make a new code on it; otherwise someone may be in between.`,
      );
    if (!p.chainOk)
      throw new PairError('mismatch', `${host(url)} did not prove it holds a certificate from this box, so nothing was trusted or sent.`);
    return {
      caDer: p.caDer,
      pin: { ca: q.ca, hubUrl: url, addresses: list, mode: trust.mode, pinnedAt: new Date(now).toISOString() },
    };
  }
  throw new PairError('unreachable', `Could not reach the box at ${failed.join(', ')}. Join the same Wi-Fi as the box, or use its outside address.`);
}

async function rememberBox(trust: BoxTrust, pin: BoxPin, caDer: string) {
  await restorePin(pin, caDer, trust);
}

/** Find the box at one of the code's addresses, check its CA against the code, and pin it. */
export async function trustBox(q: JoinQR, o: { trust?: BoxTrust; now?: number } = {}): Promise<BoxPin> {
  const trust = o.trust ?? defaultTrust();
  const { pin, caDer } = await verifyBox(q, trust, o.now ?? Date.now());
  await rememberBox(trust, pin, caDer);
  return pin;
}

/** Spend the phone ticket on the verified hub before offering sign-in. The claim carries no account credential. */
export async function pairPhone(text: string, o: { trust?: BoxTrust; now?: number } = {}): Promise<{ pin: BoxPin; code: string }> {
  const q = await readJoin(text);
  const trust = o.trust ?? defaultTrust();
  if (!trust.claimPhone) throw new PairError('unsupported', 'Update the OneMind app to use phone pairing codes.');
  const { pin, caDer } = await verifyBox(q, trust, o.now ?? Date.now());
  let status: number;
  try {
    status = await trust.claimPhone(pin.hubUrl, caDer, q.code);
  } catch {
    throw new PairError('unreachable', `Could not confirm pairing at ${host(pin.hubUrl)}. Check that the box is on and that this phone is on the same Wi-Fi, then show a fresh code.`);
  }
  if (status === 409 || status === 204) await markUsed(q.code);
  if (status === 409) throw new PairError('replay', 'This phone pairing code was already used. Show a fresh Phone code.');
  if (status === 401) throw new PairError('expired', 'This phone pairing code is invalid or expired. Show a fresh Phone code.');
  if (status === 429) throw new PairError('rate_limited', 'Too many pairing attempts. Wait and try again with a fresh Phone code.');
  if (status === 404 || status === 405) throw new PairError('unsupported', 'This hub does not support single-use phone pairing. Update the hub or sign in using its address.');
  if (status !== 204) throw new PairError('rejected', 'The box did not confirm phone pairing. Show a fresh Phone code and try again.');
  await rememberBox(trust, pin, caDer);
  return { pin, code: q.code };
}

/**
 * What the Connect screen tells the person after pairing. Only `pinned` mode (the Android module) pins the box
 * CA in the app's own TLS; in `system` mode (iPhone, or a build without the module) nothing is pinned and the
 * phone's own trust store decides every later connection, so the text must not claim a pin.
 */
export function trustNotice(pin: Pick<BoxPin, 'hubUrl' | 'mode'>): string {
  const at = host(pin.hubUrl);
  return pin.mode === 'pinned'
    ? `This phone now trusts the box at ${at}: its certificate matched the code and is pinned here.`
    : `The box at ${at} served the certificate the code shows. This phone does not pin it: only the phone's own trust store checks later connections.`;
}

/**
 * Finish with the enrolment code the owner made for this person (People on the dashboard): the box claims
 * the code once and answers with a session that renews itself. Only to an https hub (the pinned box).
 */
export async function enrolWithCode(
  hubUrl: string,
  f: { code: string; username?: string; password: string },
  o: { fetchFn?: FetchLike } = {},
): Promise<LiveConnection> {
  if (!hubUrl.startsWith('https://')) throw new PairError('insecure', 'Enrolment needs the box’s https address; nothing was sent.');
  const code = f.code.trim();
  if (await wasUsed(code)) throw new PairError('replay', 'This enrolment code was already used on this phone. Ask the owner for a new one.');
  const fetchFn = o.fetchFn ?? ((u, i) => fetch(u, i));
  let res: Response;
  try {
    res = await fetchFn(`${hubUrl}/v1/auth/enrol`, {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'OneMind-API-Version': '1', [PROTOCOL_HEADER]: String(PROTOCOL_VERSION) },
      body: JSON.stringify({ code, password: f.password, client: 'app', ...(f.username?.trim() ? { username: f.username.trim() } : {}) }),
    });
  } catch {
    throw new PairError('unreachable', "Could not reach the box to join. Check that it is on and this phone is on the same Wi-Fi.");
  }
  let data: unknown;
  try {
    data = await res.json();
  } catch {
    data = undefined;
  }
  if (!res.ok) {
    const e = errorFrom(res.status, data, res.headers.get('Retry-After'));
    if (e.reason === 'code_used') {
      await markUsed(code);
      throw new PairError('replay', 'This enrolment code was already used. Ask the owner for a new one.');
    }
    if (res.status === 401 || e.code === 'expired' || e.reason === 'code_unknown')
      throw new PairError('expired', 'This enrolment code has expired or is not known on this box. Codes last 24 hours; ask the owner for a new one.');
    if (res.status === 409 || res.status === 422) throw new PairError('rejected', e.message);
    throw e;
  }
  const r = data as Partial<LoginResult> | undefined;
  if (!r || typeof r.access_token !== 'string') throw new PairError('rejected', 'The box answered without a session.');
  await markUsed(code);
  // A hub session (like passkey sign-in): short-lived bearer renewed with the refresh token (session.tsx).
  return {
    mode: 'live',
    hubUrl,
    token: r.access_token,
    auth: 'passkey',
    ...(r.expires_at ? { expiresAt: r.expires_at } : {}),
    ...(r.refresh_token ? { refreshToken: r.refresh_token } : {}),
  };
}
