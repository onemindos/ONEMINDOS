// SPDX-License-Identifier: Apache-2.0
// JS side of the home-screen module (Android only: widgets and pinned icons). On iPhone, in tests and in Expo
// Go the native module is absent and `homeNative` is undefined; callers treat that as "not available here".
import { requireOptionalNativeModule } from 'expo';

export interface HomeNative {
  setNeedsYou(count: number, at: number): void;
  setSpacePanel(title: string, lines: string[], at: number): void;
  /** The state line for the ongoing notification and the Quick Settings tiles (N2). Absent in builds before it. */
  setStatus?(state: 'stopped' | 'needs' | 'calm' | 'off', title: string, text: string, count: number, at: number): void;
  setStatusNotification?(enabled: boolean): void;
  statusNotificationEnabled?(): boolean;
  clear(): void;
  canPin(): boolean;
  pinShortcut(id: string, label: string, url: string): boolean;
}

export const homeNative: HomeNative | undefined = requireOptionalNativeModule<HomeNative>('OneMindHome') ?? undefined;
