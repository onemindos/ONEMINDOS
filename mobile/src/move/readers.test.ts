// SPDX-License-Identifier: Apache-2.0
// Move to OneMind on the phone: what the phone's Contacts and Calendar hand over, and the sealed password export
// opened the way the box opens it (core builtin_apps/vault/importer.py).
import { testBox } from '../test/expoCryptoWeb';
import { chunks, contactIn, eventIn, fileKind, PART_BYTES, sealExport, vaultImportContext } from './readers';

jest.mock('expo-crypto', () => jest.requireActual('../test/expoCryptoWeb').expoCryptoWeb());

describe('phone contacts and events', () => {
  it('keeps every phone, email and address, and skips a contact without an id', () => {
    expect(contactIn({
      id: '42', name: ' Ana Lee ', company: 'Field Crew', note: 'Met at the trail',
      phoneNumbers: [{ number: '+1 555 0100' }, { number: '' }, { number: '+1 555 0109' }],
      emails: [{ email: 'ana@example' }],
      addresses: [{ street: '1 Long Road', city: 'Springfield', region: 'IL', postalCode: '62701', country: 'United States' }],
    })).toEqual({
      source_id: '42', name: 'Ana Lee', phones: ['+1 555 0100', '+1 555 0109'], emails: ['ana@example'],
      addresses: ['1 Long Road, Springfield, IL, 62701, United States'], organization: 'Field Crew', notes: 'Met at the trail',
    });
    expect(contactIn({ name: 'No id' })).toBeUndefined();
  });

  it('sends each event time with its zone, keyed by the occurrence', () => {
    const e = eventIn({ id: 'ev1', title: 'Seed order call', startDate: '2026-12-03T15:00:00.000Z', endDate: new Date('2026-12-03T16:00:00Z'),
      allDay: false, location: 'Barn', notes: null });
    expect(e).toEqual({ source_id: 'ev1@2026-12-03T15:00:00.000Z', title: 'Seed order call', starts_at: '2026-12-03T15:00:00.000Z',
      ends_at: '2026-12-03T16:00:00.000Z', all_day: false, location: 'Barn', notes: '' });
    expect(eventIn({ id: 'bad', startDate: 'not a date', endDate: 'x' })).toBeUndefined();
  });

  it('splits into parts and tells export files apart by their name only', () => {
    expect(chunks([1, 2, 3, 4, 5], 2)).toEqual([[1, 2], [3, 4], [5]]);
    expect([fileKind('contacts.VCF'), fileKind('cal.ics'), fileKind('Chrome Passwords.csv'), fileKind('photo.jpg')])
      .toEqual(['contacts', 'calendar', 'passwords', undefined]);
  });
});

describe('the sealed password export', () => {
  it('opens part by part with the box key, each bound to its place, and never carries the clear text', async () => {
    const box = await testBox();
    const row = 'trail club,https://trail.example/login,ana,fixture-password-only,\n';
    const text = 'name,url,username,password,note\n' + row.repeat(Math.ceil((PART_BYTES * 1.5) / row.length));
    const parts = await sealExport(text, box.publicKey);
    expect(parts).toHaveLength(2);
    expect(JSON.stringify(parts)).not.toContain('fixture-password-only');
    const opened = [await box.open(parts[0]!, vaultImportContext(0)), await box.open(parts[1]!, vaultImportContext(1))];
    expect(opened.join('')).toBe(text);
    await expect(box.open(parts[1]!, vaultImportContext(0))).rejects.toThrow(); // parts cannot be swapped
    expect(vaultImportContext(3)).toBe('onemind/app-secrets/@vault/import/3');
    await expect(sealExport('', box.publicKey)).rejects.toThrow('empty');
  });
});
