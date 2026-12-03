// SPDX-License-Identifier: Apache-2.0
// The morning and evening brief notification (ONEMIND-EXPERIENCE §2.4; founder 2026-12-02: on by default, one
// tap off). It is a local notification scheduled on this phone, so it needs no server and works offline. The
// lock screen shows only "Your morning brief is ready"; the facts are read from the box when it is opened.
import { useEffect } from 'react';
import { useNavigation } from '@react-navigation/native';
import { Notifications } from '../device/notifications';
import { loadSecret, saveSecret } from '../storage';
import { briefTitle } from './model';

export const BRIEF_TIMES = { morning: { hour: 7, minute: 30 }, evening: { hour: 18, minute: 30 } } as const;
const PERIODS = ['morning', 'evening'] as const;
const KEY = 'onemind.brief.notify';
export const briefNotificationId = (period: (typeof PERIODS)[number]) => `onemind-brief-${period}`;

/** On unless the person turned it off on this phone. */
export async function briefNotificationsOn(): Promise<boolean> {
  return (await loadSecret(KEY)) !== 'off';
}

/**
 * Replace this phone's two daily brief notifications. Never asks for permission by itself: without it the
 * brief is still in the app, and Settings › Notifications is where the person allows it.
 * Returns true when both are scheduled.
 */
export async function scheduleBriefs(on: boolean): Promise<boolean> {
  for (const period of PERIODS) {
    await Notifications.cancelScheduledNotificationAsync(briefNotificationId(period)).catch(() => undefined);
  }
  if (!on || !(await Notifications.getPermissionsAsync()).granted) return false;
  for (const period of PERIODS) {
    await Notifications.scheduleNotificationAsync({
      identifier: briefNotificationId(period),
      content: { title: briefTitle(period), data: { onemind_brief: period } },
      trigger: { type: Notifications.SchedulableTriggerInputTypes.DAILY, ...BRIEF_TIMES[period] },
    });
  }
  return true;
}

export async function setBriefNotifications(on: boolean): Promise<boolean> {
  await saveSecret(KEY, on ? 'on' : 'off');
  return scheduleBriefs(on);
}

/** Mounted once inside navigation: keeps the schedule in place and opens the Brief when one is tapped. */
export function useBriefNotifications() {
  const nav = useNavigation();
  useEffect(() => {
    void briefNotificationsOn().then(scheduleBriefs).catch(() => undefined);
    const sub = Notifications.addNotificationResponseReceivedListener((r) => {
      if (r.notification.request.identifier.startsWith('onemind-brief-')) nav.navigate('Brief');
    });
    return () => sub.remove();
  }, [nav]);
}
