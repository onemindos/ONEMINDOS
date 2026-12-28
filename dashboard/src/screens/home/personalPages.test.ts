// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from 'vitest';
import { decodePages, personalPagesKey } from './personalPages';

describe('Personal Home pages', () => {
  it('separates different people and boxes and requires both identifiers', () => {
    expect(personalPagesKey('box-a', 'person-a')).not.toBe(personalPagesKey('box-a', 'person-b'));
    expect(personalPagesKey('box-a', 'person-a')).not.toBe(personalPagesKey('box-b', 'person-a'));
    expect(personalPagesKey('box-a')).toBeUndefined();
  });

  it('starts with editable pages and keeps an intentionally empty collection', () => {
    expect(decodePages(null).map(page => page.name)).toEqual(['Family', 'Business', 'This box']);
    expect(decodePages('[]')).toEqual([]);
  });

  it('loads 24 cards on a personal page and rejects a 25th', () => {
    const page = { id: 'collection', name: 'Collection', cards: Array.from({ length: 24 }, (_, i) => ({ id: `app:demo-${i}`, size: 'regular' })) };
    expect(decodePages(JSON.stringify([page]))).toEqual([page]);
    page.cards.push({ id: 'app:overflow', size: 'regular' });
    expect(() => decodePages(JSON.stringify([page]))).toThrow();
  });

  it('rejects a corrupt or unknown document without rewriting it', () => {
    expect(() => decodePages('[{"id":"home","name":"Home","cards":[]}]')).toThrow();
    expect(() => decodePages('[{"id":"bookmarks","name":"Links","cards":[{}]}]')).toThrow();
  });
});
