// SPDX-License-Identifier: Apache-2.0
import type { HomeCard } from './document';

export const contentName = { heading: 'Heading', text: 'Text', website: 'Website link' };
export type ContentKind = keyof typeof contentName;
export const CONTENT_KINDS = Object.keys(contentName) as ContentKind[];

export function contentKind(id: string) {
  const [kind] = id.split(':');
  return CONTENT_KINDS.find(entry => entry === kind);
}

export function websiteAddress(value: string): string | undefined {
  if (value.length > 2048 || !URL.canParse(value)) return;
  const url = new URL(value);
  if (url.protocol === 'https:' && !url.username && !url.password) return url.href;
}

export function validContent(card: HomeCard): boolean {
  const kind = contentKind(card.id);
  if (!kind) return card.content === undefined;
  const { title, value } = card.content ?? {};
  if (typeof title !== 'string' || !title.trim() || title.length > 80) return false;
  if (kind === 'heading') return value === undefined;
  if (kind === 'website') return typeof value === 'string' && !!websiteAddress(value);
  return typeof value === 'string' && !!value.trim() && value.length <= 1200;
}
