// SPDX-License-Identifier: Apache-2.0
// N2: what the Android notification line and the Quick Settings tiles say. One of four states, chosen by the
// same priority as the OneMind disc (ONEMIND-EXPERIENCE 2.1): Stopped first, then Needs you, then Calm.
// Only what the app really read from the box is shown: before the first read, or when signed out, the state is
// `off` and the notification and tiles say "Open OneMind", never a made-up "all calm".
import { homeNative, type HomeNative } from '../../modules/onemind-home';

export type StatusState = 'stopped' | 'needs' | 'calm' | 'off';

export interface Status {
  state: StatusState;
  title: string;
  text: string;
  count: number;
}

export interface StatusInput {
  /** The box answered at least once on this phone. */
  signedIn: boolean;
  /** True when a Stop is active, false when none is, undefined when the phone has not read it (yet). */
  stopActive?: boolean;
  /** Waiting decisions, or undefined before the first read. */
  pending?: number;
}

export function statusFor({ signedIn, stopActive, pending }: StatusInput): Status {
  if (!signedIn) return { state: 'off', title: 'OneMind', text: 'Open OneMind to connect.', count: 0 };
  if (stopActive) return { state: 'stopped', title: 'OneMind: Stopped', text: 'A Stop is active. Open to resume.', count: pending ?? 0 };
  if (pending === undefined) return { state: 'off', title: 'OneMind', text: 'Open OneMind to refresh.', count: 0 };
  if (pending > 0) {
    return { state: 'needs', title: 'OneMind: Needs you', text: pending === 1 ? '1 decision is waiting.' : `${pending} decisions are waiting.`, count: pending };
  }
  return { state: 'calm', title: 'OneMind: All calm', text: 'Nothing is waiting for you.', count: 0 };
}

type StatusNative = Pick<HomeNative, 'setStatus' | 'setStatusNotification' | 'statusNotificationEnabled'>;

export function publishStatus(status: Status, native: StatusNative | undefined = homeNative, now = Date.now()): boolean {
  try {
    if (!native?.setStatus) return false;
    native.setStatus(status.state, status.title, status.text, Math.max(0, Math.floor(status.count)), now);
    return true;
  } catch {
    return false;
  }
}

/** Is this build able to show the status notification and tiles (Android with the native module)? */
export function statusSurfaceAvailable(native: StatusNative | undefined = homeNative): boolean {
  return typeof native?.setStatusNotification === 'function';
}

export function statusNotificationOn(native: StatusNative | undefined = homeNative): boolean {
  try { return !!native?.statusNotificationEnabled?.(); } catch { return false; }
}

export function setStatusNotification(on: boolean, native: StatusNative | undefined = homeNative): boolean {
  try {
    if (!native?.setStatusNotification) return false;
    native.setStatusNotification(on);
    return true;
  } catch {
    return false;
  }
}
