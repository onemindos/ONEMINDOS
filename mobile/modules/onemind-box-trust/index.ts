// SPDX-License-Identifier: Apache-2.0
// Native box trust provides requests anchored to the box CA for pairing and password sign-in.
// Android also accepts that CA for regular app HTTPS. On iPhone, regular app traffic still uses
// the system trust store. Expo Go does not include this module.
import { requireOptionalNativeModule } from 'expo';

/** What one probe of a candidate address saw. `caDer` is base64url (no padding). */
export interface BoxProbe {
  /** sha256 hex of the CA certificate the address served at /v1/tls/ca.crt. */
  servedCa: string;
  /** The TLS chain the address presented verifies to that CA (and its name matches). */
  chainOk: boolean;
  caDer: string;
}

interface BoxLoginResponse {
  status: number;
  headers: Record<string, string>;
  body: string;
}

export interface BoxTrustNative {
  /** Trust this CA (DER, base64url) for the app's HTTPS from now on; replaces any earlier pin. Kept across restarts. */
  pin(caDer: string): void;
  /** Forget the pinned CA. */
  clear(): void;
  /** sha256 hex of the pinned CA, or null. */
  pinned(): string | null;
  /** Fetch `${url}/v1/tls/ca.crt` without trusting it yet, and check the served chain against it. https only. */
  probe(url: string, timeoutMs: number): Promise<BoxProbe>;
  /** false on iPhone: regular app HTTPS uses the system trust store. */
  pinsAppTraffic?: boolean;
  /** Redeem a phone ticket with only the CA that the probe verified. */
  claimPhone?(url: string, caDer: string, joinCode: string, protocol: number, timeoutMs: number): Promise<number>;
  /** Post a password login to the paired box with its CA as the sole trust anchor. */
  passwordLogin?(url: string, caDer: string, body: string, protocol: number, timeoutMs: number): Promise<BoxLoginResponse>;
}

export const boxTrust: BoxTrustNative | undefined = requireOptionalNativeModule<BoxTrustNative>('OneMindBoxTrust') ?? undefined;
