// SPDX-License-Identifier: Apache-2.0
// How the phone checks and trusts the box certificate (issue 716). The join QR carries the sha256 of the
// box CA (core/onemind_core/ca.py ca_fingerprint: sha256 of the DER certificate). Each candidate address is
// asked for /v1/tls/ca.crt; the answer counts only if its sha256 is the one in the QR AND the address's own
// TLS chain verifies to that CA. Then, on Android, the CA is pinned in the app's HTTPS stack
// (modules/onemind-box-trust): no certificate warning and no CA install in the phone's settings.
import { sha256 } from '@noble/hashes/sha2.js';
import { bytesToHex } from '@noble/hashes/utils.js';
import { fetch as expoFetch } from 'expo/fetch';
import { boxTrust, type BoxProbe } from '../../modules/onemind-box-trust';
import type { FetchLike } from '../api/client';
import { toB64url } from '../lib/device';
import { PROTOCOL_HEADER, PROTOCOL_VERSION } from '../lib/protocol';

export type { BoxProbe };

export interface BoxTrust {
  /** `pinned`: the app's own TLS trusts the pinned box CA (Android). `system`: only the OS trust store (iPhone, for now). */
  readonly mode: 'pinned' | 'system';
  probe(url: string): Promise<BoxProbe>;
  claimPhone?(url: string, caDer: string, joinCode: string): Promise<number>;
  pin(caDer: string): void;
  clear(): void;
  /** Android only: route the box's own names through the owner's relay (boxes/relay.ts); box CA only for them. */
  setRelay?(host: string | null): void;
  relay?(): string | null;
}

export const caSha256 = (der: Uint8Array): string => bytesToHex(sha256(der));

const PROBE_TIMEOUT_MS = 6_000;
const CLAIM_TIMEOUT_MS = 10_000;

/** Android: the native module fetches the CA without trusting it first, then checks the chain against it. */
export function nativeTrust(n: NonNullable<typeof boxTrust>): BoxTrust {
  const claimPhone = n.claimPhone?.bind(n);
  return {
    // iPhone's module verifies the CA for the pairing probe and claim but cannot pin the app's other HTTPS.
    mode: n.pinsAppTraffic === false ? 'system' : 'pinned',
    probe: (url) => n.probe(url, PROBE_TIMEOUT_MS),
    ...(claimPhone ? { claimPhone: (url, der, code) => claimPhone(url, der, code, PROTOCOL_VERSION, CLAIM_TIMEOUT_MS) } : {}),
    pin: (der) => n.pin(der),
    clear: () => n.clear(),
    // Only where the pin covers the app's own HTTPS (Android): elsewhere a relay could not be held to the box CA.
    ...(n.pinsAppTraffic !== false && n.setRelay && n.relay
      ? { setRelay: (h: string | null) => n.setRelay!(h), relay: () => n.relay!() }
      : {}),
  };
}

/**
 * Without the module the OS checks the TLS chain itself (a box with only its own CA fails here and the next
 * address is tried); an answer that gets through still has to match the QR's sha256.
 */
export function systemTrust(fetchFn?: FetchLike): BoxTrust {
  const request = fetchFn ?? expoFetch;
  return {
    mode: 'system',
    async probe(url) {
      const ctl = new AbortController();
      const timer = setTimeout(() => ctl.abort(), PROBE_TIMEOUT_MS);
      try {
        const res = await request(`${url}/v1/tls/ca.crt`, {
          credentials: 'omit', redirect: 'error', signal: ctl.signal, headers: { Accept: 'application/x-x509-ca-cert' },
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const der = new Uint8Array(await res.arrayBuffer());
        return { servedCa: caSha256(der), chainOk: true, caDer: toB64url(der) };
      } finally {
        clearTimeout(timer);
      }
    },
    async claimPhone(url, _caDer, joinCode) {
      const ctl = new AbortController();
      const timer = setTimeout(() => ctl.abort(), CLAIM_TIMEOUT_MS);
      try {
        const res = await request(`${url}/v1/fabric/phone-pairings/claim`, {
          method: 'POST', credentials: 'omit', redirect: 'error', signal: ctl.signal,
          headers: { 'Content-Type': 'application/json', 'OneMind-API-Version': '1', [PROTOCOL_HEADER]: String(PROTOCOL_VERSION) },
          body: JSON.stringify({ join_code: joinCode }),
        });
        return res.status;
      } finally {
        clearTimeout(timer);
      }
    },
    pin: () => undefined,
    clear: () => undefined,
  };
}

export function defaultTrust(): BoxTrust {
  return boxTrust ? nativeTrust(boxTrust) : systemTrust();
}
