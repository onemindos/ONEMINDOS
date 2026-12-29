// SPDX-License-Identifier: Apache-2.0
import { getAppIdentity, type SettingsSectionId } from '@onemind/ui';
import { showsNav, type View } from '../shell/roles';
import { SCREENS } from './registry';

interface Destination {
  id: string;
  section: SettingsSectionId;
  description: string;
  path?: string;
  label?: string;
  keywords?: string[];
}

const destinations: Destination[] = [
  { id: 'installed', section: 'apps', description: 'See the apps installed on this box.' },
  { id: 'desktop-apps', section: 'apps', description: 'See the desktop apps available on this box.' },
  { id: 'plugins', section: 'plugin-keys', description: 'Review installed plugins and where they can act.' },
  { id: 'add-machine', section: 'devices', path: '/fabric/add', label: 'Add a machine', description: 'Open Fabric to join another computer.' },
  { id: 'migrate', section: 'devices', description: 'Move an app and its data from another cluster.' },
  { id: 'usage', section: 'activity-monitor', description: 'See how much CPU, memory and storage your apps use.' },
  { id: 'troubleshoot', section: 'about', keywords: ['Recovery and reset'], description: 'Review system logs and prepare a diagnostic report.' },
  { id: 'alerts', section: 'notifications', description: 'Review alerts from your apps and services.' },
  { id: 'world', section: 'network', label: 'Map sources', keywords: ['world', 'OneMap'], description: 'Review data bridges and their latest reported items.' },
  { id: 'oneradio', section: 'devices', description: 'See amateur radio and LoRa services on this box.' },
  { id: 'library', section: 'apps', label: 'Offline library', description: 'Manage Wikipedia and reference books you can read offline.' },
];

export const SETTINGS_DESTINATIONS = destinations.map(({ id, section, description, path, label, keywords }) => {
  const screen = SCREENS.find(screen => screen.id === id)!;
  return {
    id, section, description, href: path ?? screen.path,
    label: label ?? getAppIdentity(id)?.name ?? screen.title,
    keywords: [...(screen.words ?? []), ...(keywords ?? [])],
  };
});

export function settingsDestinationsFor(view: View, role: string | null | undefined) {
  return SETTINGS_DESTINATIONS.filter(({ id }) => showsNav(id, view, role) && (id !== 'troubleshoot' || role === 'owner'));
}
