// SPDX-License-Identifier: Apache-2.0
// App categories and deployment classes from docs/design/TAXONOMY.md (§1, §2).
// The slugs are what the manifest and catalog API carry; names are what people read.
import type { ShellIconName } from '../shell/icons';
import type { Tone } from '../tokens/tokens';

export const CATEGORY_SLUGS = [
  'home',
  'files',
  'media',
  'notes',
  'productivity',
  'communication',
  'ai',
  'automation',
  'network',
  'monitoring',
  'news',
  'developer',
  'family',
  'finance',
  'learning',
  'field',
] as const;
export type CategorySlug = (typeof CATEGORY_SLUGS)[number];

export interface CategoryInfo {
  slug: CategorySlug;
  name: string;
  icon: ShellIconName;
}

/** In TAXONOMY.md §1 table order: daily essentials first, specialist categories last. */
export const CATEGORIES: readonly CategoryInfo[] = [
  { slug: 'home', name: 'Home & IoT', icon: 'home' },
  { slug: 'files', name: 'Files & Photos', icon: 'folder' },
  { slug: 'media', name: 'Media', icon: 'play' },
  { slug: 'notes', name: 'Notes & Knowledge', icon: 'note' },
  { slug: 'productivity', name: 'Productivity', icon: 'tasks' },
  { slug: 'communication', name: 'Chat & Social', icon: 'chat' },
  { slug: 'ai', name: 'AI & Agents', icon: 'agent' },
  { slug: 'automation', name: 'Automation', icon: 'flow' },
  { slug: 'network', name: 'Network & Security', icon: 'lock' },
  { slug: 'monitoring', name: 'Monitoring', icon: 'activity' },
  { slug: 'news', name: 'News & Intel', icon: 'radar' },
  { slug: 'developer', name: 'Developer', icon: 'code' },
  { slug: 'family', name: 'Family & Health', icon: 'heart' },
  { slug: 'finance', name: 'Finance', icon: 'wallet' },
  { slug: 'learning', name: 'Learning & Games', icon: 'book' },
  { slug: 'field', name: 'Field & Robotics', icon: 'radio' },
];

const BY_SLUG = new Map(CATEGORIES.map((c) => [c.slug, c]));

/** Legacy slugs still on `main` (TAXONOMY.md §1.3, "Slugs already on main"). */
const LEGACY: Record<string, CategorySlug> = {
  'home-automation': 'home',
  notifications: 'automation',
  security: 'network',
};

/** Normalise a catalog category to one of the 16 slugs; `undefined` when it cannot be placed. */
export function categoryOf(raw: string | undefined | null): CategoryInfo | undefined {
  if (!raw) return undefined;
  const slug = (BY_SLUG.has(raw as CategorySlug) ? raw : LEGACY[raw]) as CategorySlug | undefined;
  return slug ? BY_SLUG.get(slug) : undefined;
}

/** Deployment class (TAXONOMY.md §2): derived by the gateway, never typed by hand. */
export const DEPLOY_CLASSES = ['core', 'market-verified', 'market-community', 'list-only', 'private'] as const;
export type DeployClass = (typeof DEPLOY_CLASSES)[number];

export interface DeployClassInfo {
  label: string;
  /** Short words for a tile badge; empty when the class needs no badge on Home. */
  badge: string;
  tone: Tone;
  /** One sentence, as the TrustCard says it. */
  sentence: string;
}

export const DEPLOY_CLASS: Record<DeployClass, DeployClassInfo> = {
  core: { label: 'Part of OneMind', badge: 'System', tone: 'neutral', sentence: 'Part of OneMind. Updates with the system.' },
  'market-verified': { label: 'Verified', badge: '', tone: 'ok', sentence: 'From the Market; passed every OneMind check.' },
  'market-community': { label: 'Community', badge: 'Community', tone: 'neutral', sentence: 'From the Market; not fully checked by OneMind.' },
  'list-only': { label: 'Link only', badge: 'Link only', tone: 'info', sentence: 'Listed only; OneMind does not ship it.' },
  private: { label: 'Private', badge: 'Your own', tone: 'info', sentence: 'Your own deployment, only on this OneMind.' },
};

/** Home's "Show" filter groups the classes the way a person thinks of them. */
export const SOURCE_FILTERS = [
  { id: 'all', label: 'All' },
  { id: 'market', label: 'From the Market', classes: ['market-verified', 'market-community'] as DeployClass[] },
  { id: 'private', label: 'Your own', classes: ['private'] as DeployClass[] },
  { id: 'core', label: 'System', classes: ['core'] as DeployClass[] },
] as const;
export type SourceFilter = (typeof SOURCE_FILTERS)[number]['id'];
