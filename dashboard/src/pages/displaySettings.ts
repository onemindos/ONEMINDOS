// SPDX-License-Identifier: Apache-2.0
import type { DisplayChange, OneMind } from '@onemind/sdk';
import { viaSdk } from '../lib/gateway';

export async function saveDisplaySettings(client: OneMind, change: Partial<DisplayChange>) {
  // The API replaces the whole setting. Read the other page's values at save time.
  const { blank_after_minutes, lock_after_minutes, brightness_percent, outputs } = await viaSdk(() => client.display.get());
  return viaSdk(() => client.display.set({ blank_after_minutes, lock_after_minutes, brightness_percent, outputs, ...change }));
}
