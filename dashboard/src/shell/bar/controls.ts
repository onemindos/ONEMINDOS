// SPDX-License-Identifier: Apache-2.0
// The one list of what the bar can control on the box, and whether the hub offers it. Every control is drawn in its place
// either way; one without `connect` is drawn switched off with "Not connected yet". The order that brings a control to the
// hub writes its `connect` here and changes nothing else: tiles, sliders, panels and the bar read only this list.
import { createContext, useContext } from 'react';
import { useBrightness, useDoNotDisturb, usePowerAction } from './connected';

export const NOT_CONNECTED = 'Not connected yet';

export interface ToggleControl {
  on: boolean;
  /** What it is doing now, in a few words. */
  state: string;
  busy?: boolean;
  set: (on: boolean) => void;
}
export interface LevelControl {
  /** Null when the box has not been given a value. */
  level: number | null;
  min?: number;
  note?: string;
  busy?: boolean;
  set: (level: number) => void;
  /** Sound only. */
  muted?: boolean;
  setMuted?: (muted: boolean) => void;
}
export interface ChoiceControl<T extends string = string> { value: T | undefined; busy?: boolean; set: (value: T) => void }
export interface PowerControl {
  /** Why the box cannot do it now; undefined when it can. */
  off?: string;
  /** Sends the request. The answer is the request that now waits for an owner. */
  ask: () => Promise<{ id: string }>;
}
export type PowerMode = 'saver' | 'balanced' | 'performance';

interface Kinds {
  wifi: ToggleControl;
  bluetooth: ToggleControl;
  sound: LevelControl;
  brightness: LevelControl;
  doNotDisturb: ToggleControl;
  powerMode: ChoiceControl<PowerMode>;
  sleep: PowerControl;
  restart: PowerControl;
  shutdown: PowerControl;
}
export type ControlId = keyof Kinds;
export type Controls = { readonly [K in ControlId]: {
  /** What Debian does it with. */
  debian: string;
  /** Its page in Settings, once there is one. */
  settings?: string;
  /** A React hook that reads and changes it through the hub. Absent: the hub does not offer it yet. */
  connect?: () => Kinds[K];
} };

export const CONTROLS: Controls = {
  wifi: { debian: 'NetworkManager', settings: '/network' },
  bluetooth: { debian: 'BlueZ' },
  sound: { debian: 'PipeWire and WirePlumber' },
  brightness: { debian: 'brightnessctl', settings: '/settings/appearance', connect: useBrightness },
  doNotDisturb: { debian: 'the hub; mako shows the pop-ups', settings: '/settings/notifications', connect: useDoNotDisturb },
  powerMode: { debian: 'power-profiles-daemon' },
  sleep: { debian: 'systemd-logind' },
  restart: { debian: 'systemd-logind', settings: '/settings/recovery', connect: () => usePowerAction('system.restart') },
  shutdown: { debian: 'systemd-logind', settings: '/settings/recovery', connect: () => usePowerAction('system.shutdown') },
};

/** The tests give another list here, to try a control both ways. */
export const ControlsContext = createContext<Controls>(CONTROLS);

const absent = () => undefined;
/** The control, or undefined while the hub does not offer it. The list never changes while the page is open. */
export function useControl<K extends ControlId>(id: K): Kinds[K] | undefined {
  const use: () => Kinds[K] | undefined = useContext(ControlsContext)[id].connect ?? absent;
  return use();
}
export const useControlSettings = (id: ControlId) => useContext(ControlsContext)[id].settings;
