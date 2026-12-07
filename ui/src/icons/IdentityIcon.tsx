// SPDX-License-Identifier: Apache-2.0
import { DEFAULT_GLYPH, screenGlyph, settingsGlyph } from './identityGlyphs';

export interface IdentityIconProps {
  /** A screen or app id, or (with kind "settings") a Settings section id. */
  id: string;
  kind?: 'screen' | 'settings';
  /** px; default 20 */
  size?: number;
  /** Accessible name. Without it the icon is decorative and hidden from assistive tech. */
  label?: string;
  className?: string;
}

/** The set's glyph for a screen, app or Settings section. An id with no glyph of its own shows the neutral globe. */
export function IdentityIcon({ id, kind = 'screen', size = 20, label, className }: IdentityIconProps) {
  const Glyph = (kind === 'settings' ? settingsGlyph(id) : screenGlyph(id)) ?? DEFAULT_GLYPH;
  return <Glyph className={className ? `om-icon ${className}` : 'om-icon'} size={size} weight="regular"
    role={label ? 'img' : undefined} aria-label={label} aria-hidden={label ? undefined : true} focusable="false" />;
}
