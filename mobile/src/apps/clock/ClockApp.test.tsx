// SPDX-License-Identifier: Apache-2.0
import { NavigationContainer } from '@react-navigation/native';
import { fireEvent, render, screen } from '@testing-library/react-native';
import { ClockApp } from './ClockApp';

const mockCreate = jest.fn();
const mockApi = { builtinRecords: async () => ({ records: [] }), createBuiltinRecord: mockCreate };
jest.mock('../../session', () => ({ useSignedIn: () => ({ api: mockApi }) }));

it('guides world clock entry and saves the chosen time zone', async () => {
  mockCreate.mockResolvedValueOnce({ id: 'world', title: 'Office' });
  await render(<NavigationContainer><ClockApp /></NavigationContainer>);
  const save = await screen.findByRole('button', { name: 'Add world clock' });
  expect(save).toBeDisabled();
  expect(screen.getByText('Enter a name for this item.')).toBeTruthy();
  await fireEvent.changeText(screen.getByLabelText('Name'), 'Office');
  await fireEvent.changeText(screen.getByLabelText('Time zone'), 'Unknown/City');
  expect(save).toBeDisabled();
  expect(screen.getByText(/time zone is unknown/i)).toBeTruthy();
  await fireEvent.changeText(screen.getByLabelText('Time zone'), 'Europe/Paris');
  await fireEvent.press(save);
  expect(await screen.findByText('World clock saved.')).toBeTruthy();
  expect(mockCreate).toHaveBeenCalledWith('clock', { title: 'Office', kind: 'zone', body: 'Europe/Paris' }, expect.any(String));
});

it('validates minutes and local alarm dates next to their fields', async () => {
  await render(<NavigationContainer><ClockApp /></NavigationContainer>);
  await fireEvent.press(await screen.findByRole('radio', { name: 'Timer' }));
  await fireEvent.changeText(screen.getByLabelText('Name'), 'Reminder');
  await fireEvent.changeText(screen.getByLabelText('Minutes'), '0');
  expect(screen.getByText(/positive duration/)).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Start timer' })).toBeDisabled();
  await fireEvent.press(screen.getByRole('radio', { name: 'Alarm' }));
  const alarm = screen.getByLabelText('Local date and time');
  expect(alarm.props.value).toBe('');
  await fireEvent.changeText(alarm, '2027-02-30 09:30');
  expect(screen.getByRole('button', { name: 'Set alarm' })).toBeDisabled();
  await fireEvent.changeText(alarm, '2000-01-01 09:30');
  expect(screen.getByText('Choose a time in the next 365 days.')).toBeTruthy();
  const next = new Date();
  next.setDate(next.getDate() + 2);
  const pad = (n: number) => String(n).padStart(2, '0');
  const date = `${next.getFullYear()}-${pad(next.getMonth() + 1)}-${pad(next.getDate())}`;
  await fireEvent.changeText(alarm, date);
  expect(screen.getByRole('button', { name: 'Set alarm' })).toBeDisabled();
  await fireEvent.changeText(alarm, `${date}T09:30:00-05:00`);
  expect(screen.getByRole('button', { name: 'Set alarm' })).toBeEnabled();
  await fireEvent.changeText(alarm, `${date} 09:30`);
  expect(screen.getByRole('button', { name: 'Set alarm' })).toBeEnabled();
});
