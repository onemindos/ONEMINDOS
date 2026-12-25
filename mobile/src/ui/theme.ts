// SPDX-License-Identifier: Apache-2.0
// The phone's theme comes from the OneMind design tokens (ui/src/tokens/tokens.ts → tokens.generated.ts,
// docs/design/TOKENS.md): the same colour roles, spacing, radii and type scale as the dashboard.
// Screens use only these names; they never pick raw colours.
import { useSyncExternalStore } from 'react';
import { useColorScheme } from 'react-native';
import { tokens } from './tokens.generated';

type Roles = { [K in keyof typeof tokens.light]: string };

function fromRoles(r: Roles) {
  return {
    bg: r.bg,
    card: r.surface,
    sunken: r['surface-sunken'],
    raised: r['surface-raised'],
    text: r.text,
    muted: r['text-muted'],
    subtle: r['text-subtle'],
    border: r.border,
    borderStrong: r['border-strong'],
    controlBorder: r['control-border'],
    action: r.action,
    actionText: r['action-text'],
    actionHover: r['action-hover'],
    accent: r.accent,
    accentText: r['accent-text'],
    accentSoft: r['accent-soft'],
    focus: r.focus,
    danger: r.danger,
    dangerText: r['danger-text'],
    ok: r['ok-fg'],
    okBg: r['ok-bg'],
    okBorder: r['ok-border'],
    warn: r['warn-fg'],
    warnBg: r['warn-bg'],
    warnBorder: r['warn-border'],
    bad: r['bad-fg'],
    badBg: r['bad-bg'],
    badBorder: r['bad-border'],
    info: r['info-fg'],
    infoBg: r['info-bg'],
    infoBorder: r['info-border'],
    neutral: r['neutral-fg'],
    neutralBg: r['neutral-bg'],
    neutralBorder: r['neutral-border'],
    /** Anything an AI agent did or asked for (docs/design/TOKENS.md). */
    agent: r['agent-fg'],
    agentBg: r['agent-bg'],
    agentBorder: r['agent-border'],
  };
}

const light = fromRoles(tokens.light);
export type Palette = typeof light;
const dark: Palette = fromRoles(tokens.dark);

/**
 * How this phone looks: what the box says (theme, accent) and what this phone overrides.
 * The box's choice is kept on the hub (UMB-P07, GET /v1/appearance): 'system' (or nothing yet) follows the phone,
 * 'light' and 'dark' win over it, so the phone looks like the person's desktop. This phone may override the
 * scheme and the text size for itself ("per-device override"); the override never leaves the phone.
 */
type ThemeChoice = 'system' | 'light' | 'dark';
export type DeviceScheme = 'box' | ThemeChoice;
export interface AccentSet { accent: string; hover: string; text: string; soft: string }
export interface BoxAccent { id: string; light: AccentSet; dark: AccentSet }
export const TEXT_SCALES = [1, 1.15, 1.3] as const;

let boxChoice: ThemeChoice = 'system';
let deviceScheme: DeviceScheme = 'box';
let boxAccent: BoxAccent | undefined;
let textScale = 1;
let version = 0;
const themeListeners = new Set<() => void>();
const changed = () => {
  version += 1;
  themeListeners.forEach((l) => l());
};
const subscribeTheme = (l: () => void) => {
  themeListeners.add(l);
  return () => void themeListeners.delete(l);
};

export function setThemeChoice(choice: ThemeChoice): void {
  if (choice === boxChoice) return;
  boxChoice = choice;
  changed();
}
export function setDeviceScheme(scheme: DeviceScheme): void {
  if (scheme === deviceScheme) return;
  deviceScheme = scheme;
  changed();
}
/** The accent the box serves for this person, or undefined to use the tokens' own accent. */
export function setBoxAccent(next: BoxAccent | undefined): void {
  if (next?.id === boxAccent?.id && JSON.stringify(next) === JSON.stringify(boxAccent)) return;
  boxAccent = next;
  changed();
}

/** What a text-scale value from storage or the hub is allowed to be: one of the steps, else 1. */
export const cleanTextScale = (v: unknown): number => (TEXT_SCALES as readonly number[]).includes(v as number) ? (v as number) : 1;

/**
 * Larger text in OneMind. `font` is read while a screen renders, so changing the numbers in place and then
 * notifying makes every screen that uses a theme grow at once; the phone's own font size setting still applies on top.
 */
export function setTextScale(scale: number): void {
  const next = cleanTextScale(scale);
  if (next === textScale) return;
  textScale = next;
  for (const k of ['xs', 'sm', 'md', 'lg', 'xl', 'xxl'] as const) font[k] = Math.round(BASE_FONT[k] * next * 10) / 10;
  changed();
}

/** Whether the screen is dark: this phone's override, else the box's choice, else the phone's setting. */
export function useIsDark(): boolean {
  const system = useColorScheme();
  useSyncExternalStore(subscribeTheme, () => version);
  const choice = deviceScheme === 'box' ? boxChoice : deviceScheme;
  return (choice === 'system' ? system : choice) === 'dark';
}

const palettes = new Map<string, Palette>();
function paletteFor(isDark: boolean, accent: BoxAccent | undefined): Palette {
  const base = isDark ? dark : light;
  if (!accent) return base;
  const set = isDark ? accent.dark : accent.light;
  const key = `${isDark ? 'd' : 'l'}${set.accent}${set.text}${set.soft}`;
  let p = palettes.get(key);
  if (!p) {
    p = { ...base, accent: set.accent, accentText: set.text, accentSoft: set.soft };
    palettes.set(key, p);
  }
  return p;
}

export function useTheme(): Palette {
  const isDark = useIsDark();
  return paletteFor(isDark, boxAccent);
}

/** px from a token value ('16px', '1.125rem'). */
const px = (v: string) => Number.parseFloat(v) * (v.endsWith('rem') ? 16 : 1);
const S = tokens.scale;

export const space = { xs: px(S.space['1']), sm: px(S.space['2']), md: px(S.space['3']), lg: px(S.space['4']), xl: px(S.space['6']) };
/** Cards use radius-lg, controls radius-md (ui/src/styles/components.css). */
export const radius = px(S.radius.lg);
export const radiusControl = px(S.radius.md);
export const touchTarget = px(S.layout['touch-target']);
export const font: { xs: number; sm: number; md: number; lg: number; xl: number; xxl: number; semibold: '600'; bold: '700' } = {
  xs: px(S['font-size'].xs),
  sm: px(S['font-size'].sm),
  md: px(S['font-size'].md),
  lg: px(S['font-size'].lg),
  xl: px(S['font-size'].xl),
  xxl: px(S['font-size']['2xl']),
  semibold: S['font-weight'].semibold as '600',
  bold: S['font-weight'].bold as '700',
};

const BASE_FONT = { xs: font.xs, sm: font.sm, md: font.md, lg: font.lg, xl: font.xl, xxl: font.xxl };

/** OneMind Red exactly as the logo draws it (brand/brand.json). */
export const BRAND_RED = '#FF333A';
