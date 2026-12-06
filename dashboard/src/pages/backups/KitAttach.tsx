// SPDX-License-Identifier: Apache-2.0
// Attach the emergency kit to backup destinations added after it was printed (POST /v1/backups/kit/attach, design 25a):
// the owner types the printed key back (13 groups of 4 and the check group), and the box adds that key to each new
// destination, so a new destination needs no new kit. The key is write-only: held in this form's memory, sent once,
// cleared at once, never put in a URL, storage or log. The CLI twin is `onemind recovery kit attach`.
import { useRef, useState } from 'react';
import { Link } from 'react-router';
import { OneMindError, uuid4, type OneMind } from '@onemind/sdk';
import { Button, Card, Dialog } from '@onemind/ui';
import { usePoll } from '../../lib/hooks';
import { href } from '../../shell/routes';
import { TextField } from '../parts';
import { object, read, strings } from './shared';

/** The printed key without dashes, spaces or case: 13 groups of 4 and the check group, 56 characters. */
export function splitKey(typed: string): { groups: string[]; check: string } | undefined {
  const t = typed.replace(/[\s-]/g, '').toUpperCase();
  if (!/^[A-Z2-7]{56}$/.test(t)) return undefined;
  return { groups: Array.from({ length: 13 }, (_, i) => t.slice(i * 4, i * 4 + 4)), check: t.slice(52) };
}

export function KitAttach({ sdk, destinations }: { sdk: OneMind; destinations: { id: string; label: string }[] }) {
  const kit = usePoll(async () => object(await read(sdk, '/v1/backups/kit')), 0);
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<{ action?: string; done: boolean }>();
  const attempt = useRef<string | undefined>(undefined);
  const uncovered = strings(kit.data?.uncovered_destinations);
  const parts = splitKey(typed);
  if (kit.data?.state === undefined || kit.data.state === 'missing') return null;
  if (uncovered.length === 0 && !result) return null;
  const label = (id: string) => destinations.find((d) => d.id === id)?.label ?? 'a new destination';
  const close = () => { if (!busy) { setOpen(false); setTyped(''); setError(''); } };
  const send = async () => {
    if (busy || !parts) return;
    setBusy(true); setError('');
    attempt.current ??= uuid4();
    try {
      const r = object(await sdk.call<unknown>({ method: 'POST', path: '/v1/backups/kit/attach', body: parts, retry: true, headers: { 'Idempotency-Key': attempt.current } }));
      const action = r.action && typeof r.action === 'object' ? object(r.action) : undefined;
      setResult({ ...(typeof action?.id === 'string' ? { action: action.id } : {}), done: !action || action.state === 'succeeded' });
      setTyped(''); setOpen(false); attempt.current = undefined; void kit.reload();
    } catch (e) {
      if (e instanceof OneMindError && e.status === 401 && e.reason === 'step_up_required') {
        // The request is filed; this session is not strong enough to approve it here, so it waits in Approvals.
        setResult({ done: false }); setTyped(''); setOpen(false); attempt.current = undefined;
      } else {
        if (e instanceof OneMindError && e.status === 409) attempt.current = undefined;
        setError(e instanceof OneMindError
          ? e.status === 403 ? 'Only the owner can attach the kit.'
            : e.status === 409 ? 'That is not the current kit of this box. Use the newest printed kit.'
              : e.status === 422 ? 'The last group does not match the others. Look at the printed key again.' : e.message
          : `${e instanceof Error ? e.message : String(e)}. Try again.`);
      }
    } finally { setBusy(false); }
  };
  return <Card as="section" title="Attach your kit to new destinations">
    {uncovered.length > 0 && <>
      <p>These destinations were added after your emergency kit was printed, so the kit's key does not open them yet: {uncovered.map(label).join(', ')}. Type the printed key back to cover them. No new kit is needed.</p>
      <Button onClick={() => { setResult(undefined); setOpen(true); }}>Attach the kit…</Button>
    </>}
    {result && <p role="status">{result.done
      ? 'The kit now covers every destination.'
      : <>Your request is filed and waits for your approval. <Link to={result.action ? href.approval(result.action) : '/approvals'}>Open it in Approvals</Link></>}</p>}
    <Dialog role="alertdialog" open={open} onClose={close} title="Attach your kit to the new destinations"
      description="Type the key printed on your emergency kit: 13 groups of 4 letters and digits, then the check group."
      actions={<><Button variant="secondary" disabled={busy} onClick={close}>Cancel</Button><Button disabled={busy || !parts} onClick={() => void send()}>{busy ? 'Attaching…' : error ? 'Try again' : 'Attach the kit'}</Button></>}>
      <TextField id="kit-attach-key" label="Printed key" type="password" autoComplete="off" value={typed} onChange={setTyped} />
      {typed.trim() !== '' && !parts && <p className="om-hint">The key is 14 groups of 4 letters and digits (A to Z, 2 to 7), the last one is the check group.</p>}
      <p className="om-hint">The key is sent once to check it against your kit and is never stored or shown again.</p>
      {error && <p role="alert">{error}</p>}
    </Dialog>
  </Card>;
}
