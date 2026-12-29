// SPDX-License-Identifier: Apache-2.0
// Stop > Physical actions: the motion lockout (GET and PUT /v1/physical/lockout) and what every joined machine has
// been told (GET /v1/fabric/policy: the stop and revoke snapshot each machine keeps and enforces on its own, also
// while cut off from the hub). While the lockout is on, anything that would move something in the real world is
// refused. Locking is for anyone who may stop; unlocking is for an owner and may ask for a proven key.
import { useState } from 'react';
import type { components } from '@onemind/sdk';
import { Button, Card, StatusPill } from '@onemind/ui';
import { sessionLapsed, useGateway, viaSdk } from '../lib/gateway';
import { keyErrorText } from '../lib/keyErrors';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { Load } from './parts';

type Lockout = components['schemas']['MotionLockoutState'];
type Policy = components['schemas']['FabricPolicy'];

export function StopMotion() {
  const { token, signOut, mock } = useSignedIn();
  const sdk = useGateway(token);
  const lockout = usePoll(() => viaSdk(() => sdk.call<Lockout>({ method: 'GET', path: '/v1/physical/lockout' })), 30_000);
  const policy = usePoll(() => viaSdk(() => sdk.call<Policy>({ method: 'GET', path: '/v1/fabric/policy' })), 30_000);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ tone: 'ok' | 'bad'; text: string }>();
  if (mock) return null;
  const change = async (locked: boolean) => {
    setBusy(true); setNote(undefined);
    try {
      await viaSdk(() => sdk.call<Lockout>({ method: 'PUT', path: '/v1/physical/lockout', body: { locked, ...(reason.trim() ? { reason: reason.trim() } : {}) } satisfies components['schemas']['MotionLockoutChange'] }));
      setReason('');
      setNote({ tone: 'ok', text: locked ? 'Physical actions are locked out.' : 'Physical actions are allowed again.' });
      void lockout.reload(); void policy.reload();
    } catch (e) {
      if (sessionLapsed(e)) signOut(); else setNote({ tone: 'bad', text: `The lockout was not changed: ${keyErrorText(e)}` });
    } finally { setBusy(false); }
  };
  return <>
    <Card title="Things that move" subtitle="The motion lockout refuses anything that would move something in the real world, for every person and agent.">
      <Load res={lockout} what="Reading the motion lockout">{(s) => <>
        <p><StatusPill tone={s.locked ? 'bad' : 'ok'} label={s.locked ? 'Locked out' : 'Allowed'} />
          {s.locked && s.reason ? ` Reason: ${s.reason}` : ''}{s.changed_at ? ` Changed ${s.changed_at}.` : ''}</p>
        <label>Reason (optional) <input value={reason} maxLength={500} disabled={busy} onChange={(e) => setReason(e.target.value)} /></label>
        <div className="dash-actions">
          {s.locked
            ? <Button variant="secondary" disabled={busy} onClick={() => void change(false)}>Allow physical actions again</Button>
            : <Button variant="danger" disabled={busy} onClick={() => void change(true)}>Lock everything that moves</Button>}
        </div>
      </>}</Load>
      {note && <p role="status" className={`om-note om-tone-${note.tone}`}>{note.text}</p>}
    </Card>
    <Card title="What your machines have been told" subtitle="Every machine keeps a signed copy of the stop switches and revoked keys and obeys it on its own, even without the hub.">
      <Load res={policy} what="Reading the machines' policy">{(p) => <>
        {p.error ? <p className="om-note om-tone-warn" role="status">The latest copy could not be made: {p.error}</p> : null}
        <dl className="om-facts">
          <div><dt>Motion lockout</dt><dd>{p.stop.motion_lockout ? 'On' : 'Off'}</dd></div>
          <div><dt>AI agents stopped</dt><dd>{p.stop.agents ? 'Yes' : 'No'}</dd></div>
          <div><dt>Revoked job keys</dt><dd>{p.revoked_kids.length}</dd></div>
          <div><dt>Machines holding the newest copy</dt><dd>{Object.keys(p.published).length === 0 ? 'None yet' : Object.keys(p.published).length}</dd></div>
        </dl>
      </>}</Load>
    </Card>
  </>;
}
