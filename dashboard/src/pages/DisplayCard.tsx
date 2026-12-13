// SPDX-License-Identifier: Apache-2.0
// Settings > Appearance, "Display" (I17): when the box's own screen blanks, its brightness, and each connected monitor's
// size and rotation. GET and PUT /v1/system/display through @onemind/sdk, owner only. A monitor is remembered by its
// make, model and serial, so it comes back as set when it is plugged in again. The same settings are
// `onemind system display` on the box. A mode is offered only from the list the monitor itself reports.
// Worklist 60: when the screen locks (swaylock on the box, and the gateway refuses whatever is signed in on it until
// someone types their password there), and a button that locks it now from wherever the owner is.
// Issue #2347: the main screen, where the dashboard, its setup code and sign-in open. Automatic follows the rule (an
// external monitor while a laptop's lid is closed, else the built-in panel, else the first one); the owner may pick one.
import { useState } from 'react';
import { Button, Card } from '@onemind/ui';
import type { DisplayChange, DisplayView } from '@onemind/sdk';
import { usePoll } from '../lib/hooks';
import { useGateway, viaSdk } from '../lib/gateway';
import { useSignedIn } from '../session';
import { Load, useRun } from './parts';

const BLANK = [0, 5, 10, 15, 30, 60, 120];
const LOCK = [0, 2, 5, 10, 15, 30, 60];
const ROTATIONS = [['normal', 'Upright'], ['90', 'Turned right'], ['180', 'Upside down'], ['270', 'Turned left']] as const;
type Rotation = (typeof ROTATIONS)[number][0];
type Pick = { mode: string; rotation: Rotation };

export function DisplayCard() {
  const { token, mock, canDecide } = useSignedIn();
  // Demo mode has no box screen; a person who is known not to be an owner never sees a setting that would be refused.
  if (mock || canDecide === 'no') return null;
  return <LiveDisplay token={token} />;
}

function LiveDisplay({ token }: { token: string }) {
  const client = useGateway(token);
  const state = usePoll(() => viaSdk(() => client.display.get()), 30_000);
  if (state.error?.status === 403 && state.data === undefined) return null;
  return (
    <Card as="section" title="Display">
      <Load res={state} what="Reading the screen settings">
        {(view) => <DisplayForm view={view} save={async (change) => { await viaSdk(() => client.display.set(change)); await state.reload(); }}
          lockNow={async () => viaSdk(() => client.call<{ locked_sessions: number; lock_screen: boolean }>({ method: 'POST', path: '/v1/auth/screen/lock', body: {} }))} />}
      </Load>
    </Card>
  );
}

function DisplayForm({ view, save, lockNow }: { view: DisplayView; save: (change: DisplayChange) => Promise<void>;
  lockNow: () => Promise<{ locked_sessions: number; lock_screen: boolean }> }) {
  const run = useRun();
  const [busy, setBusy] = useState(false);
  const [locked, setLocked] = useState<string>();
  const [blank, setBlank] = useState(view.blank_after_minutes);
  const [lockAfter, setLockAfter] = useState(view.lock_after_minutes);
  const lockOptions = LOCK.includes(lockAfter) ? LOCK : [...LOCK, lockAfter].sort((a, b) => a - b);
  const [level, setLevel] = useState<number | null>(view.brightness_percent);
  // A saved monitor named by its port (set from the CLI) is shown under the monitor's id once that monitor is connected.
  const [picks, setPicks] = useState<Record<string, Pick>>(() =>
    Object.fromEntries(view.outputs.map((o) => [view.monitors.find((m) => m.connector === o.output)?.id ?? o.output, { mode: o.mode ?? '', rotation: (o.rotation ?? 'normal') as Rotation }])),
  );
  // A choice saved by port (from the CLI) is shown under the monitor's id once that monitor is connected.
  const [mainScreen, setMainScreen] = useState<string>(() =>
    view.monitors.find((m) => m.connector === view.main_screen)?.id ?? view.main_screen ?? '');
  const mainGone = mainScreen !== '' && !view.monitors.some((m) => m.id === mainScreen);
  const showing = view.monitors.find((m) => m.connector === view.main_now);
  const set = (id: string, patch: Partial<Pick>) => setPicks((p) => ({ ...p, [id]: { mode: '', rotation: 'normal', ...p[id], ...patch } }));
  const blankOptions = BLANK.includes(blank) ? BLANK : [...BLANK, blank].sort((a, b) => a - b);
  async function submit() {
    setBusy(true);
    // Every remembered monitor stays remembered, connected or not; a monitor left at its defaults is not saved.
    const outputs = Object.entries(picks)
      .filter(([, p]) => p.mode !== '' || p.rotation !== 'normal')
      .map(([output, p]) => ({ output, mode: p.mode || null, rotation: p.rotation }));
    await run(() => save({ blank_after_minutes: blank, lock_after_minutes: lockAfter, brightness_percent: level, outputs,
      main_screen: mainScreen || null }), 'Could not save the display settings');
    setBusy(false);
  }
  async function lock() {
    setBusy(true);
    await run(async () => {
      const r = await lockNow();
      setLocked(r.lock_screen ? `The box's screen is locked (${r.locked_sessions} signed-in session${r.locked_sessions === 1 ? '' : 's'}). It opens with an owner's password, or the password of the person signed in there.`
        : 'Nobody has a password on this box yet, so the screen stays open: nobody could unlock it.');
    }, 'Could not lock the screen');
    setBusy(false);
  }
  return (
    <>
      <p>
        <label>
          Lock the screen after{' '}
          <select value={lockAfter} onChange={(e) => setLockAfter(Number(e.target.value))}>
            {lockOptions.map((m) => <option key={m} value={m}>{m === 0 ? 'Never' : `${m} minutes without use`}</option>)}
          </select>
        </label>{' '}
        Whatever is signed in on the screen then waits for a password: an owner&apos;s, or that of the person signed in there.
      </p>
      <p>
        <Button disabled={busy} onClick={() => void lock()}>Lock the box&apos;s screen now</Button>{' '}
        {locked && <span role="status">{locked}</span>}
      </p>
      <p>
        <label>
          Turn the screen off after{' '}
          <select value={blank} onChange={(e) => setBlank(Number(e.target.value))}>
            {blankOptions.map((m) => <option key={m} value={m}>{m === 0 ? 'Never' : `${m} minutes without use`}</option>)}
          </select>
        </label>{' '}
        The first key or touch wakes it.
      </p>
      <p>
        <label>
          <input type="checkbox" checked={level !== null} onChange={(e) => setLevel(e.target.checked ? 80 : null)} /> Set the brightness
        </label>{' '}
        {level !== null && (
          <label>
            <input type="range" min={5} max={100} value={level} aria-label="Brightness" onChange={(e) => setLevel(Number(e.target.value))} /> {level}%
          </label>
        )}
      </p>
      {view.monitors_known && view.monitors.length > 0 && (
        <p>
          <label>
            Main screen{' '}
            <select value={mainScreen} onChange={(e) => setMainScreen(e.target.value)}>
              <option value="">Automatic</option>
              {view.monitors.map((m) => <option key={m.id} value={m.id}>{m.name ?? m.id} on {m.connector}</option>)}
              {mainGone && <option value={mainScreen}>{mainScreen} (not connected now)</option>}
            </select>
          </label>{' '}
          The dashboard, its setup code and sign-in open here, full screen. Automatic uses an external monitor while a
          laptop&apos;s lid is closed, otherwise the built-in screen.
          {showing && <> Showing now on <strong>{showing.name ?? showing.id}</strong> ({showing.connector}).</>}
        </p>
      )}
      {!view.monitors_known && <p className="om-note">The screen has not reported its monitors yet, so sizes cannot be offered. Blanking and brightness still save.</p>}
      {view.monitors_known && view.monitors.length === 0 && <p className="om-note">No monitor is connected to this box.</p>}
      {view.monitors.map((m) => {
        const p = picks[m.id] ?? { mode: '', rotation: 'normal' as Rotation };
        return (
          <fieldset key={m.id}>
            <legend>{m.name ?? m.id} on {m.connector}</legend>
            <label>
              Size{' '}
              <select value={p.mode} onChange={(e) => set(m.id, { mode: e.target.value })}>
                <option value="">Its own preferred size</option>
                {m.modes.map((x) => <option key={x.mode} value={x.mode}>{x.mode}{x.preferred ? ' (preferred)' : ''}</option>)}
              </select>
            </label>{' '}
            <label>
              Turn{' '}
              <select value={p.rotation} onChange={(e) => set(m.id, { rotation: e.target.value as Rotation })}>
                {ROTATIONS.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
              </select>
            </label>
          </fieldset>
        );
      })}
      <Button disabled={busy} onClick={() => void submit()}>Save display settings</Button>
      <p className="om-hint">
        The screen picks the change up within a few seconds. The monitor is remembered by its make, model and serial. On the box the same settings are <code>onemind system display</code>.
      </p>
    </>
  );
}
