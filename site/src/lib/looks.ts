// SPDX-License-Identifier: Apache-2.0
// Import the OS patterns and shapes. The site always uses the founder's
// red, black and white palette, even when the OS preset uses a different hue.
import { fieldColors } from '../data/field-colors.mjs';
import { THEME_PACKS } from '../../../ui/src/customize/packs';
import { WALLPAPERS, type Stops, type WallpaperId } from '../../../ui/src/customize/wallpapers';
import { contrast, mix } from '../../../ui/src/customize/color';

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
// Bright red has 4.94:1 contrast with brand black. Small text on varied
// surfaces needs the lighter tint or darker shade below.
const brand = { red: '#FF333A', deep: '#ED1C24', black: '#171717', white: '#FFFFFF' };
const palette = {
  dark: {
    night: '#060913', 'night-2': '#080c19', stone: '#0b1020', surface: '#111928', raise: '#1d2438', line: '#38445b',
    text: brand.white, soft: '#dedede', muted: '#b8b8b8', accent: fieldColors['home-education'].dark,
  },
  light: {
    night: brand.white, 'night-2': '#fafafa', stone: '#f5f5f5', surface: '#eeeeee', raise: '#ffffff', line: '#d3d3d3',
    text: brand.black, soft: '#383838', muted: '#595959', accent: fieldColors['home-education'].light,
  },
};
const stopsByTheme: Record<LookTheme, Stops> = {
  dark: [brand.black, '#494949', '#282828', '#303d43', '#647780'],
  light: [brand.white, '#cccccc', '#f5f5f5', '#d7dfe1', '#8a999f'],
};

export const wallpaperFile = (id: WallpaperId, theme: LookTheme) => `${id}-${theme}.svg`;

/** The wallpaper as a standalone SVG document, taken from the CSS value the OS generator returns. */
export function wallpaperSvg(id: WallpaperId, theme: LookTheme): string {
  const css = WALLPAPERS[id].render(stopsByTheme[theme]);
  const found = /url\("data:image\/svg\+xml,([^"]+)"\)/.exec(css);
  if (!found) throw new Error(`looks: wallpaper ${id} is not an SVG wallpaper; the site only uses SVG ones`);
  return decodeURIComponent(found[1]!);
}

function build(pack: (typeof THEME_PACKS)[number]): Look {
  const theme = pack.set.theme as LookTheme;
  if (theme !== 'light' && theme !== 'dark') throw new Error(`looks: pack ${pack.id} has no fixed theme`);
  const wallpaper = pack.set.wallpaper as WallpaperId;
  const colors = palette[theme];
  const { night, stone, surface, raise, accent, text, soft, muted } = colors;
  for (const fg of [text, soft, muted, accent, ...Object.values(fieldColors).map(pair => pair[theme])]) {
    for (const bg of [night, stone, surface, raise]) {
      if (contrast(fg, bg) < AA) throw new Error(`looks: ${pack.id}: ${fg} on ${bg} is below AA`);
    }
  }
  if (contrast(brand.red, brand.black) < AA) throw new Error('Button contrast is below AA');
  const [radius, pill] = RADIUS[pack.set.corners as keyof typeof RADIUS] ?? RADIUS.standard;
  const vars = {
    ...Object.fromEntries(Object.entries(fieldColors).map(([slug, pair]) => [`--field-${slug}`, pair[theme]])),
    ...Object.fromEntries(Object.entries(fieldColors).map(([slug, pair]) => [`--light-${slug}`, pair.partner])),
    ...Object.fromEntries(Object.entries(colors).map(([k, v]) => [`--${k}`, v])),
    '--red': brand.red, '--deep-red': brand.deep, '--black': brand.black, '--white': brand.white,
    '--wall': `url(${import.meta.env.BASE_URL}wallpapers/${wallpaperFile(wallpaper, theme)})`,
    '--dim': '92%', '--radius': radius, '--pill': pill,
    '--shadow': theme === 'dark' ? 'rgb(0 0 0 / 0.5)' : 'rgb(0 0 0 / 0.14)',
    'color-scheme': theme,
  };
  const terrain = wallpaper === 'contour'
    ? { base: night, line: mix(text, night, 0.25), hot: mix(text, night, 0.52) }
    : undefined;
  const note = `${theme === 'dark' ? 'Dark' : 'Light'} · ${pack.set.corners} corners`;
  return { id: pack.id, name: pack.name, note, theme, wallpaper, wallpaperName: WALLPAPERS[wallpaper].name, file: wallpaperFile(wallpaper, theme), accent, terrain, vars };
}

export const looks: Look[] = THEME_PACKS.map(build);

/** One wallpaper file per wallpaper and theme the packs use. */
export const wallpaperFiles = [...new Map(looks.map((l) => [l.file, { file: l.file, wallpaper: l.wallpaper, theme: l.theme }])).values()];

/** The style sheet that applies a look when <html data-look="…"> is set. The default look is :root. */
export function looksCss(): string {
  const block = (sel: string, vars: Record<string, string>) => `${sel}{${Object.entries(vars).map(([k, v]) => `${k}:${v}`).join(';')}}`;
  return looks.map((l) => block(l.id === DEFAULT_LOOK ? ':root' : `:root[data-look="${l.id}"]`, l.vars)).join('\n');
}
