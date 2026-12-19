// SPDX-License-Identifier: Apache-2.0
import type { NavigatorScreenParams } from '@react-navigation/native';

/**
 * Atlas 13a bottom bar: Home, Map, Approvals, Apps and Me. The top bar opens the OneMind sheet and
 * push-to-talk; Me opens Spaces and Inbox. Their routes also serve existing shortcuts and notification links.
 */
export type InboxSegment = 'needs' | 'alerts' | 'activity';

export type TabParams = {
  Home: undefined;
  /** `space` opens that Space first (a pinned Space icon). */
  Spaces: { space?: string } | undefined;
  Map: undefined;
  /** `talk` is set when the OneMind disc was long-pressed. */
  Ask: { talk?: number } | undefined;
  Approvals: { id?: string; reviewKey?: number } | undefined;
  Apps: undefined;
  Me: undefined;
  Inbox: { segment?: InboxSegment; id?: string } | undefined;
};

export type RootParams = {
  Tabs: NavigatorScreenParams<TabParams> | undefined;
  Activity: undefined;
  /** The Market catalog: browse and install. Apps you already have live on the Apps tab. */
  Market: undefined;
  /** The rule-made brief and the moments rail (X2, X3a); the brief notification opens it. */
  Brief: undefined;
  AppDetail: { id: string };
  BuiltinApp: { id: string; recordId?: string };
  Tips: { id?: string } | undefined;
  Settings: undefined;
  DictationModels: undefined;
  Permissions: undefined;
  PhotoBackup: undefined;
  PhotoAlbums: undefined;
  PhotoLibrary: undefined;
  /** Direct route to the same screen as Me, used by the avatar and existing links. */
  You: undefined;
  Nodes: undefined;
  PhoneNode: undefined;
  Backups: undefined;
  Sync: undefined;
  Terminal: undefined;
  Automation: undefined;
  Files: undefined;
  FilesManage: undefined;
  Migrate: undefined;
  /** Move to OneMind (move-in): bring photos, contacts, calendars and passwords to the box. */
  MoveIn: undefined;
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
