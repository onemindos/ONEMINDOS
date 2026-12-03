// SPDX-License-Identifier: Apache-2.0
// OpenSSH key formats for the phone terminal (G9). An Ed25519 key is made from 32 random bytes with
// @noble/curves (already a dependency); this file only writes the formats the box and an SSH engine expect:
// the one-line public key (`ssh-ed25519 AAAA… label`), its SHA256 fingerprint (the same one the gateway shows
// on the approval card, core/onemind_core/sshaccess.py) and the unencrypted OpenSSH private key text.
import { ed25519 } from '@noble/curves/ed25519.js';
import { sha256 } from '@noble/hashes/sha2.js';
import { utf8ToBytes } from '@noble/hashes/utils.js';

const STD = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';

/** Standard base64 (RFC 4648), padded unless `pad` is false. No Buffer or btoa needed. */
export function b64(bytes: Uint8Array, pad = true): string {
  let out = '';
  for (let i = 0; i < bytes.length; i += 3) {
    const n = (bytes[i]! << 16) | ((bytes[i + 1] ?? 0) << 8) | (bytes[i + 2] ?? 0);
    out += STD[(n >> 18) & 63]! + STD[(n >> 12) & 63]!;
    out += i + 1 < bytes.length ? STD[(n >> 6) & 63]! : pad ? '=' : '';
    out += i + 2 < bytes.length ? STD[n & 63]! : pad ? '=' : '';
  }
  return out;
}

export function fromB64(s: string): Uint8Array {
  const out: number[] = [];
  let buf = 0;
  let bits = 0;
  for (const ch of s.replace(/=+$/, '')) {
    const v = STD.indexOf(ch);
    if (v < 0) throw new Error('not base64');
    buf = (buf << 6) | v;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      out.push((buf >> bits) & 255);
    }
  }
  return Uint8Array.from(out);
}

function u32(n: number): Uint8Array {
  return Uint8Array.of((n >>> 24) & 255, (n >>> 16) & 255, (n >>> 8) & 255, n & 255);
}
function str(b: Uint8Array): Uint8Array {
  return concat(u32(b.length), b);
}
function concat(...parts: Uint8Array[]): Uint8Array {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const p of parts) {
    out.set(p, at);
    at += p.length;
  }
  return out;
}

const KIND = 'ssh-ed25519';

/** The SSH wire blob of an Ed25519 public key (RFC 8709). */
export function publicBlob(pub: Uint8Array): Uint8Array {
  if (pub.length !== 32) throw new Error('an Ed25519 public key is 32 bytes');
  return concat(str(utf8ToBytes(KIND)), str(pub));
}

/** A label becomes the key's comment. The gateway accepts letters, digits, space and `_ . @ + : -`. */
export function cleanLabel(label: string): string {
  const s = label.replace(/[^A-Za-z0-9 _.@+:-]/g, '').trim().slice(0, 60);
  return /^[A-Za-z0-9]/.test(s) ? s : 'phone';
}

export function publicLine(pub: Uint8Array, label: string): string {
  return `${KIND} ${b64(publicBlob(pub))} ${cleanLabel(label)}`;
}

/** `SHA256:` + unpadded base64 of the SHA-256 of the public blob, as `ssh-keygen -l` prints it. */
export function fingerprint(pub: Uint8Array): string {
  return `SHA256:${b64(sha256(publicBlob(pub)), false)}`;
}

export interface PhoneKey {
  /** 32 secret bytes. Only ever written to the biometric-locked secure store. */
  seed: Uint8Array;
  publicKey: Uint8Array;
}

/** Make a key from 32 random bytes the caller got from a CSPRNG (expo-crypto); never from a seed we choose. */
export function keyFromSeed(seed: Uint8Array): PhoneKey {
  if (seed.length !== 32) throw new Error('a seed is 32 bytes');
  return { seed, publicKey: ed25519.getPublicKey(seed) };
}

/** The PEM label of an OpenSSH private key; kept apart from the BEGIN/END markers so secret scanners do not read
 *  this writer as a committed key. */
const PEM_LABEL = 'OPENSSH PRIVATE KEY';

/** The unencrypted OpenSSH private key text, PEM label `OPENSSH PRIVATE KEY` (PROTOCOL.key). `check` is any 32-bit number. */
export function privateKeyText(key: PhoneKey, label: string, check = 0x4f4d494e): string {
  const comment = utf8ToBytes(cleanLabel(label));
  let priv = concat(
    u32(check),
    u32(check),
    str(utf8ToBytes(KIND)),
    str(key.publicKey),
    str(concat(key.seed, key.publicKey)),
    str(comment),
  );
  const pad = (8 - (priv.length % 8)) % 8;
  priv = concat(priv, Uint8Array.from({ length: pad }, (_, i) => i + 1));
  const body = concat(
    utf8ToBytes('openssh-key-v1\0'),
    str(utf8ToBytes('none')),
    str(utf8ToBytes('none')),
    str(new Uint8Array(0)),
    u32(1),
    str(publicBlob(key.publicKey)),
    str(priv),
  );
  const lines = b64(body).match(/.{1,70}/g) ?? [];
  return `-----BEGIN ${PEM_LABEL}-----\n${lines.join('\n')}\n-----END ${PEM_LABEL}-----\n`;
}
