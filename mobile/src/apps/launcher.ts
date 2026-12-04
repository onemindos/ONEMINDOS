// SPDX-License-Identifier: Apache-2.0
import type { NavigationProp } from '@react-navigation/native';
import type { BuiltinApp } from '../api/client';
import type { RootParams } from '../nav';

const tabs: Partial<Record<string, 'Home' | 'Map' | 'Approvals'>> = {
  home: 'Home', onemap: 'Map', approvals: 'Approvals',
};

// Reuse the native screens already shipped for these apps.
const screens: Partial<Record<string, keyof Pick<RootParams, 'Files' | 'PhotoBackup' | 'Backups' |
  'Nodes' | 'Market' | 'Settings' | 'Network' | 'OsUpdates' | 'Agents' | 'Automation' | 'People' | 'Activity' | 'LiveUsage'>>> = {
  files: 'Files', photos: 'PhotoBackup', backups: 'Backups', machines: 'Nodes', settings: 'Settings',
  network: 'Network', updates: 'OsUpdates', agents: 'Agents', automation: 'Automation', family: 'People', feed: 'Activity',
  health: 'LiveUsage', market: 'Market',
};

export function openBuiltinApp(nav: NavigationProp<RootParams>, app: BuiltinApp) {
  const existing = app.state === 'existing';
  const tab = existing && Object.hasOwn(tabs, app.id) ? tabs[app.id] : undefined;
  const screen = existing && Object.hasOwn(screens, app.id) ? screens[app.id] : undefined;
  if (tab) nav.navigate('Tabs', { screen: tab });
  else if (screen) nav.navigate(screen);
  else nav.navigate('BuiltinApp', { id: app.id });
}
