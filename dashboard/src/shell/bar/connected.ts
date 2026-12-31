// SPDX-License-Identifier: Apache-2.0
// The controls the hub offers today (controls.ts lists them). Each reads the hub's own answer and never shows a made-up one.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { OneMindError, uuid4, type components } from '@onemind/sdk';
import { personStorage } from '../../data/prefs';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import type { LevelControl, PowerControl, ToggleControl } from './controls';

type SystemControls = components['schemas']['SystemControls'];
const none = () => Promise.resolve(undefined);

/** Restart and Shut down stand side by side and need the same answer: who asks while a question is on its way waits for that one. */
let asking: { token: string | null | undefined; answer: Promise<SystemControls> } | undefined;
function systemControls(token: string | null | undefined, ask: () => Promise<SystemControls>): Promise<SystemControls> {
  if (asking?.token === token) return asking!.answer;
  const mine = { token, answer: ask().finally(() => { if (asking === mine) asking = undefined; }) };
  asking = mine;
  return mine.answer;
}

function usePowerAction(type: 'system.restart' | 'system.shutdown'): PowerControl {
  const { token, mock } = useSignedIn();
  const sdk = useGateway(token);
  const res = usePoll(() => mock ? none() : systemControls(token, () => viaSdk(() => sdk.call<SystemControls>({ method: 'GET', path: '/v1/system/controls' }))), 0);
  const key = useRef(uuid4());
  const found = res.data?.controls?.find(control => control.type === type);
  const off = mock ? 'Needs a real box' : res.error?.status === 403 ? 'Owner only' : res.error ? 'Unknown'
    : !res.data ? 'Checking' : !found?.available ? found?.unavailable_reason ?? 'Not available' : undefined;
  return {
    off,
    ask: async () => {
      const action = await viaSdk(() => sdk.call<components['schemas']['Action']>({ method: 'POST', path: '/v1/system/actions', body: { type, idempotency_key: key.current } }));
      key.current = uuid4();
      return { id: action.id };
    },
  };
}

export const useRestart = () => usePowerAction('system.restart');
export const useShutdown = () => usePowerAction('system.shutdown');

/** The box's own screen. The slider moves at once; the hub is told when it rests, with the rest of the settings as they are then. */
export function useBrightness(): LevelControl {
  const { token, mock } = useSignedIn();
  const sdk = useGateway(token);
  const res = usePoll(() => mock ? none() : viaSdk(() => sdk.display.get()), 0);
  const [moved, setMoved] = useState<number>();
  const [failed, setFailed] = useState(false);
  const timer = useRef<number>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const { reload } = res;
  const save = async (level: number) => {
    try {
      const { blank_after_minutes, lock_after_minutes, outputs } = await sdk.display.get();
      await sdk.display.set({ blank_after_minutes, lock_after_minutes, outputs, brightness_percent: level });
      setFailed(false);
    } catch { setFailed(true); }
    await reload();
    setMoved(undefined);
  };
  return {
    level: moved ?? res.data?.brightness_percent ?? null, min: 5, busy: !res.data,
    note: failed ? 'Not saved' : res.error?.status === 403 ? 'Owner only' : res.error ? 'Unknown' : !res.data ? 'Checking' : undefined,
    set: level => {
      setMoved(level);
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => void save(level), 400);
    },
  };
}

type Quiet = { from?: string; to?: string };
const usual = () => ({
  tz: (() => { try { return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'; } catch { return 'UTC'; } })(),
  from: '22:00', to: '07:00', except_severity: ['critical'], except_topics: ['approvals'],
});

/** Quiet hours in the person's notification settings, kept on the hub: no pop-ups between two times each day. */
export function useDoNotDisturb(): ToggleControl {
  const { token, person, mock } = useSignedIn();
  const sdk = useGateway(token);
  const memory = useMemo(() => personStorage(person), [person]);
  const [state, setState] = useState<{ prefs: Record<string, unknown>; etag: string } | 'unknown'>();
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const read = useCallback(async () => {
    try { setState(await sdk.notifications.preferences.get()); } catch { setState('unknown'); }
  }, [sdk]);
  useEffect(() => { if (!mock) void read(); }, [mock, read]);

  const current = typeof state === 'object' ? state : undefined;
  const quiet = current?.prefs.quiet_hours as Quiet | null | undefined;
  const on = !!quiet;
  const set = async (next: boolean) => {
    if (!current || busy) return;
    setBusy(true);
    setNote('');
    try {
      let hours: unknown = null;
      if (next) {
        hours = usual();
        // The times this person had before it was switched off here.
        try { const kept: unknown = JSON.parse(memory?.getItem('shell.quiet') ?? 'null'); if (kept && typeof kept === 'object') hours = kept; } catch { /* the usual times */ }
      } else {
        try { memory?.setItem('shell.quiet', JSON.stringify(quiet)); } catch { /* the times are just not remembered */ }
      }
      setState(await sdk.notifications.preferences.save({ ...current.prefs, quiet_hours: hours }, current.etag));
    } catch (e) {
      if (e instanceof OneMindError && e.status === 409) { await read(); setNote('Changed somewhere else, try again'); }
      else setNote('Not saved');
    } finally { setBusy(false); }
  };
  return {
    on, busy: busy || !current, set: next => void set(next),
    state: mock ? 'Needs a real box' : note || (state === undefined ? 'Checking' : state === 'unknown' ? 'Unknown' : quiet ? (quiet.from && quiet.to ? `${quiet.from} to ${quiet.to}` : 'On') : 'Off'),
  };
}
