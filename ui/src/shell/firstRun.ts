// SPDX-License-Identifier: Apache-2.0
// First-run wizard logic (backlog ONB-P1, ONB-B1, ONB-B2; parity item PU-05).
// Pure functions: the screens render them, `onemind init` (planned, ONB-B1) runs the same
// steps headless. Starter apps are not installed by the wizard: each becomes an `app.install`
// request the owner approves on Home after setup (P1).
import type { CSSProperties } from 'react';
import { ACCENTS as APPEARANCE_ACCENTS, ACCENT_IDS as APPEARANCE_ACCENT_IDS, DEFAULT_ACCENT, presetAccent, type AccentId as AppearanceAccentId } from '../customize/accents';
import type { ThemeChoice } from '../lib/theme';
import { deployClass, type CategorySlug, type DeployClass } from './taxonomy';
import { locationProblem, type PlaceLocation } from './onboarding/location';

// "Build the map" (founder decision 2026-12-02, docs/design/onboarding/): the saved "The map draws
// itself" concept with a little of "Desktop assembles". Welcome says what the box does; naming the place
// is the signature beat ("Drawing your map"); each later answer adds one honest thing to the same map
// (where it is, the first Space, waiting apps as dock tiles, the approval ring, a backup line), and setup
// ends on the desktop Map. Spaces and "A few new things" are optional. Backups stay last before Ready:
// the gateway closes the wizard once settings and the kit are saved, so nothing optional may come after.
export const ONBOARDING_STEPS = [
  { id: 'welcome', title: 'Welcome to OneMind', short: 'Welcome' },
  { id: 'box', title: 'Name your place', short: 'Your place' },
  { id: 'address', title: 'Where is your place?', short: 'Address' },
  { id: 'owner', title: 'Become the owner', short: 'Owner' },
  { id: 'spaces', title: 'Make your first Space', short: 'Spaces' },
  { id: 'appearance', title: 'Make it yours', short: 'Look' },
  { id: 'apps', title: 'Pick your first apps', short: 'Apps' },
  { id: 'decide', title: 'AI can ask. Only you approve.', short: 'Approvals' },
  { id: 'features', title: 'A few new things', short: 'New' },
  { id: 'backups', title: 'Protect your data', short: 'Backups' },
  { id: 'done', title: 'Your place is ready', short: 'Ready' },
] as const;
export type StepId = (typeof ONBOARDING_STEPS)[number]['id'];

/** The steps this wizard shows: the owner step only when no owner exists yet, Spaces only when the box can save one. */
export function visibleSteps(opts: { ownerConfigured?: boolean; spaces?: boolean } = {}): ReadonlyArray<(typeof ONBOARDING_STEPS)[number]> {
  return ONBOARDING_STEPS.filter(({ id }) => !(id === 'owner' && opts.ownerConfigured) && !(id === 'spaces' && !opts.spaces));
}

// ---------- accents ----------
// The presets are the Appearance settings' own (src/customize), so a colour picked here is one
// Settings knows. presetAccent() derives each set and guarantees AA contrast in both themes.
export const ACCENT_IDS = APPEARANCE_ACCENT_IDS;
export type AccentId = AppearanceAccentId;
export const accentName = (id: AccentId): string => APPEARANCE_ACCENTS[id].name;

/**
 * CSS variables that re-tint a subtree with an accent. `light-dark()` follows the
 * `color-scheme` the token sheet sets for System, Light and Dark. The default Atlas accent returns {}.
 */
export function accentVars(id: AccentId): CSSProperties {
  if (id === DEFAULT_ACCENT) return {};
  const { light: l, dark: d } = presetAccent(id);
  const pair = (k: keyof typeof l.set) => `light-dark(${l.set[k]}, ${d.set[k]})`;
  return {
    '--om-color-accent': pair('accent'),
    '--om-color-accent-hover': pair('hover'),
    '--om-color-accent-text': pair('text'),
    '--om-color-accent-soft': pair('soft'),
  } as CSSProperties;
}

// ---------- draft ----------
export type PasskeyState = 'none' | 'waiting' | 'registered' | 'failed';
export type BackupDestination = 'usb' | 'peer' | 's3' | 'later';
/** The approval practice: optional, and it calls no API. */
export type PracticeAnswer = 'none' | 'approved' | 'denied';

export interface OnboardingDraft {
  boxName: string;
  /** Shown on the Map and the phone; saved as the site's name. */
  placeName: string;
  /** The owner's own words; kept on the box, never looked up online. */
  address: string;
  location?: PlaceLocation;
  practice: PracticeAnswer;
  /** The second practice request (an install): a normal button, no hold. Calls no API. */
  practiceInstall: boolean;
  /** The starter Space or kit picked in the Spaces step; none means "not now". */
  spaceKit?: string;
  /** The OneMind brief on Overview (founder decision 2026-12-02: on by default, one tap off). */
  brief: boolean;
  timeZone: string;
  ownerName: string;
  passkey: PasskeyState;
  theme: ThemeChoice;
  accent: AccentId;
  starterApps: string[];
  backup: { destination: BackupDestination; kitSaved: boolean; destinationId?: string };
}

export function emptyDraft(timeZone = 'UTC'): OnboardingDraft {
  return {
    boxName: '',
    placeName: '',
    address: '',
    practice: 'none',
    practiceInstall: false,
    brief: true,
    timeZone,
    ownerName: '',
    passkey: 'none',
    theme: 'system',
    accent: DEFAULT_ACCENT,
    starterApps: [],
    backup: { destination: 'usb', kitSaved: false },
  };
}

/** The box name becomes its LAN name (`<name>.local`), so it follows DNS label rules (RFC 1123). */
export function validateBoxName(name: string): string | null {
  if (!name) return 'Give your box a name.';
  if (name.length > 63) return 'Use 63 characters or fewer.';
  if (!/^[a-z0-9-]+$/.test(name)) return 'Use lowercase letters, numbers and hyphens only.';
  if (name.startsWith('-') || name.endsWith('-')) return 'Start and end with a letter or number.';
  return null;
}

/** "Dana's Home Hub" → "danas-home-hub". */
export function slugifyBoxName(input: string): string {
  return input
    .toLowerCase()
    .normalize('NFKD')
    .replace(/[̀-ͯ']/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 63)
    .replace(/-+$/, '');
}

/** Why the person cannot continue yet; empty means they can. */
export function stepIssues(step: StepId, d: OnboardingDraft): string[] {
  const out: string[] = [];
  if (step === 'box') {
    const e = validateBoxName(d.boxName);
    if (e) out.push(e);
    if (!d.timeZone) out.push('Choose a time zone.');
    if (d.placeName.trim().length > 128) out.push('Use 128 characters or fewer for the place name.');
  }
  if (step === 'address') {
    // Skippable: no position is fine. A position that is there must be one the gateway accepts.
    const problem = d.location && locationProblem(d.location.lat, d.location.lon);
    if (problem) out.push(problem);
    if (d.address.trim().length > 256) out.push('Use 256 characters or fewer for the address.');
  }
  if (step === 'owner') {
    if (!d.ownerName.trim()) out.push('Enter your name.');
    if (d.ownerName.trim().length > 64) out.push('Use 64 characters or fewer for your name.');
    if (d.passkey !== 'registered') out.push('Create a passkey. The owner signs in with it; there is no password.');
  }
  if (step === 'backups' && !d.backup.kitSaved) {
    out.push('Save the emergency kit first. Without it nobody can recover this box.');
  }
  return out;
}

/** Steps that must be done before Finish; the emergency kit cannot be skipped (ONB-B2). */
export function finishIssues(d: OnboardingDraft): Array<{ step: StepId; issue: string }> {
  return ONBOARDING_STEPS.flatMap((s) => stepIssues(s.id, d).map((issue) => ({ step: s.id, issue })));
}

/** Furthest step a person may jump to in the shown list: every step before it must be complete. */
export function furthestReachable(d: OnboardingDraft, steps: ReadonlyArray<{ id: StepId }> = ONBOARDING_STEPS): number {
  for (let i = 0; i < steps.length; i++) {
    if (stepIssues(steps[i]!.id, d).length > 0) return i;
  }
  return steps.length - 1;
}

/** The requests the wizard creates on Finish (contract §3). Nothing installs without approval. */
export function finishRequests(d: OnboardingDraft): Array<{ type: 'app.install'; params: { app_id: string } }> {
  return d.starterApps.map((app_id) => ({ type: 'app.install', params: { app_id } }));
}

const q = (s: string) => (/^[\w@%+=:,./-]+$/.test(s) ? s : `'${s.replace(/'/g, `'\\''`)}'`);

/** The headless twin of this wizard (ONB-B1, planned CLI verb). The passkey step stays interactive. */
export function initCommand(d: OnboardingDraft): string {
  const parts = ['onemind init', `--name ${q(d.boxName || '<name>')}`, `--timezone ${q(d.timeZone)}`, `--owner ${q(d.ownerName.trim() || '<your name>')}`];
  if (d.theme !== 'system') parts.push(`--theme ${d.theme}`);
  if (d.accent !== DEFAULT_ACCENT) parts.push(`--accent ${d.accent}`);
  if (d.backup.destination !== 'later') parts.push(`--backup ${d.backup.destination}`);
  if (d.starterApps.length) parts.push(`--request-apps ${d.starterApps.join(',')}`);
  return parts.join(' ');
}

// ---------- starter apps ----------
export interface StarterApp {
  id: string;
  name: string;
  tagline: string;
  category: CategorySlug;
  deployClass: DeployClass;
  plugin?: boolean;
  minMemoryMb: number;
  /** In the edition's launch set (TAXONOMY §4 "Recommended for this box"). */
  recommended?: boolean;
}

/** Apps the wizard may offer: Market classes a person can request (no core, link-only or private). */
export function offerable(apps: StarterApp[]): StarterApp[] {
  return apps.filter((a) => deployClass(a.deployClass).requestable && a.deployClass !== 'private');
}

/** Category counts in TAXONOMY order, only categories that have offerable apps. */
export function categoryCounts(apps: StarterApp[], order: readonly CategorySlug[]): Array<{ slug: CategorySlug; count: number }> {
  return order.map((slug) => ({ slug, count: apps.filter((a) => a.category === slug).length })).filter((c) => c.count > 0);
}

export function toggleApp(selected: string[], id: string): string[] {
  return selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id];
}

/** Total memory the chosen apps ask for, so the screen can compare it with the hub's free memory. */
export function selectedMemoryMb(apps: StarterApp[], selected: string[]): number {
  return apps.filter((a) => selected.includes(a.id)).reduce((s, a) => s + a.minMemoryMb, 0);
}
