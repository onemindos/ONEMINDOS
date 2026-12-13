// SPDX-License-Identifier: Apache-2.0
import type { DisplayView } from '@onemind/sdk';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';

export function useDisplayTargets() {
  const { token, mock, principal } = useSignedIn();
  const client = useGateway(token);
  const enabled = !mock && principal?.role === 'owner';
  const result = usePoll(() => enabled ? viaSdk(() => client.display.get()) : Promise.resolve(undefined), enabled ? 30_000 : 0);
  const current = enabled && !result.error && result.data?.monitors_known ? result.data : undefined;
  return {
    monitors: current?.monitors ?? [],
    known: current !== undefined,
    loading: enabled && result.loading,
  };
}

export type DisplayTargets = ReturnType<typeof useDisplayTargets>;

export function displayLabel(targets: DisplayTargets, id: string) {
  const monitor = targets.monitors.find(item => item.connector === id);
  const reportedName = monitor?.name ?? id;
  const ambiguous = targets.monitors.some(item => item.connector !== id && (item.name ?? item.connector) === reportedName);
  const name = monitor && ambiguous ? displayOption(monitor) : reportedName;
  const state = !targets.known ? 'availability unknown' : monitor?.enabled ? '' : 'unavailable';
  return state ? `${name} (${state})` : name;
}

export function displayOption(monitor: DisplayView['monitors'][number]) {
  return monitor.name && monitor.name !== monitor.connector ? `${monitor.name} (${monitor.connector})` : monitor.connector;
}

export function kioskHref(id: string) {
  return `/display/${encodeURIComponent(id)}?kiosk=1`;
}
