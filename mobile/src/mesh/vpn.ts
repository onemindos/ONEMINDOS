// SPDX-License-Identifier: Apache-2.0
// The native mesh client (G10), behind a build flag. EXPO_PUBLIC_ONEMIND_MESH_VPN=1 (inlined at build
// time) turns on the lookup of the native module OneMindMeshVpn: Android VpnService and iOS/macOS Network
// Extension packet tunnel around the open-source Tailscale client core, pointed at the box's Headscale.
// Libraries, licences and build steps: mobile/docs/mesh-client.md. Without the flag, in tests, in Expo Go
// and in every build without the module, `meshVpn()` is undefined and Settings says so plainly.
import { requireOptionalNativeModule } from 'expo';

export type VpnStatus = 'connected' | 'connecting' | 'stopped' | 'other_vpn';

export interface MeshVpnConfig {
  /** The box's Headscale (https, checked by parseMeshJoin). */
  controlUrl: string;
  /** Single-use, 10-minute pre-auth key; the native side spends it at once and never writes it to disk. */
  authKey: string;
  /** sha256 hex of the box CA the control URL's TLS chain must verify to. */
  caSha256: string;
  /** Split tunnel: only these prefixes go through the mesh. */
  routes: string[];
  hostname: string;
}

export interface MeshVpn {
  /** Asks the OS for VPN consent (Android) or installs the tunnel profile (Apple), then joins. */
  start(cfg: MeshVpnConfig): Promise<void>;
  stop(): Promise<void>;
  status(): Promise<VpnStatus>;
}

export function meshVpnEnabled(flag: string | undefined = process.env.EXPO_PUBLIC_ONEMIND_MESH_VPN): boolean {
  return flag === '1';
}

export function meshVpn(flag?: string): MeshVpn | undefined {
  return meshVpnEnabled(flag) ? (requireOptionalNativeModule<MeshVpn>('OneMindMeshVpn') ?? undefined) : undefined;
}
