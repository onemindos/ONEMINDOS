// SPDX-License-Identifier: Apache-2.0
// MH-9: pieces of the Legacy Agents view built only from what the gateway reports.
import { StatusPill } from '@onemind/ui';

type Catalog = ReadonlyArray<readonly [string, string]>;

/** Allowed = reads it may do alone; Ask first = changes it may only request (each waits in Approvals);
 *  Off grid = everything in the catalogue it was not granted. Physical actions are never listed as a choice. */
export function accessGroups(granted: string[], read: Catalog, write: Catalog) {
  const label = new Map([...read, ...write]);
  const writeIds = new Set(write.map(([id]) => id));
  const has = new Set(granted);
  return {
    allowed: granted.filter((id) => !writeIds.has(id)).map((id) => label.get(id) ?? id),
    askFirst: granted.filter((id) => writeIds.has(id)).map((id) => label.get(id) ?? id),
    offGrid: [...read, ...write].filter(([id]) => !has.has(id)).map(([, name]) => name),
  };
}

/** The owner label in the agent's bus subjects stands for the machine; an agent without a binding has none. */
export const UNKNOWN_MACHINE = 'Machine not reported';
export const machineOf = (binding?: { owner: string } | null) => binding?.owner ?? UNKNOWN_MACHINE;

export function groupByMachine<T>(rows: T[], machine: (row: T) => string): [string, T[]][] {
  const groups = new Map<string, T[]>();
  for (const row of rows) groups.set(machine(row), [...(groups.get(machine(row)) ?? []), row]);
  return [...groups].sort(([a], [b]) => (a === UNKNOWN_MACHINE ? 1 : b === UNKNOWN_MACHINE ? -1 : a.localeCompare(b)));
}

export function TrustBadge({ trust }: { trust: 'verified' | 'claimed' | 'unknown' }) {
  return trust === 'verified' ? <StatusPill tone="ok" label="Verified" />
    : <StatusPill tone="warn" label={trust === 'claimed' ? 'Claimed, not proven' : 'Unknown key'} />;
}

export function AccessColumns({ granted, read, write }: { granted: string[]; read: Catalog; write: Catalog }) {
  const { allowed, askFirst, offGrid } = accessGroups(granted, read, write);
  const col = (title: string, items: string[], empty: string) => <div>
    <strong>{title}</strong>
    {items.length ? <ul>{items.map((item) => <li key={item}>{item}</li>)}</ul> : <p className="om-hint">{empty}</p>}
  </div>;
  return <div className="om-row" aria-label="Access">
    {col('Allowed', allowed, 'Nothing is allowed on its own.')}
    {col('Ask first', askFirst, 'No change is requested without a person.')}
    {col('Off grid', offGrid, 'Nothing is switched off.')}
    <div><strong>Physical actions</strong><p className="om-hint">Locked: a person always approves.</p></div>
  </div>;
}
