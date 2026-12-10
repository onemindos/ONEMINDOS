// SPDX-License-Identifier: Apache-2.0
// What the Backup screens read. Kept apart from controller.tsx so screens and their tests do not
// load any native module.
import { createContext, useContext } from 'react';
import type { Availability } from './discovery';
import type { Conditions, Progress } from './engine';
import type { BackupSettings, Ledger } from './ledger';
import type { MediaAlbum, MediaPermission } from './media';

export type BackgroundState = 'available' | 'restricted' | 'unknown';
export type AlbumAccess =
  | { kind: 'denied' | 'undetermined' }
  | { kind: 'ready'; albums: MediaAlbum[]; limited: boolean };

export interface PhotoBackupState {
  availability: Availability;
  settings: BackupSettings;
  ledger: Ledger | null;
  permission: MediaPermission | undefined;
  conditions: Conditions | undefined;
  background: BackgroundState;
  running: boolean;
  progress?: Progress;
  /** Host that receives uploads (shown so the person knows where photos go). */
  host?: string;
  runNow(): Promise<void>;
  stop(): void;
  updateSettings(patch: Partial<BackupSettings>): Promise<void>;
  requestPermission(): Promise<void>;
  loadAlbums(request?: boolean): Promise<AlbumAccess>;
}

export const PhotoBackupContext = createContext<PhotoBackupState | null>(null);

export function usePhotoBackup(): PhotoBackupState {
  const c = useContext(PhotoBackupContext);
  if (!c) throw new Error('usePhotoBackup outside PhotoBackupProvider');
  return c;
}
