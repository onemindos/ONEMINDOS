// SPDX-License-Identifier: Apache-2.0
import type { MachineRecord } from '../../api/types';
import { gatewayFetch, useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';

export type NamedKind = 'app' | 'machine';
export type NamedId = `${NamedKind}:${string}`;
export const NAMED_GROUPS = { app: 'Apps', machine: 'Virtual machines' } as const;

export function namedScope(id: string) {
  if (id.startsWith('app:')) return { kind: 'app', id: id.slice(4) } as const;
  if (id.startsWith('machine:')) return { kind: 'machine', id: id.slice(8) } as const;
  return undefined;
}

export function namedLabel(kind: NamedKind, id: string) {
  return `${kind === 'app' ? 'App' : 'Virtual machine'} ${id}`;
}

let hubScopes: Promise<string[]> | undefined;

/** Which kinds of Stop this hub offers, from its own API description, so that no Stop is sent to find out. That file is
 *  large: a good answer is kept until the page is loaded again and everyone who asks shares it; a failed one is asked again. */
function stopScopes() {
  const asked = hubScopes ??= (async () => {
    const response = await gatewayFetch(new URL('/openapi.json', window.location.origin));
    if (!response.ok) throw new Error(`The hub's API description answered ${response.status}.`);
    const doc = await response.json();
    const kinds: unknown = doc?.components?.schemas?.StopScope?.properties?.kind?.enum;
    return Array.isArray(kinds) ? kinds.filter((kind): kind is string => typeof kind === 'string') : [];
  })();
  asked.catch(() => { if (hubScopes === asked) hubScopes = undefined; });
  return asked;
}

/** As a new page load does; for tests, where every test is another hub. */
export function forgetStopScopes() { hubScopes = undefined; }

export function useNamedStopTargets(enabled: boolean) {
  const { token } = useSignedIn();
  const sdk = useGateway(token);
  const schema = usePoll(async () => enabled ? stopScopes() : undefined, enabled ? 300_000 : 0);
  const supportsApp = enabled && !schema.error && schema.data?.includes('app');
  const supportsMachine = enabled && !schema.error && schema.data?.includes('machine');
  const apps = usePoll(async () => {
    if (!supportsApp) return [];
    const rows = await viaSdk(sdk.apps.list);
    return Array.isArray(rows) ? rows.filter(row => row?.installed && row.id).map((row): NamedId => `app:${row.id}`) : [];
  }, supportsApp ? 30_000 : 0);
  const machines = usePoll(async () => {
    if (!supportsMachine) return [];
    const rows = await viaSdk(() => sdk.call<MachineRecord[]>({ method: 'GET', path: '/v1/machines' }));
    return Array.isArray(rows) ? rows.filter(row => typeof row?.name === 'string' && row.name).map((row): NamedId => `machine:${row.name}`) : [];
  }, supportsMachine ? 30_000 : 0);
  return {
    app: { supported: !!supportsApp, ids: supportsApp && !apps.error ? apps.data ?? [] : [], loading: apps.loading, error: apps.error },
    machine: { supported: !!supportsMachine, ids: supportsMachine && !machines.error ? machines.data ?? [] : [], loading: machines.loading, error: machines.error },
  };
}
