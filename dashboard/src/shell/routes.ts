// SPDX-License-Identifier: Apache-2.0
// Dashboard routes, and the mapping from the hash links @onemind/ui uses by default ("#/apps",
// "#/app/<id>", "#/settings/people", ...) to the dashboard's real paths. ui components take
// hrefs as props where they can; this covers the rest (palette commands, notification links).
import { navIdFor } from '../screens/registry';
import { deepLinkToPath } from '../lib/appLinks';

export const href = {
  home: '/',
  market: '/market',
  app: (id: string) => `/market/${encodeURIComponent(id)}`,
  /** Atlas Market (04): the person's own app requests, waiting and decided. */
  marketRequests: '/market/requests',
  marketCatalogue: '/market/catalogue',
  installed: '/installed',
  /** #617: the Market's Built in tab (GET /v1/system-apps). */
  builtIn: '/built-in',
  sources: '/sources',
  compose: '/compose',
  /** Market 2.0 task 7: plan a Compose file or Helm chart (what runs, ports, storage, risks), then request the install. */
  bring: '/bring',
  /** Market 3.0 task 13: kits, sets of apps each installed by its own approved request. */
  kits: '/kits',
  kit: (id: string) => `/kits/${encodeURIComponent(id)}`,
  /** PLG-GIT-01: the Market's Custom tab (apps linked from a Git repository). */
  custom: '/custom',
  manage: (id: string) => `/installed/${encodeURIComponent(id)}`,
  browser: (id: string) => `/browser/${encodeURIComponent(id)}`,
  approvals: '/approvals',
  approval: (id: string) => `/approvals?highlight=${encodeURIComponent(id)}`,
  activity: '/activity',
  nodes: '/nodes',
  machines: '/machines',
  alerts: '/alerts',
  storage: '/storage',
  library: '/library',
  backups: '/backups',
  photos: '/photos',
  troubleshoot: '/troubleshoot',
  automation: '/automation',
  updates: '/updates',
  fileSharing: '/file-sharing',
  desktopApps: '/desktop-apps',
  usage: '/usage',
  network: '/network',
  coming: '/coming',
  controlHub: '/control-hub',
  agents: '/agents',
  settings: '/settings',
  setting: (id: string) => `/settings/${id}`,
};

/**
 * Older or friendlier Settings slugs → SettingsLayout section ids. /settings/<alias> and "#/settings/<alias>" both land on
 * the real section (the Settings page replace-redirects), so no old link, palette entry or notice is a dead end.
 */
export const SETTINGS_ALIAS: Readonly<Record<string, string>> = {
  people: 'users', remote: 'network',
  passkeys: 'sign-in-keys', 'sign-in': 'sign-in-keys', keys: 'sign-in-keys',
  approvals: 'standing-approvals', 'approval-rules': 'standing-approvals', rules: 'standing-approvals',
  services: 'activity-monitor', activity: 'activity-monitor', monitor: 'activity-monitor',
  sharing: 'file-sharing', files: 'file-sharing', samba: 'file-sharing',
  diagnostics: 'about', reset: 'recovery', language: 'region', 'date-time': 'time',
  mcp: 'agents', models: 'ai', privacy: 'permissions', plugins: 'plugin-keys', display: 'appearance', 'display-sound': 'appearance',
};

/**
 * An in-app path for a ui link (or an onemind://app deep link), or undefined when it is not an in-app link (an external or
 * protocol-relative URL is never followed from here).
 */
export function toRoute(link: string): string | undefined {
  // onemind://app/<id>/<route> (#617) opens the same place as its web path, /apps/<id>/<route>.
  if (link.startsWith('onemind://')) return deepLinkToPath(link);
  let p = link.startsWith('#/') ? link.slice(1) : link;
  // Browsers read a backslash as "/" and drop tabs and newlines, so "/\host" is protocol-relative too;
  // react-router falls back to location.assign when pushState refuses another origin.
  // eslint-disable-next-line no-control-regex
  if (!p.startsWith('/') || p.startsWith('//') || /[\\\u0000-\u001f\u007f]/.test(p)) return undefined;
  const [path = '/', query = ''] = p.split('?');
  const parts = path.split('/').filter(Boolean);
  const q = query ? `?${query}` : '';
  switch (parts[0]) {
    case undefined:
      return '/';
    case 'home':
      return '/home' + q;
    case 'apps':
      return parts.length > 1 ? path + q : href.market + q;
    case 'store':
      return href.market + q;
    case 'app':
      return parts[1] ? `/market/${parts[1]}` : href.market;
    case 'approvals':
      return parts[1] ? `/approvals?highlight=${parts[1]}` : href.approvals + q;
    case 'nodes':
      return href.nodes;
    case 'machines':
      return parts.length === 2 ? path + q : href.machines;
    case 'notifications':
      return href.activity;
    case 'backups':
      return href.backups;
    case 'automation':
      return href.automation;
    case 'updates':
      return href.updates;
    case 'file-sharing':
      return href.fileSharing;
    case 'usage':
      return href.usage;
    case 'network':
      return href.network;
    case 'storage':
      return href.storage;
    case 'settings':
      // Permissions keeps its tab and rule (approval.auto notices link to /settings/permissions/rules/<id>).
      if (parts[1] === 'permissions' && parts.length > 2 && parts.slice(2, 4).every((x) => /^[A-Za-z0-9_-]{1,80}$/.test(x))) return `/settings/permissions/${parts.slice(2, 4).join('/')}`;
      return parts[1] ? href.setting(SETTINGS_ALIAS[parts[1]] ?? parts[1]) : href.settings;
    default:
      p = path;
      return p + q;
  }
}

/** Which nav item a path belongs to (the screen registry knows detail pages and tabs). */
export function navId(pathname: string): string {
  return navIdFor(pathname);
}
