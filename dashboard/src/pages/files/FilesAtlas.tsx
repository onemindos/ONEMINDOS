// SPDX-License-Identifier: Apache-2.0
import { createContext, useContext, useEffect, type ReactNode } from 'react';
import { OneMind, OneMindError } from '@onemind/sdk';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { useGateway } from '../../lib/gateway';
import { clock, toBackupState, type BackupState } from './backupFacts';

const Ctx = createContext<BackupState | undefined>(undefined);

async function readOrNull(sdk: OneMind, path: string): Promise<unknown | null> {
  try {
    return await sdk.call<unknown>({ method: 'GET', path });
  } catch (error) {
    if (error instanceof OneMindError && error.status === 403) return null;
    throw error;
  }
}

/** Read backup facts only for roles that can open Backups. A failed refresh clears these facts. */
export function FilesBackup({ children }: { children: ReactNode }) {
  const { token, account, principal } = useSignedIn();
  const sdk = useGateway(token);
  const role = account?.role ?? principal?.role;
  const readsBackups = role === 'owner' || role === 'adult';
  const backups = usePoll(async () => {
    if (!readsBackups) return null;
    const raw = await readOrNull(sdk, '/v1/backups/status');
    if (raw === null) return null;
    const runs = await readOrNull(sdk, '/v1/backups/runs');
    return runs === null ? null : toBackupState(raw, runs);
  }, 60_000);
  const reload = backups.reload;
  useEffect(() => { if (readsBackups) void reload(); }, [readsBackups, reload]);
  const state = backups.error ? undefined : backups.data ?? undefined;
  return <Ctx.Provider value={state}>{children}</Ctx.Provider>;
}

export const useBackupState = () => useContext(Ctx);

/** One sentence about the last backup run to the primary that carried Files. */
export function primaryFact(state: BackupState, now: number): string {
  if (!state.primary) return 'No backup destination yet';
  if (state.failing) return 'Backups need attention: open Backups';
  return state.lastPrimaryCopyAt ? `Last backup to ${state.primary.label} at ${clock(state.lastPrimaryCopyAt, now)}`
    : `No backup of Files to ${state.primary.label} yet`;
}
