// SPDX-License-Identifier: Apache-2.0
import * as Notifications from 'expo-notifications';
import { briefNotificationsOn, scheduleBriefs, setBriefNotifications } from './schedule';

const schedule = Notifications.scheduleNotificationAsync as jest.Mock;
const cancel = Notifications.cancelScheduledNotificationAsync as jest.Mock;
const permissions = Notifications.getPermissionsAsync as jest.Mock;

beforeEach(() => {
  schedule.mockClear();
  cancel.mockClear();
});

it('is on by default and schedules two daily local briefs whose lock-screen text holds no facts', async () => {
  expect(await briefNotificationsOn()).toBe(true);
  expect(await scheduleBriefs(true)).toBe(true);
  expect(schedule.mock.calls.map(([req]) => [req.identifier, req.content, req.trigger])).toEqual([
    ['onemind-brief-morning', { title: 'Your morning brief is ready', data: { onemind_brief: 'morning' } },
      { type: 'daily', hour: 7, minute: 30 }],
    ['onemind-brief-evening', { title: 'Your evening brief is ready', data: { onemind_brief: 'evening' } },
      { type: 'daily', hour: 18, minute: 30 }],
  ]);
});

it('one tap off cancels both and is remembered on this phone', async () => {
  expect(await setBriefNotifications(false)).toBe(false);
  expect(cancel.mock.calls.map(([id]) => id)).toEqual(['onemind-brief-morning', 'onemind-brief-evening']);
  expect(schedule).not.toHaveBeenCalled();
  expect(await briefNotificationsOn()).toBe(false);
  await setBriefNotifications(true);
  expect(await briefNotificationsOn()).toBe(true);
});

it('never asks for permission by itself', async () => {
  permissions.mockResolvedValueOnce({ granted: false, canAskAgain: true });
  expect(await scheduleBriefs(true)).toBe(false);
  expect(Notifications.requestPermissionsAsync).not.toHaveBeenCalled();
  expect(schedule).not.toHaveBeenCalled();
});
