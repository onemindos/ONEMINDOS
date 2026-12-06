// SPDX-License-Identifier: Apache-2.0
// Rolling back one app (core appstore/releases.py): the release running now, the one a rollback returns to,
// and whether its data from before the update can come back. "Roll back" files app.rollback through the
// same review dialog as every app request: the plan is shown, then the request waits for the owner.
import { useState } from 'react';
import { Button } from '@onemind/ui';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { useShell } from '../shell/Shell';

const when = (iso?: string | null) => (iso ? new Date(iso).toLocaleString() : 'unknown');

export function AppRollback({ appId, disabled }: { appId: string; disabled: boolean }) {
  const { api } = useSignedIn();
  const shell = useShell();
  const [withData, setWithData] = useState(false);
  const rel = usePoll(async () => {
    if (!api.appReleases) throw new Error('Releases cannot be read by this gateway client.');
    return api.appReleases(appId);
  }, 0);
  const v = rel.data;
  const running = v?.releases.find((r) => r.current);
  const to = v?.rollback_to;
  return <section aria-label="Roll back">
    <h2>Roll back</h2>
    {rel.error ? <p role="alert">{rel.error.message}</p> : rel.loading || !v ? <p role="status">Loading releases…</p> : <>
      <p>{running ? `Running version ${running.version ?? '?'} (kept ${when(running.recorded_at)}).` : 'The version running now was installed before OneMind kept releases.'}</p>
      {v.can_roll_back && to ? <>
        <p>A rollback returns this app to version {to.version ?? '?'}: its earlier manifest, images and settings. The OS and other apps are not touched.</p>
        <label>
          <input type="checkbox" checked={withData} disabled={!v.data_rollback.available} onChange={(e) => setWithData(e.target.checked)} />
          {' '}Also restore its data from just before the update{to.data_snapshot?.taken_at ? ` (${when(to.data_snapshot.taken_at)})` : ''}
        </label>
        <p className="om-hint">{v.data_rollback.available
          ? 'The data it has now is kept as a snapshot, so nothing is lost. Choose this if the newer version changed the data in a way the older one cannot read.'
          : `Data rollback is not available: ${v.data_rollback.reason ?? 'no snapshot was kept'}. The data stays as it is.`}</p>
        <Button disabled={disabled} onClick={() => void shell.requestApp('app.rollback', appId, withData ? { restore_data: true } : {}).then(() => rel.reload())}>
          Roll back to {to.version ?? 'the previous version'}…
        </Button>
      </> : <p>Nothing to roll back to: {v.reason}</p>}
      <p className="om-hint">After an update, if the app stays unhealthy for {v.auto_rollback.unhealthy_minutes} minutes: {
        v.auto_rollback.mode === 'off' ? 'nothing happens.' : v.auto_rollback.mode === 'rollback'
          ? 'the box asks to roll it back (your own rules decide whether that waits for you).'
          : 'you get an alert with a Roll back button.'} Change this in the app update policy.</p>
    </>}
  </section>;
}
