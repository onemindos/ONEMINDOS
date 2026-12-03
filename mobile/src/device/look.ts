// SPDX-License-Identifier: Apache-2.0
// This phone's own look overrides ("per-device override"): the colour scheme and the text size. They are kept
// on this phone only, so a large-text phone does not make the person's other devices large. The box's choice
// (GET /v1/appearance) is the default; nothing here is sent to the hub.
import { readSecret, saveSecret } from '../storage';
import { cleanTextScale, type DeviceScheme } from '../ui/theme';

export const LOOK_KEY = 'onemind.device-look.v1';

export interface DeviceLook {
  scheme: DeviceScheme;
  textScale: number;
}

export const DEFAULT_LOOK: DeviceLook = { scheme: 'box', textScale: 1 };

export function parseLook(raw: string | null): DeviceLook {
  if (!raw) return DEFAULT_LOOK;
  try {
    const v = JSON.parse(raw) as Partial<DeviceLook>;
    const scheme = v.scheme === 'system' || v.scheme === 'light' || v.scheme === 'dark' ? v.scheme : 'box';
    return { scheme, textScale: cleanTextScale(v.textScale) };
  } catch {
    return DEFAULT_LOOK; // a corrupt entry is the default look, never a crash
  }
}

export async function loadLook(): Promise<DeviceLook> {
  try {
    return parseLook(await readSecret(LOOK_KEY));
  } catch {
    return DEFAULT_LOOK;
  }
}

export function saveLook(look: DeviceLook): Promise<void> {
  return saveSecret(LOOK_KEY, JSON.stringify(look));
}
