// SPDX-License-Identifier: Apache-2.0
// G10: the OneMind app is the box's Headscale mesh client. After the phone pairs from the join QR
// (onemind-join:v2, pair.ts pinned the box CA from its `ca=`) and the owner signs in, "Reach from anywhere"
// asks the box for a one-time key (POST /v1/mesh/device-keys; the hub names the step-up, the phone confirms
// with its biometric-unlocked passkey) and hands it once to the native mesh client. Headscale on the box
// only: a payload naming any other coordinator, a CA other than the pinned one, a key that is not single-use
// or short-lived, or routes beyond the mesh ranges (split tunnel) is refused and nothing is started.
// The key is never stored: the secure store keeps only the mesh state below. Native module: ./vpn.ts.
import type { MeshDeviceKey, MeshDeviceKeyBody, OneMindApi } from '../api/client';
import { deleteSecret, loadSecret, saveSecret } from '../storage';
import type { MeshVpn, VpnStatus } from './vpn';

export type MeshJoinReason = 'shape' | 'provider' | 'control_url' | 'hosted' | 'ca' | 'key' | 'expired' | 'routes' | 'names';

export class MeshJoinError extends Error {
  constructor(readonly reason: MeshJoinReason, message: string) {
    super(message);
    this.name = 'MeshJoinError';
  }
}

/** What the phone keeps (secure store, never the key). */
export interface MeshState {
  provider: 'headscale';
  controlUrl: string;
  ca: string;
  user: string;
  hubName: string;
  names: string[];
  routes: string[];
  keyId: string;
  joinedAt: string;
}

const STORE = 'onemind.mesh.v1';
/** The box's mesh ranges (core/onemind_core/ca.py MESH_NETS): the only traffic the tunnel carries. */
export const MESH_ROUTES = ['100.64.0.0/10', 'fd7a:115c:a1e0::/48'] as const;
const MAX_TTL_MS = 15 * 60_000;
const HTTPS_ORIGIN = /^https:\/\/([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*)(:\d{1,5})?\/?$/;
// Founder rule: the box's own Headscale only, never Tailscale's hosted control plane.
const HOSTED = /(^|\.)(tailscale\.com|tailscale\.io|ts\.net)$/;
const MESH_NAME = /^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+onemind\.internal$/;
const fail = (reason: MeshJoinReason, message: string): never => {
  throw new MeshJoinError(reason, message);
};

/** Check the box's answer against the CA this phone pinned from the join QR. Throws MeshJoinError. */
export function parseMeshJoin(raw: unknown, pinnedCa: string, now: number): MeshDeviceKey {
  const o = (typeof raw === 'object' && raw !== null && !Array.isArray(raw) ? raw : fail('shape', 'The box sent no mesh key.')) as Record<string, unknown>;
  const str = (k: string) => (typeof o[k] === 'string' ? (o[k] as string) : fail('shape', `The mesh key has no ${k}.`));
  const list = (k: string) => (Array.isArray(o[k]) && (o[k] as unknown[]).every((x) => typeof x === 'string') ? (o[k] as string[]) : fail('shape', `The mesh key has no ${k}.`));
  if (o.v !== 1 || o.single_use !== true) fail('shape', 'This mesh key is not a single-use v1 key; nothing was started.');
  if (o.provider !== 'headscale') fail('provider', 'The box offered a mesh other than its own Headscale; nothing was started.');
  const host = HTTPS_ORIGIN.exec(str('control_url'))?.[1] ?? fail('control_url', 'The mesh control address is not a plain https address; nothing was started.');
  if (HOSTED.test(host)) fail('hosted', 'The mesh key points at a hosted Tailscale service, not your box; nothing was started.');
  if (str('ca_sha256') !== pinnedCa) fail('ca', 'The mesh key names a different box certificate than the one this phone paired with; nothing was started.');
  if (!/^[A-Za-z0-9_-]{16,256}$/.test(str('auth_key')) || !/^[0-9]{1,20}$/.test(str('key_id'))) fail('key', 'The mesh key is malformed.');
  if (!/^person-[a-z0-9-]{1,60}$/.test(str('user'))) fail('key', 'The mesh key is not for a person on this box.');
  const exp = Date.parse(str('expires_at'));
  if (!(exp > now) || exp - now > MAX_TTL_MS) fail('expired', 'The mesh key has expired or is not short-lived; ask again.');
  const routes = list('routes');
  if (routes.length === 0 || routes.some((r) => !(MESH_ROUTES as readonly string[]).includes(r)))
    fail('routes', 'The mesh key asks to route more than the box mesh; nothing was started.');
  if (!MESH_NAME.test(str('hub_name')) || !list('names').every((n) => MESH_NAME.test(n))) fail('names', 'The mesh key names hosts outside the box mesh.');
  return o as unknown as MeshDeviceKey;
}

export async function loadMeshState(): Promise<MeshState | undefined> {
  try {
    const s = JSON.parse((await loadSecret(STORE)) ?? 'null') as MeshState | null;
    return s && s.provider === 'headscale' && typeof s.controlUrl === 'string' && typeof s.ca === 'string' ? s : undefined;
  } catch {
    return undefined;
  }
}

/** Stop the tunnel and forget the mesh here. The box keeps the device until the owner removes it. */
export async function leaveMesh(vpn: MeshVpn | undefined): Promise<void> {
  await vpn?.stop().catch(() => undefined);
  await deleteSecret(STORE);
}

/**
 * Ask for a key, check it, hand it once to the native client, keep the state. Without the native module
 * nothing is asked for, so no key is minted that this build could not use.
 */
export async function joinMesh(
  api: Pick<OneMindApi, 'meshDeviceKey'>,
  vpn: MeshVpn | undefined,
  o: { pinnedCa: string | undefined; label: string; platform: MeshDeviceKeyBody['platform']; now?: () => number },
): Promise<MeshState> {
  if (!vpn) throw new MeshJoinError('shape', 'This build of the app has no mesh client.');
  if (!api.meshDeviceKey) throw new MeshJoinError('shape', 'This box does not hand out mesh keys yet.');
  if (!o.pinnedCa) throw new MeshJoinError('ca', "Pair this phone with the box's QR code first, so it knows the box certificate.");
  const now = o.now ?? Date.now;
  const body: MeshDeviceKeyBody = { label: o.label, platform: o.platform, owner_approval: true, biometric_step_up: true };
  const k = parseMeshJoin(await api.meshDeviceKey(body), o.pinnedCa, now());
  await vpn.start({ controlUrl: k.control_url, authKey: k.auth_key, caSha256: k.ca_sha256, routes: k.routes, hostname: o.label });
  const state: MeshState = {
    provider: 'headscale', controlUrl: k.control_url, ca: k.ca_sha256, user: k.user, hubName: k.hub_name,
    names: k.names, routes: k.routes, keyId: k.key_id, joinedAt: new Date(now()).toISOString(),
  };
  await saveSecret(STORE, JSON.stringify(state));
  return state;
}

/** The line Settings shows. */
export function meshNotice(state: MeshState | undefined, status: VpnStatus | 'no_module'): string {
  if (status === 'no_module') return 'This build has no mesh client. The app reaches your box over your home network, its domain or relay.';
  if (!state) return 'Reach from anywhere is off. Turn it on to reach your box and its apps from anywhere, through your box alone.';
  if (status === 'connected') return 'Reach from anywhere: connected via your box';
  if (status === 'other_vpn') return 'Another VPN is on, so the mesh is paused. The app falls back to your home network, domain or relay.';
  if (status === 'connecting') return 'Reach from anywhere: connecting to your box…';
  return 'Reach from anywhere is set up but not connected. The app uses your home network, domain or relay until it is.';
}
