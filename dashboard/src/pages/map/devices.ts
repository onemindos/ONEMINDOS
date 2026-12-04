// SPDX-License-Identifier: Apache-2.0
// Integration devices (J3): hardware that joined through an integration (drone, rover, radio gateway...).
// One list from GET /v1/integration-devices feeds the Map, the Devices panel and the command bar.
import type { components } from '@onemind/sdk';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll, type Polled } from '../../lib/hooks';
import { useSignedIn } from '../../session';

export type IntegrationDevice = components['schemas']['IntegrationDevice'];
export type DeviceType = IntegrationDevice['type'];

/** One glyph per device type, a plain symbol (not an emoji) so it takes the text colour. */
export const DEVICE_ICON: Record<DeviceType, string> = {
  drone: '✈', robot: '⚙', vehicle: '▣', sensor: '◉', camera: '◧', radio: '≋', gateway: '⌂',
};
export const DEVICE_TYPE_NAME: Record<DeviceType, string> = {
  drone: 'Drone', robot: 'Robot', vehicle: 'Vehicle', sensor: 'Sensor', camera: 'Camera', radio: 'Radio', gateway: 'Gateway',
};

/** The joined devices, or undefined while loading or when this account may not read them. Never invented. */
export function useIntegrationDevices(): Polled<IntegrationDevice[] | undefined> {
  const { token, mock } = useSignedIn();
  const sdk = useGateway(token);
  return usePoll(async () => {
    if (mock) return undefined;
    try {
      const rows = await viaSdk(() => sdk.integrationDevices.list());
      return Array.isArray(rows) ? rows : undefined;
    } catch { return undefined; }
  }, mock ? 0 : 10_000);
}

/** "heading 270°, 4.5 m/s" for a fix, or the honest "no position yet". */
export function motionText(d: IntegrationDevice): string {
  if (!d.fix) return 'no position yet';
  const parts = [d.fix.heading != null ? `heading ${Math.round(d.fix.heading)}°` : '', d.fix.speed != null ? `${d.fix.speed.toFixed(1)} m/s` : ''];
  return parts.filter(Boolean).join(', ') || 'position only';
}
