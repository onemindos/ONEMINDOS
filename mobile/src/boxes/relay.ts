// SPDX-License-Identifier: Apache-2.0
// Away from home through the owner's own relay (NETWORKING.md §4.4; Remote access, founder 2026-12-13). The box
// tells a signed-in phone its relay (`away.relay` of GET /v1/mesh/reach, the owner API behind Settings > Remote
// access). On Android the phone then reaches the box at its own name, https://hub.onemind.internal, which the
// native box-trust module resolves to the relay's public addresses; for that name only the box CA this phone
// paired with is trusted (modules/onemind-box-trust BoxNames.kt), so a relay with any other certificate never sees
// a request. Where the pin cannot cover the app's own HTTPS (iPhone for now), no relay is used at all.
import type { BoxTrust } from '../pair/trust';

/** The address the phone asks for on the relay path: the box's own name, which its certificate always carries. */
export const RELAY_ADDRESS = 'https://hub.onemind.internal';

const NAME = /^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$/;
const NOT_PUBLIC = /\.(local|internal|lan|home|home\.arpa|localhost|invalid|test)$/;

function homeOrMeshV4(host: string): boolean {
  const m = /^(\d{1,3})\.(\d{1,3})\.\d{1,3}\.\d{1,3}$/.exec(host);
  if (!m) return false;
  const [a, b] = [Number(m[1]), Number(m[2])];
  return a === 0 || a === 10 || a === 127 || (a === 100 && b >= 64 && b <= 127) || (a === 169 && b === 254) ||
    (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) || (a === 198 && (b === 18 || b === 19)) || a >= 224;
}

/** The relay host from the box's answer: an https address on a public name or public IPv4, port 443; else undefined. */
export function relayHostOf(view: unknown): string | undefined {
  const away = typeof view === 'object' && view !== null ? (view as { away?: unknown }).away : undefined;
  const raw = typeof away === 'object' && away !== null ? (away as { relay?: unknown }).relay : undefined;
  if (typeof raw !== 'string') return undefined;
  let u: URL;
  try {
    u = new URL(raw);
  } catch {
    return undefined;
  }
  if (u.protocol !== 'https:' || u.username || u.password || (u.port && u.port !== '443') || (u.pathname !== '/' && u.pathname !== '') || u.search || u.hash)
    return undefined;
  const host = u.hostname.toLowerCase().replace(/\.$/, '');
  if (host.includes(':') || host.startsWith('[')) return undefined; // IPv6 literals: not offered by the box today
  if (/^\d{1,3}(\.\d{1,3}){3}$/.test(host)) return homeOrMeshV4(host) ? undefined : host;
  return NAME.test(host) && !NOT_PUBLIC.test(host) ? host : undefined;
}

/**
 * Ask the box for its relay and hand it to the native trust (or clear it). Only where the box CA pin covers the
 * app's own HTTPS; elsewhere nothing is set and undefined is returned. A box that cannot answer leaves things as
 * they were (the phone may simply be away with no way in yet).
 */
export async function learnRelay(read: (() => Promise<unknown>) | undefined, trust: BoxTrust): Promise<string | undefined> {
  if (trust.mode !== 'pinned' || !trust.setRelay || !read) return undefined;
  let view: unknown;
  try {
    view = await read();
  } catch {
    return trust.relay?.() ?? undefined;
  }
  const host = relayHostOf(view);
  trust.setRelay(host ?? null);
  return host;
}

/** The saved addresses plus the relay path last (home first, then the mesh, then the relay). */
export function withRelay(addresses: string[], trust: BoxTrust): string[] {
  return trust.mode === 'pinned' && trust.relay?.() && !addresses.includes(RELAY_ADDRESS) ? [...addresses, RELAY_ADDRESS] : addresses;
}
