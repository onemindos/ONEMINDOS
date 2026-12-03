// SPDX-License-Identifier: Apache-2.0
import { encodeWellnessBody } from '@onemind/sdk';
import { render, screen } from '@testing-library/react-native';
import type { BuiltinRecord } from '../../api/client';
import { WellnessDetails } from './WellnessDetails';

const RECORD: BuiltinRecord = {
  id: 'wellness-test', kind: 'daily', title: 'Daily entry', body: 'Earlier wellness note',
  author: 'owner', version: 1, deleted: false, created_at: '2026-12-01T12:00:00Z', updated_at: '2026-12-01T12:00:00Z',
};

it('reads old entries and renders local date and saved measurements from newer ones', async () => {
  const view = await render(<WellnessDetails record={RECORD} />);
  expect(screen.getByText('Earlier wellness note')).toBeTruthy();
  const body = encodeWellnessBody({ date: '2026-12-01', sleep_minutes: 420, steps: 0, heart_rate_bpm: 70 });
  await view.rerender(<WellnessDetails record={{ ...RECORD, body }} />);
  expect(screen.getByText('Date · 2026-12-01')).toBeTruthy();
  expect(screen.getByText('Sleep · 420 min')).toBeTruthy();
  expect(screen.getByText('Steps · 0')).toBeTruthy();
  expect(screen.getByText('Heart rate · 70 bpm')).toBeTruthy();
});
