// SPDX-License-Identifier: Apache-2.0
// What a person left of the panels of a Space: the line between the rows, the one at full size, the ones put away.
// The hub's Space has only the line between the columns (`split`) and refuses a field it does not know, so this stays in
// this browser. When the hub gets the fields, this file is what changes.
import { useMemo, useState } from 'react';
import { personStorage } from '../../data/prefs';
import { useSignedIn } from '../../session';

export interface PanelPlaces { row: number; full: number | null; away: number[] }
export const ROW_MIN = 0.2;
export const ROW_MAX = 0.8;
export const clampRow = (value: number) => Math.min(ROW_MAX, Math.max(ROW_MIN, Math.round(value * 1000) / 1000));
const START: PanelPlaces = { row: 0.5, full: null, away: [] };

/** Saved places, as far as they fit a Space with this many panels. */
export function readPlaces(raw: string | null, count: number): PanelPlaces {
  try {
    const saved = JSON.parse(raw ?? 'null') as Partial<PanelPlaces> | null;
    if (!saved || typeof saved !== 'object') return START;
    const known = (n: unknown): n is number => Number.isInteger(n) && (n as number) >= 0 && (n as number) < count;
    const away = Array.isArray(saved.away) ? [...new Set(saved.away.filter(known))] : [];
    return {
      row: Number.isFinite(saved.row) ? clampRow(saved.row!) : START.row, away,
      full: known(saved.full) && !away.includes(saved.full) ? saved.full : null,
    };
  } catch { return START; }
}

/** After panel `index` was closed, the ones behind it move up. */
export function withoutPanel({ row, full, away }: PanelPlaces, index: number): PanelPlaces {
  const moved = (n: number) => n > index ? n - 1 : n;
  return { row, full: full === null || full === index ? null : moved(full), away: away.filter(n => n !== index).map(moved) };
}

export function usePanelPlaces(spaceId: string, count: number) {
  const { person } = useSignedIn();
  const memory = useMemo(() => personStorage(person), [person]);
  const key = `spaces.panels.${spaceId}`;
  const [kept, setKept] = useState<{ key: string; raw: string | null }>();
  const raw = kept?.key === key ? kept.raw : (() => { try { return memory?.getItem(key) ?? null; } catch { return null; } })();
  const set = (next: PanelPlaces) => {
    const text = JSON.stringify(next);
    setKept({ key, raw: text });
    try { memory?.setItem(key, text); } catch { /* Private or full storage still permits this visit. */ }
  };
  return [readPlaces(raw, count), set] as const;
}
