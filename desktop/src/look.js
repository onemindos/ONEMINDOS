// SPDX-License-Identifier: Apache-2.0
// Theme from the box: the colours the box serves (GET /v1/appearance, read by the Rust side) applied live, and
// this computer's own override (dark mode, larger text) that never leaves this computer.
// No Tauri here, so `node --test` can check it. Only #rrggbb colours reach a style (Rust refuses the rest).

export const TEXT_SCALES = [1, 1.15, 1.3];
export const SCHEMES = ['box', 'system', 'light', 'dark'];
export const DEFAULT_DEVICE = { scheme: 'box', textScale: 1 };
export const DEVICE_KEY = 'onemind.device-look.v1';

/** What storage may hold: one of the known schemes and text sizes, else the default. */
export function cleanDevice(raw) {
  let v = raw;
  if (typeof raw === 'string') {
    try {
      v = JSON.parse(raw);
    } catch {
      return { ...DEFAULT_DEVICE };
    }
  }
  if (!v || typeof v !== 'object') return { ...DEFAULT_DEVICE };
  return {
    scheme: SCHEMES.includes(v.scheme) ? v.scheme : 'box',
    textScale: TEXT_SCALES.includes(v.textScale) ? v.textScale : 1,
  };
}

/** 'light' or 'dark': this computer's override, else the box's choice, else the computer's own dark mode. */
export function effectiveScheme(boxMode, device, systemDark) {
  const pick = device.scheme === 'box' ? boxMode || 'system' : device.scheme;
  if (pick === 'system') return systemDark ? 'dark' : 'light';
  return pick;
}

const ROLES = { accent: '--om-color-accent', hover: '--om-color-accent-hover', text: '--om-color-accent-text', soft: '--om-color-accent-soft' };

/**
 * Put the look on `root` (document.documentElement): `data-theme` only when the choice is explicit (so the CSS
 * `prefers-color-scheme` rule still serves "follow the computer"), the box's accent roles for the scheme in use,
 * and the text size as a percentage of the root font, which every rem-based token follows.
 */
export function applyLook(root, appearance, device, systemDark) {
  const dev = cleanDevice(device);
  const scheme = effectiveScheme(appearance && appearance.mode, dev, systemDark);
  const explicit = dev.scheme === 'box' ? (appearance && appearance.mode) || 'system' : dev.scheme;
  if (explicit === 'system') root.removeAttribute('data-theme');
  else root.setAttribute('data-theme', explicit);
  const set = appearance && appearance[scheme];
  for (const [role, name] of Object.entries(ROLES)) {
    if (set && set[role]) root.style.setProperty(name, set[role]);
    else root.style.removeProperty(name);
  }
  root.style.fontSize = dev.textScale === 1 ? '' : `${Math.round(dev.textScale * 100)}%`;
  return { scheme, accent: set ? set.accent : null };
}

/** The first reachable box that serves a look (the tray's active look); null when none does. */
export function boxLook(statuses) {
  for (const st of statuses || []) if (st && st.reachable && st.appearance) return st.appearance;
  return null;
}
