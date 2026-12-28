// SPDX-License-Identifier: Apache-2.0
// Screen tiles and the count badge, shared by the dock and the launcher.
import { AppIcon, getAppIdentity, Icon, IdentityIcon, screenGlyph, type NavItem } from '@onemind/ui';
import { appIdFor } from '../screens/registry';

/** OneMind app glyph, or an interface glyph for a shell control or sub-page. */
export function ScreenTile({ id, icon, size = 44 }: { id: string; icon: NavItem['icon']; size?: number }) {
  const app = getAppIdentity(appIdFor(id));
  if (app) return <AppIcon app={app} source="onemind" size={size} />;
  return (
    <span className="dsk-tile" data-screen={id} style={{ width: size, height: size }} aria-hidden="true">
      {screenGlyph(id) ? <IdentityIcon id={id} size={Math.round(size * 0.52)} /> : <Icon name={icon} size={Math.round(size * 0.48)} />}
    </span>
  );
}

export function Badge({ item }: { item: NavItem }) {
  if (!item.badge) return null;
  return (
    <span className="dsk-badge">
      <span aria-hidden="true">{item.badge}</span>
      <span className="om-visually-hidden">{item.badgeLabel ?? `${item.badge} new`}</span>
    </span>
  );
}

