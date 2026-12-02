// SPDX-License-Identifier: Apache-2.0
// The contact's side of recovery and legacy (F-01, F-02 of the final review): the keys and proofs a person's own
// browser makes when they accept an invite, and the contact token it keeps. Same protocol as `onemind <role> contact`:
// ECDSA P-256 / SHA-256 over a domain-separated text (WebCrypto signs r||s, which the gateway accepts). The key is a
// software key ("software"), kept with the contact token in this browser's storage; it can only confirm a recovery.
export type ContactRole = 'recovery' | 'legacy';
export interface ContactCred { role: ContactRole; contactId: string; token: string; key: JsonWebKey; accessKey?: string }

const STORE = 'onemind.contact.v1';
const enc = new TextEncoder();
const b64url = (b: ArrayBuffer | Uint8Array) => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const hex = (b: ArrayBuffer) => [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, '0')).join('');
const sha256 = (s: string | ArrayBuffer) => crypto.subtle.digest('SHA-256', typeof s === 'string' ? enc.encode(s) : s);

export function loadContacts(): ContactCred[] {
  try {
    const rows: unknown = JSON.parse(localStorage.getItem(STORE) ?? '[]');
    return Array.isArray(rows) ? (rows as ContactCred[]).filter((c) => c && typeof c.token === 'string') : [];
  } catch {
    return [];
  }
}
export function saveContacts(rows: ContactCred[]): void {
  if (rows.length === 0) localStorage.removeItem(STORE);
  else localStorage.setItem(STORE, JSON.stringify(rows));
}

/** The role and invite id the box signed into an invite text (the box verifies the signature when we accept). */
export function readInvite(text: string): { role: ContactRole; inviteId: string; nonce: string } {
  const parts = text.trim().split('.');
  if (parts.length !== 3 || parts[0] !== 'omri1') throw new Error('This is not a OneMind invite: it starts with omri1.');
  try {
    const p = JSON.parse(atob((parts[1] ?? '').replace(/-/g, '+').replace(/_/g, '/'))) as Record<string, unknown>;
    if ((p.role === 'recovery' || p.role === 'legacy') && typeof p.invite_id === 'string' && typeof p.nonce === 'string') {
      return { role: p.role, inviteId: p.invite_id, nonce: p.nonce };
    }
  } catch { /* fall through */ }
  throw new Error('The invite text is damaged. Copy it again.');
}

async function sign(key: CryptoKey, text: string): Promise<string> {
  return b64url(await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, key, enc.encode(text)));
}
const privateKey = (jwk: JsonWebKey) => crypto.subtle.importKey('jwk', jwk, { name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign']);

/** A new contact key and the accept body: the key signs the invite id, the nonce hash and its own fingerprint. */
export async function makeAccept(invite: string, label: string) {
  const { role, inviteId, nonce } = readInvite(invite);
  const pair = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
  const spki = await crypto.subtle.exportKey('spki', pair.publicKey);
  const proof = await sign(pair.privateKey, ['onemind-recovery-accept-v1', inviteId, hex(await sha256('recovery-invite\n' + nonce)), 'sha256:' + hex(await sha256(spki))].join('\n'));
  const body = { invite: invite.trim(), public_key: b64url(spki), key_kind: 'software', device_label: label, proof };
  return { role, inviteId, body, key: await crypto.subtle.exportKey('jwk', pair.privateKey) };
}

/** The signature for `vouch`: the number the person picked, bound to this request and its challenge. */
export async function signVouch(cred: ContactCred, requestId: string, picked: string, challenge: string): Promise<string> {
  return sign(await privateKey(cred.key), ['onemind-recovery-vouch-v1', requestId, picked, challenge].join('\n'));
}

export async function certificateBase64(file: File): Promise<string> {
  if (file.size > 180 * 1024) throw new Error('The certificate is larger than 180 KiB. Send a smaller scan.');
  const bytes = new Uint8Array(await file.arrayBuffer());
  let bin = '';
  for (let i = 0; i < bytes.length; i += 8192) bin += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return btoa(bin);
}
