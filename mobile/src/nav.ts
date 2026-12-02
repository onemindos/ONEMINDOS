// SPDX-License-Identifier: Apache-2.0
import type { NavigatorScreenParams } from '@react-navigation/native';

/**
 * Atlas phone bottom bar (G1): Spaces (the `Home` route; a box without Spaces shows Home), Map, Ask, Apps, Me.
 * Needs you is a bar and sheet above the bar on every tab; its full review is the `Approvals` route, hidden from the bar.
 */
export type TabParams = {
  /** `space` opens that Space first (a pinned Space icon). */
  Home: { space?: string } | undefined;
  Map: undefined;
  Ask: undefined;
  Approvals: { id?: string; reviewKey?: number } | undefined;
  Apps: undefined;
  Me: undefined;
};

export type RootParams = {
  Tabs: NavigatorScreenParams<TabParams> | undefined;
  Activity: undefined;
  AppDetail: { id: string };
  BuiltinApp: { id: string; recordId?: string };
  Tips: { id?: string } | undefined;
  Settings: undefined;
  Permissions: undefined;
  PhotoBackup: undefined;
  PhotoAlbums: undefined;
  /** Under More (IA §3); pushes open it directly. */
  Inbox: { id?: string } | undefined;
  Nodes: undefined;
  PhoneNode: undefined;
  Backups: undefined;
  Sync: undefined;
  Terminal: undefined;
  Automation: undefined;
  Files: undefined;
  Migrate: undefined;
  People: undefined;
  Agents: undefined;
  OsUpdates: undefined;
  SystemControls: undefined;
  DeviceInfo: undefined;
  LiveUsage: undefined;
  Network: undefined;
  NotificationsSettings: undefined;
  SecuritySettings: undefined;
  RecoverySettings: undefined;
  StandingApprovals: undefined;
};

declare global {
  // eslint-disable-next-line @typescript-eslint/no-namespace
  namespace ReactNavigation {
    // eslint-disable-next-line @typescript-eslint/no-empty-object-type
    interface RootParamList extends RootParams {}
  }
}
