// SPDX-License-Identifier: Apache-2.0
// Which way the phone reaches the box right now (G5): on the home network, through the box's own mesh
// (the Tailscale client pointed at the box's coordinator, NETWORKING.md §5), or over an outside address.
// Read from the address alone; nothing is sent. A mesh address is in the carrier-grade NAT block that Headscale
// hands out (first number 100, second 64 to 127), the mesh IPv6 block, a Tailscale name or the box's own
// internal names.
export type PathKind = 'lan' | 'mesh' | 'outside' | 'unknown';

export interface ConnectionPath {
  kind: PathKind;
  /** Short badge text. */
  label: string;
  /** One plain sentence for the person. */
  detail: string;
}

/** A saved address identifies a path. A successful refresh confirms reachability. */
export function hubReachability(hasError: boolean, fetchedAt?: number) {
  if (hasError) return 'offline';
  return fetchedAt === undefined ? 'checking' : 'connected';
}

function ipv4(host: string): number[] | undefined {
  const m = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec(host);
  if (!m) return undefined;
  const p = m.slice(1).map(Number);
  return p.every((n) => n <= 255) ? p : undefined;
}

const MESH: ConnectionPath = { kind: 'mesh', label: 'Mesh', detail: 'Through your box’s private mesh (Tailscale), so it works away from home.' };
const LAN: ConnectionPath = { kind: 'lan', label: 'Home network', detail: 'Directly on the same network as your box.' };
const OUTSIDE: ConnectionPath = { kind: 'outside', label: 'Internet address', detail: 'Over the box’s outside address on the internet.' };

export function connectionPath(hubUrl: string): ConnectionPath {
  let host: string;
  try {
    host = new URL(hubUrl).hostname.toLowerCase().replace(/^\[|\]$/g, '');
  } catch {
    return { kind: 'unknown', label: 'Unknown', detail: 'The box address could not be read.' };
  }
  const v4 = ipv4(host);
  if (v4) {
    const [a, b] = v4 as [number, number];
    if (a === 100 && b >= 64 && b <= 127) return MESH;
    if (a === 10 || a === 127 || (a === 192 && b === 168) || (a === 172 && b >= 16 && b <= 31) || (a === 169 && b === 254)) return LAN;
    return OUTSIDE;
  }
  if (host.includes(':')) {
    if (host.startsWith('fd7a:115c:a1e0')) return MESH;
    return host === '::1' || /^f[cd]/.test(host) || host.startsWith('fe80') ? LAN : OUTSIDE;
  }
  if (host.endsWith('.ts.net') || host.endsWith('.onemind.internal')) return MESH;
  if (host === 'localhost' || !host.includes('.') || /\.(local|lan|home\.arpa)$/.test(host)) return LAN;
  return OUTSIDE;
}
