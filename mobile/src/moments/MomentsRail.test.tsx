// SPDX-License-Identifier: Apache-2.0
import type { Moment, MomentList } from '@onemind/sdk';
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { Alert } from 'react-native';
import { MomentsRail, type MomentsClient } from './MomentsRail';

function moment(n: number, klass: Moment['class'] = 'attention'): Moment {
  return {
    id: `mom_${String(n).padStart(24, '0')}`, app: 'agents', kind: 'proposal', class: klass,
    ref: { kind: 'action', id: `act_${n}` }, title: `Proposal ${n}`, line: 'hermes asks to install Uptime Kuma',
    place: null, actions: [{ label: 'Open', href: '/agents' }], created_at: '2026-11-11T21:00:00Z',
    expires_at: '2026-11-11T23:00:00Z', why: 'Shown because Agents: Proposal waiting',
  };
}

function client(lists: MomentList[]) {
  const list = jest.fn(async () => lists.shift() ?? { mode: 'calm' as const, moments: [], held: 0, more: 0, available: true });
  const dismiss = jest.fn(async () => ({ push_limit: 3, muted: [], pushes_used: 0, push_window_resets_at: null }));
  return { fake: { me: { moments: { list, dismiss } } } as unknown as MomentsClient, list, dismiss };
}

afterEach(() => jest.restoreAllMocks());

it('shows at most five cards that only open things, and says what the mode holds back', async () => {
  const six = [1, 2, 3, 4, 5, 6].map((n) => moment(n));
  const { fake } = client([{ mode: 'focus', moments: six, held: 2, more: 1, available: true }]);
  const onOpen = jest.fn();
  await render(<MomentsRail client={fake} onOpen={onOpen} />);
  expect(await screen.findByText('Proposal 1')).toBeTruthy();
  expect(screen.queryByText('Proposal 6')).toBeNull();
  expect(screen.getByText('Focus is holding 2 cards. 1 more after these.')).toBeTruthy();
  await fireEvent.press(screen.getByTestId(`moment-${six[0]?.id}`));
  expect(onOpen).toHaveBeenCalledWith({ name: 'Agents' });
  expect(screen.queryByText(/approve|deny|stop/i)).toBeNull();
});

it('holding a card explains it and mutes it for this person; screen readers get the same actions', async () => {
  const first = moment(1);
  const { fake, dismiss, list } = client([{ mode: 'calm', moments: [first], held: 0, more: 0, available: true }]);
  const alert = jest.spyOn(Alert, 'alert').mockImplementation(() => undefined);
  await render(<MomentsRail client={fake} onOpen={jest.fn()} />);
  const card = await screen.findByTestId(`moment-${first.id}`);
  await fireEvent(card, 'longPress');
  expect(alert).toHaveBeenCalledWith('Proposal 1', 'Shown because Agents: Proposal waiting', expect.any(Array));
  const fewer = alert.mock.calls[0]?.[2]?.find((b) => b.text === 'Fewer like this');
  await act(async () => fewer?.onPress?.());
  expect(dismiss).toHaveBeenCalledWith(first.id, 'kind');
  expect(await screen.findByText('Nothing from your apps right now.')).toBeTruthy();
  expect(list).toHaveBeenCalledTimes(2);
  expect(card.props.accessibilityActions.map((a: { label: string }) => a.label))
    .toEqual(['Why am I seeing this?', 'Hide this card', 'Fewer like this', 'Not from this app']);
});

it('says so plainly when the box cannot answer', async () => {
  const list = jest.fn(async () => { throw new Error('offline'); });
  await render(<MomentsRail client={{ me: { moments: { list } } } as unknown as MomentsClient} onOpen={jest.fn()} />);
  expect(await screen.findByText('Could not read moments from the box.')).toBeTruthy();
});

it('says the rail is not available when nothing on the box offers moments (alpha truth batch)', async () => {
  const reason = 'Moments are not available on this box yet, because no app on this box offers moments yet; the rail stays empty until one does.';
  const { fake } = client([{ mode: 'calm', moments: [], held: 0, more: 0, available: false, reason }]);
  await render(<MomentsRail client={fake} onOpen={jest.fn()} />);
  expect(await screen.findByText(reason)).toBeTruthy();
  expect(screen.queryByText('Nothing from your apps right now.')).toBeNull();
});
