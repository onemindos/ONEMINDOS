// SPDX-License-Identifier: Apache-2.0
// One app icon for every screen (CRITIQUE #20): Home, the Store, the jobs tray and the approval
// card all draw the same tile. Built-ins use OneMind's shared presentation identity.
import { useState, type CSSProperties } from 'react';
import { IdentityIcon } from '../icons/IdentityIcon';
import { screenGlyph } from '../icons/identityGlyphs';
import { safeHttpUrl } from '../lib/trust';
import { appGlyph, isAppGlyph } from './appGlyphs';
import { appCategoryTile, getAppIdentity } from './appIdentity';

/**
 * The eight tile hues (each a gradient pair). Tiles keep their colour in both themes, like an
 * app icon. White monogram text is ≥ 4.5:1 on both stops of every hue (store/logic.test.ts).
 */
const SLATE = { name: 'slate', a: '#475459', b: '#2b3539' };

export const TILE_HUES: readonly { name: string; a: string; b: string }[] = [
  { name: 'teal', a: '#1f6a66', b: '#113432' },
  { name: 'blue', a: '#2447b8', b: '#1a3389' },
  { name: 'violet', a: '#5b45c4', b: '#3b2a8f' },
  { name: 'green', a: '#166236', b: '#0e3f23' },
  { name: 'amber', a: '#8a5a00', b: '#5c3c00' },
  { name: 'red', a: '#b42318', b: '#7a170f' },
  SLATE,
  { name: 'plum', a: '#8e2c74', b: '#5e1c4c' },
];
export const TILE_TEXT = '#ffffff';

/** A stable tile hue 0-7 from the app id, so an app keeps its colour everywhere. */
export function tileHue(id: string): number {
  let h = 0;
  for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) >>> 0;
  return h % 8;
}

/** "Home Assistant" → "HA", "ntfy" → "N". */
export function monogram(name: string): string {
  const words = name.split(/[\s._-]+/).filter(Boolean);
  if (words.length >= 2) return (words[0]![0]! + words[1]![0]!).toUpperCase();
  return (words[0]?.[0] ?? '?').toUpperCase();
}

export interface AppIconProps {
  app: { id: string; name: string; icon?: string | null; color?: string | null; category?: string | null };
  source?: 'onemind' | 'self-hosted' | 'computer';
  size?: number;
  className?: string;
}

/** Decorative (aria-hidden): the app's name is always written next to it. */
export function AppIcon({ app, source, size = 48, className }: AppIconProps) {
  const icon = app.icon;
  // Browsers normalize backslashes and control characters before following an image URL.
  // eslint-disable-next-line no-control-regex
  const local = icon?.startsWith('/') && !icon.startsWith('//') && !/[\\\u0000-\u001f\u007f]/.test(icon);
  const appStreamPng = source === 'computer' && icon && icon.length <= 32790 &&
    /^data:image\/png;base64,iVBORw0KGgo[A-Za-z0-9+/]*={0,2}$/.test(icon);
  const src = local || appStreamPng ? icon : safeHttpUrl(icon);
  const [failedSrc, setFailedSrc] = useState<string>();
  if (source === 'computer' && screenGlyph(app.id)) {
    return <span className={className ?? 'om-app-icon'} data-screen={app.id} style={{ width: size, height: size }} aria-hidden="true">
      <IdentityIcon id={app.id} size={Math.round(size * 0.52)} />
    </span>;
  }
  const hasIcon = Boolean(src && src !== failedSrc);
  const identity = source === 'self-hosted' || source === 'computer' ? undefined : getAppIdentity(app.id);
  const category = appCategoryTile(app.category);
  const [a, b] = identity?.colors ?? category.colors;
  const Glyph = appGlyph(identity?.icon ?? (isAppGlyph(icon) ? icon : category.icon));
  return (
    <span
      className={className ? `om-app-icon ${className}` : 'om-app-icon'}
      data-hue={identity?.id ?? app.category ?? 'other'}
      style={{ width: size, height: size, '--om-app-icon-a': a, '--om-app-icon-b': b, '--om-app-icon-fg': TILE_TEXT } as CSSProperties}
      aria-hidden="true"
    >
      {hasIcon ? <img src={src ?? undefined} onError={() => setFailedSrc(src ?? undefined)} alt="" width={size} height={size} loading="lazy" /> : <Glyph weight="duotone" size={Math.round(size * 0.6)} focusable="false" />}
    </span>
  );
}
