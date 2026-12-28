// SPDX-License-Identifier: Apache-2.0
import type { Handle } from '../../shell/wm/geometry';
import { PAGE_CARD_LIMIT, type HomeCard } from './document';

export interface CardRect { id: string; x: number; y: number; width: number; height: number }

export const COLUMNS = 12;
const MAX_ROW = 512;
const MIN_WIDTH = 3;
const MIN_HEIGHT = 2;
const MAX_HEIGHT = 12;
const clamp = (n: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, n));
export const readingOrder = (a: CardRect, b: CardRect) => a.y - b.y || a.x - b.x;
const overlaps = (a: CardRect, b: CardRect) =>
  a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;

function valid(rect: CardRect) {
  return [rect.x, rect.y, rect.width, rect.height].every(Number.isInteger)
    && rect.x >= 0 && rect.y >= 0 && rect.y <= MAX_ROW
    && rect.width >= MIN_WIDTH && rect.x + rect.width <= COLUMNS
    && rect.height >= MIN_HEIGHT && rect.height <= MAX_HEIGHT;
}

function firstSpace(id: string, width: number, height: number, occupied: CardRect[]): CardRect {
  for (let y = 0; ; y++) {
    for (let x = 0; x + width <= COLUMNS; x++) {
      const rect = { id, x, y, width, height };
      if (!occupied.some(other => overlaps(rect, other))) return rect;
    }
  }
}

/** Keep every valid existing position before making room for newly discovered cards. */
export function reconcileLayout(cards: Pick<HomeCard, 'id' | 'size'>[], saved: CardRect[] = []): CardRect[] {
  const present = new Set(cards.map(card => card.id));
  const occupied: CardRect[] = [];
  for (const rect of saved) {
    if (present.has(rect.id) && valid(rect) && !occupied.some(other => other.id === rect.id || overlaps(rect, other))) occupied.push(rect);
  }
  for (const card of cards) {
    if (occupied.some(rect => rect.id === card.id)) continue;
    const large = card.size === 'large';
    occupied.push(firstSpace(card.id, large ? 8 : 4, large ? 5 : 3, occupied));
  }
  return occupied.sort(readingOrder);
}

export function positionCard(rect: CardRect, handle: Handle, dx: number, dy: number): CardRect {
  let { x, y, width, height } = rect;
  if (handle === 'move') return { ...rect, x: clamp(x + dx, 0, COLUMNS - width), y: clamp(y + dy, 0, MAX_ROW) };
  if (handle.includes('w')) {
    const right = x + width;
    x = clamp(x + dx, 0, right - MIN_WIDTH);
    width = right - x;
  }
  if (handle.includes('e')) width = clamp(width + dx, MIN_WIDTH, COLUMNS - x);
  if (handle.includes('n')) {
    const bottom = y + height;
    y = clamp(y + dy, Math.max(0, bottom - MAX_HEIGHT), bottom - MIN_HEIGHT);
    height = bottom - y;
  }
  if (handle.includes('s')) height = clamp(height + dy, MIN_HEIGHT, MAX_HEIGHT);
  return { ...rect, x, y, width, height };
}

/** Resolve collisions by pushing the other cards down. Leave other coordinates alone. */
export function placeCard(layout: CardRect[], rect: CardRect): CardRect[] {
  const placed = [rect];
  for (const other of layout.filter(item => item.id !== rect.id).sort(readingOrder)) {
    let next = other;
    let blockers = placed.filter(item => overlaps(item, next));
    while (blockers.length) {
      next = { ...next, y: Math.max(...blockers.map(item => item.y + item.height)) };
      blockers = placed.filter(item => overlaps(item, next));
    }
    placed.push(next);
  }
  return placed.every(valid) ? placed.sort(readingOrder) : layout;
}

export function tidyLayout(layout: CardRect[]): CardRect[] {
  const placed: CardRect[] = [];
  for (const rect of [...layout].sort(readingOrder)) {
    placed.push(firstSpace(rect.id, rect.width, rect.height, placed));
  }
  return placed.sort(readingOrder);
}

export function geometryKey(scope: string | undefined, page: string) {
  return scope ? `onemind.home.geometry.v1:${JSON.stringify([scope, page])}` : undefined;
}

export function readGeometry(key: string | undefined): CardRect[] {
  if (!key) return [];
  try {
    const value: unknown = JSON.parse(window.localStorage.getItem(key) ?? '[]');
    return Array.isArray(value) ? value.slice(0, PAGE_CARD_LIMIT).filter((rect): rect is CardRect =>
      !!rect && typeof rect.id === 'string' && valid(rect)) : [];
  } catch { return []; }
}

export function saveGeometry(key: string | undefined, layout: CardRect[]) {
  if (!key) return;
  window.localStorage.setItem(key, JSON.stringify(layout));
}
