// SPDX-License-Identifier: Apache-2.0
// The automation kill switch (POST /v1/automation/pause and /resume): an owner stops every rule from firing at once, with
// an optional reason everyone can read, and later resumes them. Pausing keeps the rules; nothing is deleted.
import { useState } from 'react';
import type { OneMind, components } from '@onemind/sdk';
import { Button } from '@onemind/ui';
import { sessionLapsed, viaSdk } from '../../lib/gateway';
import { keyErrorText } from '../../lib/keyErrors';
import { useSignedIn } from '../../session';

export function PauseControls({ sdk, paused, reload }: { sdk: OneMind; paused: boolean; reload(): Promise<unknown> }) {
  const { signOut } = useSignedIn();
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const go = async () => {
    setBusy(true); setError('');
    try {
      const body: components['schemas']['PauseBody'] = paused || !reason.trim() ? {} : { reason: reason.trim() };
      await viaSdk(() => sdk.call<unknown>({ method: 'POST', path: paused ? '/v1/automation/resume' : '/v1/automation/pause', body }));
      setReason('');
      await reload();
    } catch (e) {
      if (sessionLapsed(e)) signOut(); else setError(`Automation was not ${paused ? 'resumed' : 'paused'}: ${keyErrorText(e)}`);
    } finally { setBusy(false); }
  };
  return <div className="dash-stack">
    {!paused && <label>Reason (optional) <input value={reason} maxLength={500} disabled={busy} onChange={(e) => setReason(e.target.value)} /></label>}
    <div className="dash-actions">
      <Button variant={paused ? 'primary' : 'danger'} busy={busy} onClick={() => void go()}>{paused ? 'Resume automation' : 'Pause all automation'}</Button>
    </div>
    {error && <p role="alert" className="om-note om-tone-bad">{error}</p>}
  </div>;
}
