// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from 'vitest';
import { validContent, websiteAddress } from './pageContent';

describe('Home website cards', () => {
  it('keeps HTTPS links with a query and fragment in personal pages', () => {
    const url = 'https://example.test/guide?topic=home%20cards&lang=en#editing';
    expect(websiteAddress(url)).toBe(url);
    expect(validContent({ id: 'website:example', size: 'regular', content: { title: 'Guide', value: url } })).toBe(true);
  });

  it.each([
    'http://example.test/?topic=home#editing',
    'javascript:alert(1)',
    '//example.test/?topic=home#editing',
    'https://person@example.test/?topic=home#editing',
    'https://person:password@example.test/?topic=home#editing',
    'https://example.test/?topic=' + 'a'.repeat(2048),
  ])('rejects a disallowed address', url => {
    expect(websiteAddress(url)).toBeUndefined();
  });
});
