// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { Button, Card, PageHeader } from '@onemind/ui';
import type { DisplayView } from '@onemind/sdk';
import { useGateway, viaSdk } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { idleOptions, inKiosk, saveIdleLock, useIdleLockPreference, type IdleMinutes } from '../shell/lock/state';
import { saveDisplaySettings } from './displaySettings';
import { Load, useRun } from './parts';

const BLANK = [0, 5, 10, 15, 30, 60, 120];
const LOCK = [0, 2, 5, 10, 15, 30, 60];

function BrowserLock({ person, owner }: { person: string; owner: boolean }) {
  const idle = useIdleLockPreference(person, owner);
  const [saveError, setSaveError] = useState(false);
  return (
    <Card as="section" title="This browser">
      <p>
        <label htmlFor="idle-lock">Lock this browser after</label>{' '}
        <select id="idle-lock" value={idle}
          onChange={(event) => setSaveError(!saveIdleLock(person, Number(event.target.value) as IdleMinutes))}>
          {idleOptions.filter((minutes) => minutes || !inKiosk()).map((minutes) =>
            <option key={minutes} value={minutes}>{minutes ? `${minutes} minutes` : 'Off'}</option>)}
        </select>
      </p>
      {saveError && <p role="alert">Could not save the lock preference in this browser.</p>}
    </Card>
  );
}

function Timeout({ label, choices, value, change }: {
  label: string; choices: number[]; value: number; change: (value: number) => void;
}) {
  const values = choices.includes(value) ? choices : [...choices, value].sort((a, b) => a - b);
  return <p><label>{label}{' '}<select value={value} onChange={(event) => change(Number(event.target.value))}>
    {values.map((minutes) => <option key={minutes} value={minutes}>{minutes ? `${minutes} minutes without use` : 'Never'}</option>)}
  </select></label></p>;
}

function DeviceLockForm({ view, save, lockNow }: {
  view: DisplayView;
  save: (lock: number, blank: number) => Promise<void>;
  lockNow: () => Promise<{ locked_sessions: number; lock_screen: boolean }>;
}) {
  const run = useRun();
  const [lock, setLock] = useState(view.lock_after_minutes);
  const [blank, setBlank] = useState(view.blank_after_minutes);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<string>();
  async function submit() {
    setBusy(true);
    await run(() => save(lock, blank), 'Could not save the lock screen settings');
    setBusy(false);
  }
  async function lockScreen() {
    setBusy(true);
    setStatus(undefined);
    await run(async () => {
      const result = await lockNow();
      setStatus(result.lock_screen
        ? `The box's screen is locked (${result.locked_sessions} signed-in session${result.locked_sessions === 1 ? '' : 's'}).`
        : 'Nobody has a password on this box yet, so the screen stays open.');
    }, 'Could not lock the screen');
    setBusy(false);
  }
  return <>
    <Timeout label="Lock the screen after" choices={LOCK} value={lock} change={setLock} />
    <Timeout label="Turn the screen off after" choices={BLANK} value={blank} change={setBlank} />
    <Button disabled={busy} onClick={() => void submit()}>Save lock screen settings</Button>{' '}
    <Button disabled={busy} onClick={() => void lockScreen()}>Lock the box&apos;s screen now</Button>
    {status && <p role="status">{status}</p>}
  </>;
}

function DeviceLock({ token }: { token: string }) {
  const client = useGateway(token);
  const state = usePoll(() => viaSdk(() => client.display.get()), 30_000);
  // A fresh refusal removes the controls even if this page has an older successful read.
  if (state.error?.status === 403) return <DeviceLockUnavailable reason="Only the owner can change the box's screen." />;
  return (
    <Card as="section" title="The box’s own screen">
      <Load res={state} what="Reading the lock screen settings">
        {(view) => <DeviceLockForm view={view} save={async (lock, blank) => {
          await saveDisplaySettings(client, { lock_after_minutes: lock, blank_after_minutes: blank });
          await state.reload();
        }} lockNow={() => viaSdk(() => client.call<{ locked_sessions: number; lock_screen: boolean }>({
          method: 'POST', path: '/v1/auth/screen/lock', body: {},
        }))} />}
      </Load>
    </Card>
  );
}

function DeviceLockUnavailable({ reason }: { reason: string }) {
  return <Card as="section" title="The box’s own screen">
    <p>{reason}</p>
    <fieldset disabled>
      <p><label>Lock the screen after{' '}<select disabled><option>Unavailable</option></select></label></p>
      <p><label>Turn the screen off after{' '}<select disabled><option>Unavailable</option></select></label></p>
      <Button disabled>Lock the box&apos;s screen now</Button>
    </fieldset>
  </Card>;
}

export function SettingsLockScreen() {
  const { account, principal, token, mock } = useSignedIn();
  const identity = account ?? principal;
  const person = identity?.kind === 'person' ? identity : undefined;
  const owner = person?.role === 'owner';
  return <>
    <PageHeader title="Lock screen" lede="Your password opens the screen after it locks. Staying signed in still requires unlocking the screen." />
    {person && <BrowserLock key={person.id} person={person.id} owner={owner} />}
    {owner && !mock ? <DeviceLock token={token} /> :
      <DeviceLockUnavailable reason={mock ? 'A demo has no box screen.' : 'Only the owner can change the box’s screen.'} />}
    <p>The box lock screen shows the OneMind mark, date and local time.</p>
  </>;
}
