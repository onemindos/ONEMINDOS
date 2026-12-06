// SPDX-License-Identifier: Apache-2.0
import { decodeWellnessBody } from '@onemind/sdk';
import type { BuiltinRecord } from '../registry';

export function dayLine(record: BuiltinRecord) {
  const { entry } = decodeWellnessBody(record.body);
  if (!entry) return undefined;
  const parts: string[] = [];
  if (entry.sleep_minutes != null) parts.push(`Sleep ${Math.floor(entry.sleep_minutes / 60)} h ${entry.sleep_minutes % 60} min`);
  if (entry.steps != null) parts.push(`${entry.steps.toLocaleString()} steps`);
  if (entry.heart_rate_bpm != null) parts.push(`${entry.heart_rate_bpm} bpm`);
  return parts.join(' · ') || undefined;
}

export const EMPTY = { icon: 'activity', title: 'No daily records yet',
  hint: 'Log sleep, steps and heart rate for a day, or import a JSON file. Entries are private to you until you share them.',
  action: 'Log your first day' } as const;
