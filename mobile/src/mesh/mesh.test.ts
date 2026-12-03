// SPDX-License-Identifier: Apache-2.0
// G10: the phone reads the box's mesh join payload only against the CA it pinned from the join QR
// (onemind-join:v2), refuses any other coordinator, a long-lived or reusable key, and routes beyond the box
// mesh, and never stores the key. The box and the native client here are test doubles.
import type { MeshDeviceKey, MeshDeviceKeyBody } from '../api/client';
import { toB64url } from '../lib/device';
import { parseJoinQR } from '../pair/joinqr';
import { loadPin, trustBox } from '../pair/pair';
import { caSha256, type BoxTrust } from '../pair/trust';
import { loadSecret } from '../storage';
import { joinMesh, leaveMesh, loadMeshState, MeshJoinError, meshNotice, parseMeshJoin } from './mesh';
import { meshVpn, meshVpnEnabled, type MeshVpn, type MeshVpnConfig } from './vpn';

const BOX_CA = new TextEncoder().encode('box CA certificate (DER stand-in)');
const CA = caSha256(BOX_CA);
const NOW = Date.parse('2026-12-01T10:00:00Z');
const KEY = 'a'.repeat(48);

const payload = (over: Record<string, unknown> = {}): MeshDeviceKey => ({
  v: 1, provider: 'headscale', control_url: 'https://control.onemind.internal:8444', ca_sha256: CA, auth_key: KEY,
  key_id: '12', expires_at: '2026-12-01T10:10:00Z', single_use: true, user: 'person-usr-01m8w3', hub_name: 'hub.onemind.internal',
  names: ['photos.apps.onemind.internal'], routes: ['100.64.0.0/10', 'fd7a:115c:a1e0::/48'], ...over,
} as MeshDeviceKey);

const reason = (f: () => unknown) => {
  try {
    f();
  } catch (e) {
    return e instanceof MeshJoinError ? e.reason : `not a MeshJoinError: ${String(e)}`;
  }
  return 'accepted';
};

test('a valid payload for the pinned box is accepted', () => {
  expect(parseMeshJoin(payload(), CA, NOW).auth_key).toBe(KEY);
});

test.each<[string, Record<string, unknown>, string]>([
  ['another box certificate', { ca_sha256: 'b'.repeat(64) }, 'ca'],
  ['a hosted Tailscale control plane', { control_url: 'https://controlplane.tailscale.com' }, 'hosted'],
  ['a tailnet name', { control_url: 'https://box.tail1234.ts.net' }, 'hosted'],
  ['plain http', { control_url: 'http://control.onemind.internal:8444' }, 'control_url'],
  ['a URL with a user or path', { control_url: 'https://me@control.onemind.internal/x' }, 'control_url'],
  ['another provider', { provider: 'tailscale' }, 'provider'],
  ['a reusable key', { single_use: false }, 'shape'],
  ['an unknown version', { v: 2 }, 'shape'],
  ['an expired key', { expires_at: '2026-12-01T09:59:59Z' }, 'expired'],
  ['a long-lived key', { expires_at: '2026-12-02T10:00:00Z' }, 'expired'],
  ['a full tunnel', { routes: ['0.0.0.0/0'] }, 'routes'],
  ['no routes', { routes: [] }, 'routes'],
  ['a name outside the mesh', { names: ['bank.example.com'] }, 'names'],
  ['a key with spaces', { auth_key: 'abc def ghi jkl mno' }, 'key'],
  ['a machine user', { user: 'onemind-machines' }, 'key'],
  ['a missing field', { hub_name: undefined }, 'shape'],
])('%s is refused', (_, over, want) => {
  expect(reason(() => parseMeshJoin(payload(over), CA, NOW))).toBe(want);
});

test('an answer that is not an object is refused', () => {
  expect(reason(() => parseMeshJoin(null, CA, NOW))).toBe('shape');
  expect(reason(() => parseMeshJoin([payload()], CA, NOW))).toBe('shape');
});

function fakeVpn(): MeshVpn & { started: MeshVpnConfig[]; stopped: number } {
  const v = {
    started: [] as MeshVpnConfig[], stopped: 0,
    start: async (c: MeshVpnConfig) => void v.started.push(c),
    stop: async () => void (v.stopped += 1),
    status: async () => (v.started.length && !v.stopped ? 'connected' as const : 'stopped' as const),
  };
  return v;
}

const pinnedTrust: BoxTrust = {
  mode: 'pinned',
  probe: async () => ({ servedCa: CA, chainOk: true, caDer: toB64url(BOX_CA) }),
  pin: () => undefined,
  clear: () => undefined,
};

test('after the QR pairing, joining spends one key, starts the tunnel and keeps the state without the key', async () => {
  await trustBox(parseJoinQR(`onemind-join:v2?hub=https%3A%2F%2Fbox1.local&ca=${CA}&code=7KQ4-M2XP-9D3F&kind=phone`), { trust: pinnedTrust });
  const sent: MeshDeviceKeyBody[] = [];
  const api = { meshDeviceKey: async (b: MeshDeviceKeyBody) => (sent.push(b), payload()) };
  const vpn = fakeVpn();
  const state = await joinMesh(api, vpn, { pinnedCa: (await loadPin())?.ca, label: 'Zeus phone', platform: 'android', now: () => NOW });
  expect(sent).toEqual([{ label: 'Zeus phone', platform: 'android', owner_approval: true, biometric_step_up: true }]);
  expect(vpn.started).toEqual([{ controlUrl: 'https://control.onemind.internal:8444', authKey: KEY, caSha256: CA,
    routes: ['100.64.0.0/10', 'fd7a:115c:a1e0::/48'], hostname: 'Zeus phone' }]);
  expect(state.user).toBe('person-usr-01m8w3');
  expect(await loadMeshState()).toEqual(state);
  expect(await loadSecret('onemind.mesh.v1')).not.toContain(KEY);
  expect(meshNotice(state, await vpn.status())).toBe('Reach from anywhere: connected via your box');
  await leaveMesh(vpn);
  expect(vpn.stopped).toBe(1);
  expect(await loadMeshState()).toBeUndefined();
});

test('nothing is asked for without the native client, a QR pin, or with a payload for another box', async () => {
  let asked = 0;
  const api = { meshDeviceKey: async () => (asked++, payload({ ca_sha256: 'c'.repeat(64) })) };
  const o = { pinnedCa: CA, label: 'p', platform: 'ios' as const, now: () => NOW };
  await expect(joinMesh(api, undefined, o)).rejects.toThrow('no mesh client');
  await expect(joinMesh(api, fakeVpn(), { ...o, pinnedCa: undefined })).rejects.toThrow("box's QR code");
  expect(asked).toBe(0);
  const vpn = fakeVpn();
  await expect(joinMesh(api, vpn, o)).rejects.toMatchObject({ reason: 'ca' });
  expect(asked).toBe(1);
  expect(vpn.started).toEqual([]);
  expect(await loadMeshState()).toBeUndefined();
});

test('the native module is looked up only when the build flag is on', () => {
  expect(meshVpnEnabled('1')).toBe(true);
  expect(meshVpnEnabled(undefined)).toBe(false);
  expect(meshVpn('0')).toBeUndefined();
  expect(meshVpn('1')).toBeUndefined(); // the flag is on but this (test) build has no native module
  expect(meshNotice(undefined, 'no_module')).toContain('no mesh client');
  expect(meshNotice(undefined, 'stopped')).toContain('off');
});
