// SPDX-License-Identifier: Apache-2.0
import { OneMindError, type LegacyBriefing } from '@onemind/sdk';
import { fireEvent, render, screen } from '@testing-library/react-native';
import { BriefView, type BriefClient } from './BriefView';
import { ageOf, heldNote, phoneTarget, plainFactsNote } from './model';

const NOW = Date.parse('2026-11-11T22:00:30Z');
// The shape GET /v1/legacy/briefing answered in core/tests/test_legacy_brief.py on a box with no model.
const plain: LegacyBriefing = {
  text: 'Good morning. 0 alerts · 1 approval.', period: 'morning', generated_at: '2026-11-11T22:00:00Z',
  legacy: 'not_set_up', worded_by: 'rules', summary: null,
  sections: [
    { id: 'waiting', title: 'What waits for you', state: 'attention', source: 'approvals',
      lines: [{ text: '1 decision waits for you.', href: '/approvals', as_of: null }] },
    { id: 'day', title: 'Your day', state: 'ok', source: 'calendar',
      lines: [{ text: 'Next: Dentist, today at 10:00.', href: '/apps/calendar/records/7d1c3f6e-0d3a-4c1e-9a55-2b1f0c9e4a10', as_of: '2026-11-11T21:58:00Z' }] },
    { id: 'backups', title: 'Your backups', state: 'not_set_up', source: 'backups',
      lines: [{ text: 'Backups are not set up yet: backups are not switched on.', href: '/backups', as_of: null }] },
    { id: 'weather', title: 'Weather', state: 'ok', source: 'weather',
      lines: [{ text: 'Today: 3 to 10 °C.', href: '/apps/weather', as_of: '2026-11-11T21:00:00Z' }] },
  ],
};

function client(answer: (opts?: { words?: string }) => Promise<LegacyBriefing>) {
  const briefing = jest.fn((_tz?: string, opts?: { words?: string }) => answer(opts));
  return { fake: { legacy: { briefing } } as unknown as BriefClient, briefing };
}

it('shows the plain facts with honest states, ages and doors, and says why it is plain', async () => {
  const { fake } = client(async () => plain);
  const onOpen = jest.fn();
  await render(<BriefView client={fake} now={NOW} onOpen={onOpen} />);
  expect(await screen.findByText('Good morning. 0 alerts · 1 approval.')).toBeTruthy();
  expect(screen.getByText('Legacy is not set up, so this brief is the plain facts.')).toBeTruthy();
  expect(screen.queryByTestId('brief-word')).toBeNull(); // nothing to word it with
  expect(screen.getByText('Needs a look')).toBeTruthy();
  expect(screen.getByText('Not set up')).toBeTruthy();
  expect(screen.getByText('reported 2m ago')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('brief-day-line-0'));
  expect(onOpen).toHaveBeenLastCalledWith({ name: 'BuiltinApp', params: { id: 'calendar', recordId: '7d1c3f6e-0d3a-4c1e-9a55-2b1f0c9e4a10' } });
  await fireEvent.press(screen.getByTestId('brief-waiting-line-0'));
  expect(onOpen).toHaveBeenLastCalledWith({ name: 'Tabs', params: { screen: 'Approvals' } });
});

it('asks Legacy to word it only when the person taps, and keeps the facts when it cannot', async () => {
  const ready = { ...plain, legacy: 'ready' as const };
  const { fake, briefing } = client(async (opts) => (opts?.words === 'legacy'
    ? { ...ready, worded_by: 'legacy', summary: 'One decision waits. Dentist at ten.' } : ready));
  await render(<BriefView client={fake} now={NOW} onOpen={jest.fn()} />);
  await fireEvent.press(await screen.findByTestId('brief-word'));
  expect(await screen.findByText('One decision waits. Dentist at ten.')).toBeTruthy();
  expect(briefing.mock.calls.map((call) => call[1])).toEqual([{}, { words: 'legacy' }]);
  expect(screen.getByText('1 decision waits for you.')).toBeTruthy();
  expect(plainFactsNote({ legacy: 'unavailable', worded_by: 'rules' }, true))
    .toBe('Legacy could not word it just now, so this brief is the plain facts.');
});

it('says when the brief is not open to this account, and when the box could not answer', async () => {
  const denied = client(async () => { throw new OneMindError(404, 'not_found', 'no'); });
  const page = await render(<BriefView client={denied.fake} now={NOW} onOpen={jest.fn()} />);
  expect(await screen.findByText('The brief is not available to your account on this box.')).toBeTruthy();
  await page.unmount();
  await render(<BriefView client={client(async () => { throw new Error('offline'); }).fake} now={NOW} onOpen={jest.fn()} />);
  expect(await screen.findByText('Could not read the brief from the box.')).toBeTruthy();
});

it('maps only the links the phone has a screen for', () => {
  expect(phoneTarget('/feed')).toEqual({ name: 'Activity' });
  expect(phoneTarget('/updates')).toEqual({ name: 'OsUpdates' });
  expect(phoneTarget('/apps/weather')).toEqual({ name: 'BuiltinApp', params: { id: 'weather' } });
  expect(phoneTarget('/spaces?show=x')).toBeNull();
  expect(phoneTarget('https://example.com')).toBeNull();
  expect(ageOf(null, NOW)).toBeNull();
  expect(heldNote({ mode: 'focus', held: 1, more: 0 })).toBe('Focus is holding 1 card.');
  expect(heldNote({ mode: 'calm', held: 0, more: 0 })).toBeNull();
});
