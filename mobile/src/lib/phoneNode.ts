// SPDX-License-Identifier: Apache-2.0
// G8: this phone as a light node of the box. It reports battery, storage and network, and its position only
// while the person has switched that on; it lends a sensor only after an approval the person accepts on the
// phone at that moment. Everything is off until switched on, and nothing here runs a workload for the box.
import * as Battery from 'expo-battery';
import * as Network from 'expo-network';
import { AppState } from 'react-native';
import type { OneMindApi } from '../api/client';
import type { PhoneNetwork, PhoneNodeReport, PhoneSensor, PhoneSensorRequest } from '../api/types';
import { currentPosition, type PhonePosition } from '../device/location';
import { Paths } from '../device/files';
import { loadSecret, saveSecret } from '../storage';
import { uuidv4 as uuid } from './uuid';

export const SENSORS: ReadonlyArray<{ id: PhoneSensor; label: string; detail: string }> = [
  { id: 'camera', label: 'Camera', detail: 'A photo or a look through the camera, when you allow it' },
  { id: 'microphone', label: 'Microphone', detail: 'A short recording, when you allow it' },
  { id: 'gps', label: 'Location', detail: 'One fix of where this phone is, when you allow it' },
  { id: 'notifications', label: 'Notifications', detail: 'Show a message on this phone, when you allow it' },
];

export interface PhoneNodeSettings {
  /** Tell the box about this phone (battery, storage, network). Off by default. */
  report: boolean;
  /** Also say where it is. Needs `report`. */
  sharePosition: boolean;
  /** Sensors a request may ask for. Each use still needs an approval on this phone. */
  lends: PhoneSensor[];
}

export const OFF: PhoneNodeSettings = { report: false, sharePosition: false, lends: [] };
const KEY = 'onemind.phonenode.v1';
export const REPORT_EVERY_MS = 60_000;
export const POLL_EVERY_MS = 10_000;

export function parseSettings(raw: string | null): PhoneNodeSettings {
  try {
    const v = JSON.parse(raw ?? '') as Partial<PhoneNodeSettings>;
    const known = SENSORS.map((x) => x.id);
    const report = v.report === true;
    return {
      report,
      sharePosition: report && v.sharePosition === true,
      lends: report && Array.isArray(v.lends) ? known.filter((id) => v.lends!.includes(id)) : [],
    };
  } catch {
    return OFF;
  }
}

export async function loadSettings(): Promise<PhoneNodeSettings> {
  return parseSettings(await loadSecret(KEY).catch(() => null));
}

export function saveSettings(next: PhoneNodeSettings): Promise<void> {
  return saveSecret(KEY, JSON.stringify(parseSettings(JSON.stringify(next))));
}

export interface Snapshot {
  batteryLevel: number | null;
  charging: boolean | null;
  freeBytes: number | null;
  totalBytes: number | null;
  network: PhoneNetwork;
  position?: PhonePosition;
}

/** The report the box gets: a position only with the person's switch, a sensor only if lent. */
export function buildReport(label: string, snap: Snapshot, settings: PhoneNodeSettings): PhoneNodeReport {
  const fix = settings.sharePosition ? snap.position : undefined;
  const pct = snap.batteryLevel == null || snap.batteryLevel < 0 ? null : Math.min(100, Math.max(0, Math.round(snap.batteryLevel * 100)));
  return {
    label: label.slice(0, 80) || 'Phone',
    battery_pct: pct,
    charging: snap.charging,
    storage_free_bytes: snap.freeBytes,
    storage_total_bytes: snap.totalBytes != null && snap.freeBytes != null && snap.freeBytes > snap.totalBytes ? snap.freeBytes : snap.totalBytes,
    network: snap.network,
    share_position: settings.sharePosition,
    ...(fix ? { latitude: fix.latitude, longitude: fix.longitude, accuracy_m: Math.round(fix.accuracyMeters) } : {}),
    lends: settings.lends,
  };
}

function networkOf(s: Network.NetworkState): PhoneNetwork {
  if (s.isConnected === false || s.isInternetReachable === false) return 'offline';
  switch (s.type) {
    case Network.NetworkStateType.WIFI: return 'wifi';
    case Network.NetworkStateType.CELLULAR: return 'cellular';
    case Network.NetworkStateType.ETHERNET: return 'ethernet';
    default: return 'other';
  }
}

/** Read this phone now. A reading the phone cannot give stays null; nothing is invented. */
export async function readSnapshot(settings: PhoneNodeSettings): Promise<Snapshot> {
  const [level, state, net] = await Promise.all([
    Battery.getBatteryLevelAsync().catch(() => -1),
    Battery.getBatteryStateAsync().catch(() => Battery.BatteryState.UNKNOWN),
    Network.getNetworkStateAsync().catch(() => ({}) as Network.NetworkState),
  ]);
  const snap: Snapshot = {
    batteryLevel: level,
    charging: state === Battery.BatteryState.UNKNOWN ? null : state === Battery.BatteryState.CHARGING || state === Battery.BatteryState.FULL,
    freeBytes: safe(() => Paths.availableDiskSpace),
    totalBytes: safe(() => Paths.totalDiskSpace),
    network: networkOf(net),
  };
  // A fix only while the app is open and location is allowed; otherwise the box is told no position.
  if (settings.sharePosition && AppState.currentState === 'active') snap.position = await currentPosition().catch(() => undefined);
  return snap;
}

function safe(read: () => number): number | null {
  try {
    const v = read();
    return Number.isFinite(v) && v >= 0 ? v : null;
  } catch {
    return null;
  }
}

export async function reportNow(api: OneMindApi, label: string, settings: PhoneNodeSettings, read = readSnapshot) {
  return api.reportPhoneNode(buildReport(label, await read(settings), settings), uuid());
}

/** Wording of the approval the person sees on the phone. */
export function askText(r: PhoneSensorRequest): { title: string; body: string } {
  const what = SENSORS.find((x) => x.id === r.sensor)?.label.toLowerCase() ?? r.sensor;
  return { title: `Allow your box to use the ${what}?`, body: `${r.requested_by} asks: ${r.reason}\n\nAllowing lends it for five minutes. Deny, or ignore this, and nothing runs.` };
}
