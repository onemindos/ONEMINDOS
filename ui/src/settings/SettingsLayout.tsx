// SPDX-License-Identifier: Apache-2.0
// Settings frame: grouped section list with search on the left, the section on the right.
// Phones drill in: the list is the index page, a section page has "All settings" to go back.
import { useId, useState, type ReactNode } from 'react';
import { cx } from '../lib/cx';
import { PageHeader } from '../components/AppShell';
import { StatusPill } from '../components/StatusPill';
import type { Tone } from '../tokens/tokens';
import { matchSection } from './logic';
import { SetIcon, type SetIconName } from './primitives';
import { IdentityIcon } from '../icons/IdentityIcon';

export type SettingsSectionId = 'default-apps' | 'desktop' | 'appearance' | 'region' | 'account' | 'users' | 'devices' | 'network' | 'backups' | 'updates' | 'notifications' | 'automation' | 'agents' | 'ai' | 'storage' | 'apps' | 'care' | 'about' | 'time' | 'recovery' | 'security' | 'sign-in-keys' | 'lock-screen' | 'verification' | 'standing-approvals' | 'permissions' | 'activity-monitor' | 'accessibility' | 'file-sharing' | 'plugin-keys';

export interface SettingsSectionMeta {
  id: SettingsSectionId;
  label: string;
  icon: SetIconName;
  group: string;
  /** Extra words people search for. */
  keywords: string[];
}

/**
 * The one Settings tree. Each section appears exactly once; its id is its stable URL (/settings/<id>, "#/settings/<id>").
 * Groups follow how modern systems sort settings: people first, then sign-in, network, apps, storage, devices, AI,
 * display, and the system itself. Order here is the order on screen (groups by first appearance).
 */
export const SETTINGS_GROUPS = ['You & people', 'Sign-in & security', 'Network & sharing', 'Apps & updates', 'Storage & backups', 'Devices & radios', 'AI', 'Display & sound', 'System'] as const;

export const SETTINGS_SECTIONS: SettingsSectionMeta[] = [
  { id: 'users', label: 'Users & roles', icon: 'users', group: 'You & people', keywords: ['people', 'family', 'invite', 'owner', 'guest'] },
  { id: 'notifications', label: 'Notifications', icon: 'bell', group: 'You & people', keywords: ['push', 'email', 'quiet hours', 'alerts', 'matrix', 'telegram'] },
  { id: 'region', label: 'Language & region', icon: 'globe', group: 'You & people', keywords: ['keyboard', 'layout', 'azerty', 'qwerty', 'qwertz', 'language', 'locale', 'console', 'dvorak'] },
  { id: 'time', label: 'Date and time', icon: 'settings', group: 'You & people', keywords: ['time zone', 'clock', 'ntp'] },
  { id: 'account', label: 'Account & sessions', icon: 'lock', group: 'Sign-in & security', keywords: ['passkey', 'password', 'sessions', 'tokens', 'sign in', '2fa', 'totp', 'my devices', 'lost phone'] },
  { id: 'sign-in-keys', label: 'Sign-in keys', icon: 'lock', group: 'Sign-in & security', keywords: ['passkey', 'security key', 'yubikey', 'proven key', 'verification level', 'trusted models', 'biometric'] },
  { id: 'lock-screen', label: 'Lock screen', icon: 'lock', group: 'Sign-in & security', keywords: ['lock screen', 'lock', 'idle', 'timeout', 'password', 'screen', 'sleep'] },
  { id: 'verification', label: 'Verification levels', icon: 'lock', group: 'Sign-in & security', keywords: ['verification', 'level', 'l2', 'l3', 'step-up', 'box code', 'approval strength', 'biometric'] },
  { id: 'permissions', label: 'Permissions', icon: 'lock', group: 'Sign-in & security', keywords: ['people', 'agents', 'file grants', 'app access', 'scopes', 'data access', 'data grants', 'hardware access', 'host grants', 'revoke'] },
  { id: 'standing-approvals', label: 'Approval rules', icon: 'lock', group: 'Sign-in & security', keywords: ['standing approvals', 'approve in advance', 'policy', 'policies', 'auto approve', 'daily limit', 'window'] },
  { id: 'security', label: 'Security overview', icon: 'lock', group: 'Sign-in & security', keywords: ['passkeys', 'devices', 'tokens', 'audit', 'approval', 'exposure'] },
  { id: 'network', label: 'Network & mesh', icon: 'globe', group: 'Network & sharing', keywords: ['remote', 'vpn', 'mesh', 'dns', 'mdns', 'certificate', 'https', 'tls'] },
  { id: 'file-sharing', label: 'File sharing', icon: 'globe', group: 'Network & sharing', keywords: ['samba', 'smb', 'share', 'network drive', 'windows', 'link'] },
  { id: 'apps', label: 'Apps', icon: 'apps', group: 'Apps & updates', keywords: ['built in', 'built-in', 'system apps', 'switch off', 'disable', 'licence', 'license', 'update channel'] },
  { id: 'default-apps', label: 'Default apps', icon: 'settings', group: 'Apps & updates', keywords: ['open with', 'preferred', 'browser'] },
  { id: 'plugin-keys', label: 'Plugin signing keys', icon: 'lock', group: 'Apps & updates', keywords: ['plugin', 'signing', 'trust', 'private plugins', 'enroll'] },
  { id: 'automation', label: 'Automation', icon: 'flow', group: 'Apps & updates', keywords: ['rules', 'schedule', 'webhook', 'standing approval'] },
  { id: 'updates', label: 'Updates', icon: 'updates', group: 'Apps & updates', keywords: ['os', 'version', 'channel', 'rollback', 'release notes', 'slot'] },
  { id: 'storage', label: 'Storage', icon: 'disk', group: 'Storage & backups', keywords: ['disk', 'space', 'usage', 'categories'] },
  { id: 'backups', label: 'Backups', icon: 'backups', group: 'Storage & backups', keywords: ['restore', 'snapshot', 'usb', 's3', 'emergency kit'] },
  { id: 'devices', label: 'Devices & machines', icon: 'nodes', group: 'Devices & radios', keywords: ['fabric', 'nodes', 'computers', 'machines', 'phones', 'robots', 'nats', 'join', 'qr', 'hub', 'worker', 'leaf', 'add node', 'bluetooth', 'wifi', 'radio'] },
  { id: 'ai', label: 'AI', icon: 'agent', group: 'AI', keywords: ['model', 'api key', 'anthropic', 'claude', 'legacy', 'chat', 'voice', 'speech', 'assistant'] },
  { id: 'agents', label: 'Agents & MCP', icon: 'agent', group: 'AI', keywords: ['ai', 'hermes', 'mcp', 'tools', 'revoke', 'suspend'] },
  { id: 'appearance', label: 'Appearance', icon: 'eye', group: 'Display & sound', keywords: ['theme', 'dark', 'light', 'accent', 'wallpaper', 'colour', 'color', 'density', 'font'] },
  { id: 'desktop', label: 'Desktop', icon: 'monitor', group: 'Display & sound', keywords: ['spaces', 'dock'] },
  { id: 'accessibility', label: 'Accessibility and motion', icon: 'eye', group: 'Display & sound', keywords: ['reduce motion', 'text size', 'contrast', 'focus', 'underline'] },
  { id: 'about', label: 'About & diagnostics', icon: 'info', group: 'System', keywords: ['version', 'logs', 'diagnostic bundle', 'rescue', 'support'] },
  { id: 'activity-monitor', label: 'Services & activity', icon: 'info', group: 'System', keywords: ['activity monitor', 'apps', 'services', 'cpu', 'memory', 'sessions'] },
  { id: 'care', label: 'Care', icon: 'info', group: 'System', keywords: ['box check-up', 'health', 'drift'] },
  { id: 'recovery', label: 'Recovery and reset', icon: 'backups', group: 'System', keywords: ['restore', 'emergency kit', 'reset', 'restart', 'shutdown'] },
];

export interface SettingsLayoutProps {
  current: SettingsSectionId;
  /** False when the route named no section: phones then show the index list only. */
  explicit: boolean;
  hrefFor: (id: SettingsSectionId) => string;
  /** Link back to the section list (phones). */
  indexHref: string;
  /** Optional status per section, e.g. backups "Verify soon"; always a word, never only a dot. */
  hints?: Partial<Record<SettingsSectionId, { tone: Tone; label: string }>>;
  /** Sections left out of the list (e.g. screens that are not for this person's role). */
  hidden?: ReadonlySet<SettingsSectionId>;
  onSearch?: (query: string) => void;
  /** Enter in the search box opens the first match. */
  onOpen?: (id: SettingsSectionId) => void;
  extraSearchResults?: ReactNode;
  children: ReactNode;
}

export function SettingsLayout({ current, explicit, hrefFor, indexHref, hints = {}, hidden, onSearch, onOpen, extraSearchResults,
  children }: SettingsLayoutProps) {
  const [q, setQ] = useState('');
  const searchId = useId();
  const shown = SETTINGS_SECTIONS.filter((s) => !hidden?.has(s.id) && (matchSection(s, q) || matchSection({ label: s.group }, q)));
  const groups = [...new Set(shown.map((s) => s.group))];
  return (
    <>
      <PageHeader title="Settings" lede="Changes that add power are requests you approve; changes that take power away happen at once." />
      <div className={cx('om-set', explicit ? 'om-set-in-section' : 'om-set-at-index')}>
        <nav className="om-set-nav" aria-label="Settings sections">
          <label className="om-set-search" htmlFor={searchId}>
            <SetIcon name="search" size={18} />
            <span className="om-visually-hidden">Search settings</span>
            <input id={searchId} type="search" placeholder="Search settings" value={q} onChange={(e) => {
              setQ(e.target.value);
              onSearch?.(e.target.value);
            }} onKeyDown={(e) => {
              if (e.key === 'Enter' && shown[0]) {
                e.preventDefault();
                onOpen?.(shown[0].id);
              }
            }} autoComplete="off" />
          </label>
          {shown.length === 0 && !extraSearchResults && (
            <p className="om-hint om-set-nomatch" role="status">
              No setting matches “{q}”.
            </p>
          )}
          {groups.map((g) => (
            <div key={g} className="om-set-nav-group">
              <p className="om-set-nav-title">{g}</p>
              <ul>
                {shown
                  .filter((s) => s.group === g)
                  .map((s) => (
                    <li key={s.id}>
                      <a className="om-set-nav-link" href={hrefFor(s.id)} aria-current={s.id === current && explicit ? 'page' : s.id === current ? 'true' : undefined}>
                        <span className="om-set-nav-icon" aria-hidden="true">
                          <IdentityIcon id={s.id} kind="settings" size={18} />
                        </span>
                        <span className="om-set-nav-label">{s.label}</span>
                        {hints[s.id] && <StatusPill tone={hints[s.id]!.tone} label={hints[s.id]!.label} className="om-set-nav-hint" />}
                        <span className="om-set-nav-chev" aria-hidden="true">
                          <SetIcon name="chevron" size={16} />
                        </span>
                      </a>
                    </li>
                  ))}
              </ul>
            </div>
          ))}
          {extraSearchResults}
        </nav>
        <div className="om-set-content" key={current}>
          <a className="om-set-back" href={indexHref}>
            <SetIcon name="back" size={18} /> All settings
          </a>
          {children}
        </div>
      </div>
    </>
  );
}
