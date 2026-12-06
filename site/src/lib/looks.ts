// SPDX-License-Identifier: Apache-2.0
// The website wears the OS's own looks. The theme packs, their accent colours and their
// wallpapers are imported from the design system (ui/src/customize), so the site cannot show a
// look the OS does not ship, and a new pack appears here without a change to the site.
// Surfaces are blended from each wallpaper's base colour; the build fails if text would not
// reach WCAG AA on them.
import { THEME_PACKS } from '../../../ui/src/customize/packs';
import { WALLPAPERS, minDim, type WallpaperId } from '../../../ui/src/customize/wallpapers';
import { presetAccent, type AccentId } from '../../../ui/src/customize/accents';
import { contrast, mix } from '../../../ui/src/customize/color';
import { light } from '../../../ui/src/tokens/tokens';

export type LookTheme = 'light' | 'dark';
export interface Look {
  id: string;
  name: string;
  note: string;
  theme: LookTheme;
  wallpaper: WallpaperId;
  wallpaperName: string;
  /** File name under /wallpapers/. */
  file: string;
  accent: string;
  /** Colours for the 3D terrain (src/scripts/terrain.ts); only for looks on the Contour wallpaper. */
  terrain?: { base: string; line: string; hot: string };
  /** CSS custom properties that turn the site into this look. */
  vars: Record<string, string>;
}

export const DEFAULT_LOOK = 'atlas-night';
const AA = 4.5;
const RADIUS = { sharp: ['4px', '6px'], standard: ['18px', '999px'], round: ['28px', '999px'] } as const;
// Text colours of the site: the night set is the one in site.css, the day set is the OS's stone text.
const INK = {
  dark: { text: '#f4f1ec', soft: '#cdc6bc', muted: '#a39b91', red: '#fb605a', amber: '#e8b04a', ok: '#58c98a', info: '#7fb4e8', plan: '#9aa3ad' },
  light: { text: light.text, soft: mix(light.text, '#ffffff', 0.82), muted: light['text-muted'], red: light.needs, amber: light['warn-fg'], ok: light['ok-fg'], info: light['info-fg'], plan: light['text-muted'] },
} as const;

export const wallpaperFile = (id: WallpaperId, theme: LookTheme) => `${id}-${theme}.svg`;

/** The wallpaper as a standalone SVG document, taken from the CSS value the OS generator returns. */
export function wallpaperSvg(id: WallpaperId, theme: LookTheme): string {
  const css = WALLPAPERS[id].render(WALLPAPERS[id].colors[theme]);
  const found = /url\("data:image\/svg\+xml,([^"]+)"\)/.exec(css);
  if (!found) throw new Error(`looks: wallpaper ${id} is not an SVG wallpaper; the site only uses SVG ones`);
  return decodeURIComponent(found[1]!);
}

function build(pack: (typeof THEME_PACKS)[number]): Look {
  const theme = pack.set.theme as LookTheme;
  if (theme !== 'light' && theme !== 'dark') throw new Error(`looks: pack ${pack.id} has no fixed theme`);
  const wallpaper = pack.set.wallpaper as WallpaperId;
  const stops = WALLPAPERS[wallpaper].colors[theme];
  const ink = INK[theme];
  const base = stops[0];
  const accent = presetAccent(pack.set.accentPreset as AccentId)[theme].set.accent;
  const surface = theme === 'dark' ? mix(ink.text, base, 0.065) : mix('#ffffff', base, 0.72);
  const tokens = {
    night: base,
    'night-2': mix(ink.text, base, 0.03),
    stone: mix(ink.text, base, theme === 'dark' ? 0.04 : 0.045),
    surface,
    raise: theme === 'dark' ? mix(ink.text, base, 0.11) : '#ffffff',
    line: mix(ink.text, base, theme === 'dark' ? 0.17 : 0.16),
  };
  // Readability guard: every text colour on every surface it is used on.
  for (const [role, fg] of Object.entries({ text: ink.text, soft: ink.soft, muted: ink.muted, accent, red: ink.red, ok: ink.ok, amber: ink.amber, info: ink.info })) {
    for (const bg of [tokens.night, tokens.stone, tokens.surface]) {
      const ratio = contrast(fg, bg);
      if (ratio < AA) throw new Error(`looks: ${pack.id}: ${role} ${fg} on ${bg} is ${ratio.toFixed(2)}:1, below ${AA}:1`);
    }
  }
  const [radius, pill] = RADIUS[pack.set.corners as keyof typeof RADIUS] ?? RADIUS.standard;
  // How much of the page colour must cover the wallpaper where text sits directly on it.
  const dim = Math.max(0.55, minDim(stops, theme, accent));
  const vars: Record<string, string> = {
    '--wall': `url(${import.meta.env.BASE_URL}wallpapers/${wallpaperFile(wallpaper, theme)})`,
    '--dim': `${Math.round(dim * 100)}%`,
  };
  if (pack.id !== DEFAULT_LOOK) {
    Object.assign(vars, Object.fromEntries(Object.entries(tokens).map(([k, v]) => [`--${k}`, v])), {
      '--text': ink.text,
      '--soft': ink.soft,
      '--muted': ink.muted,
      '--teal': accent,
      '--red-hi': ink.red,
      '--amber': ink.amber,
      '--ok': ink.ok,
      '--info': ink.info,
      '--plan': ink.plan,
      '--radius': radius,
      '--pill': pill,
      '--shadow': theme === 'dark' ? 'rgb(0 0 0 / 0.55)' : 'rgb(60 45 30 / 0.2)',
      'color-scheme': theme,
    });
  }
  // Contour's stops are [base, line, second base, hot line]. In 3D the lines need more presence than on the flat wallpaper.
  const terrain = wallpaper === 'contour' ? { base, line: mix(ink.text, stops[1], theme === 'dark' ? 0.16 : 0.3), hot: mix(ink.red, stops[3], 0.45) } : undefined;
  return { id: pack.id, name: pack.name, note: pack.note, theme, wallpaper, wallpaperName: WALLPAPERS[wallpaper].name, file: wallpaperFile(wallpaper, theme), accent, terrain, vars };
}

export const looks: Look[] = THEME_PACKS.map(build);

/** One wallpaper file per wallpaper and theme the packs use. */
export const wallpaperFiles = [...new Map(looks.map((l) => [l.file, { file: l.file, wallpaper: l.wallpaper, theme: l.theme }])).values()];

/** The style sheet that applies a look when <html data-look="…"> is set. The default look is :root. */
export function looksCss(): string {
  const block = (sel: string, vars: Record<string, string>) => `${sel}{${Object.entries(vars).map(([k, v]) => `${k}:${v}`).join(';')}}`;
  return looks.map((l) => block(l.id === DEFAULT_LOOK ? ':root' : `:root[data-look="${l.id}"]`, l.vars)).join('\n');
}
