// SPDX-License-Identifier: Apache-2.0
import * as Haptics from 'expo-haptics';
import { pulse, type Moment } from './haptics';

jest.mock('expo-haptics', () => ({
  ImpactFeedbackStyle: { Light: 'light', Heavy: 'heavy' },
  NotificationFeedbackType: { Success: 'success', Warning: 'warning', Error: 'error' },
  impactAsync: jest.fn(async () => undefined),
  notificationAsync: jest.fn(async () => undefined),
}));

beforeEach(() => jest.clearAllMocks());

it.each<[Moment, 'impactAsync' | 'notificationAsync', string]>([
  ['hold-start', 'impactAsync', 'light'],
  ['hold-done', 'impactAsync', 'heavy'],
  ['approved', 'notificationAsync', 'success'],
  ['denied', 'notificationAsync', 'warning'],
  ['failed', 'notificationAsync', 'error'],
])('%s plays its own pattern', (moment, fn, kind) => {
  pulse(moment);
  expect(Haptics[fn]).toHaveBeenCalledWith(kind);
});

it('stays silent when the engine throws or rejects', () => {
  (Haptics.impactAsync as jest.Mock).mockImplementationOnce(() => { throw new Error('no engine'); });
  expect(() => pulse('hold-start')).not.toThrow();
  (Haptics.notificationAsync as jest.Mock).mockRejectedValueOnce(new Error('denied'));
  expect(() => pulse('approved')).not.toThrow();
});
