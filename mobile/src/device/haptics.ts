// SPDX-License-Identifier: Apache-2.0
// Haptics for the moments that matter (ONEMIND-EXPERIENCE P1, TASKS-G "deeper native"): the start and
// the end of a Stop or approval hold, and the outcome of a decision. Feedback only: a vibration never
// approves, stops or resumes anything, and a phone without a vibration motor (or a failed call) is
// simply silent. The OS "touch feedback" / "haptics" setting still decides whether the phone vibrates.
import * as Haptics from 'expo-haptics';

export type Moment =
  /** A finger went down on a hold button (Stop, physical approval). */
  | 'hold-start'
  /** The two seconds are up and the action was sent. */
  | 'hold-done'
  /** The box accepted an approval. */
  | 'approved'
  /** A request was denied. */
  | 'denied'
  /** The box refused or could not be reached: nothing was changed. */
  | 'failed';

const PLAY: Record<Moment, () => Promise<void>> = {
  'hold-start': () => Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light),
  'hold-done': () => Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Heavy),
  approved: () => Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success),
  denied: () => Haptics.notificationAsync(Haptics.NotificationFeedbackType.Warning),
  failed: () => Haptics.notificationAsync(Haptics.NotificationFeedbackType.Error),
};

/** Play the pattern for one moment. Never throws and never waits for the motor. */
export function pulse(moment: Moment): void {
  try {
    void PLAY[moment]().catch(() => undefined);
  } catch {
    /* no haptics engine here (simulator, tablet, Expo Go on web) */
  }
}
