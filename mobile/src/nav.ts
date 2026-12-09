// SPDX-License-Identifier: Apache-2.0
import type { NavigatorScreenParams } from '@react-navigation/native';

/**
 * Atlas phone bottom bar (G1b, PHONE-AUDIT section 4): Spaces (the `Home` route; a box without Spaces shows Home), Map,
 * Ask (centre; long-press is the push-to-talk entry), Apps, Inbox (Needs you, Alerts and Activity).
 * The person and the box's system screens sit behind the avatar in the top bar (the `You` route).
 * The top bar's Needs you pill opens a sheet; the full review is the `Approvals` route, hidden from the bar.
 */
export type InboxSegment = 'needs' | 'alerts' | 'activity';

export type TabParams = {
  /** `space` opens that Space first (a pinned Space icon). */
  Home: { space?: string } | undefined;
  Map: undefined;
  /** `talk` is set when the Ask tab was long-pressed: the push-to-talk entry. */
  Ask: { talk?: number } | undefined;
  Approvals: { id?: string; reviewKey?: number } | undefined;
  Apps: undefined;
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
  /** The avatar screen: you, this phone and your box, in groups (replaces the Me tab). */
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
