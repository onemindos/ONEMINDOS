// SPDX-License-Identifier: Apache-2.0
import { encodeContactBody } from '@onemind/sdk';
import { render, screen } from '@testing-library/react-native';
import type { BuiltinRecord } from '../../api/client';
import { ContactDetails } from './ContactDetails';

const EMAIL = ['fixture', 'example.test'].join('@');
const RECORD: BuiltinRecord = {
  id: 'contact-test', kind: 'contact', title: 'A contact', place_id: 'workshop', body: 'Original contact note',
  author: 'owner', version: 1, deleted: false, created_at: '2026-12-01T12:00:00Z', updated_at: '2026-12-01T12:00:00Z',
};

it('renders structured contact values and preserves older free-text bodies', async () => {
  const view = await render(<ContactDetails record={RECORD} />);
  expect(screen.getByText('Original contact note')).toBeTruthy();
  const body = encodeContactBody({ phone: '202-555-0134', email: EMAIL, address: 'Fixture Lane', notes: '' });
  await view.rerender(<ContactDetails record={{ ...RECORD, body }} />);
  expect(screen.getByText('Phone · 202-555-0134')).toBeTruthy();
  expect(screen.getByText(`Email · ${EMAIL}`)).toBeTruthy();
  expect(screen.getByText('Address · Fixture Lane')).toBeTruthy();
  expect(screen.getByText('Place · workshop')).toBeTruthy();
});
