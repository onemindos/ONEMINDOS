// SPDX-License-Identifier: Apache-2.0
// An independent copy of the whole box (POST /v1/backups/copies): the owner asks, with the recovery key from the kit,
// for the latest whole-box backup on one destination to be published as a copy another box can recover from. It only
// FILES a request (an owner approves it in Approvals, within the hour); nothing is copied here. The recovery key is
// write-only: held in this form's memory, sent once, cleared on success, never put in a URL, storage or log. The CLI
// twin is `onemind backup copy start`.
import { useRef, useState } from 'react';
import { Link } from 'react-router';
import { OneMindError, uuid4, type OneMind } from '@onemind/sdk';
import { Button, Dialog } from '@onemind/ui';
import { href } from '../../shell/routes';
import { TextField } from '../parts';
import { object } from './shared';

const KEY = /^(?:[A-Z2-7]{4}-){12}[A-Z2-7]{4}$/;

export function CopyRequest({ sdk, destination }: { sdk: OneMind; destination: { id: string; label: string } }) {
  const [open, setOpen] = useState(false);
  const [key, setKey] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [filed, setFiled] = useState<string>();
  const attempt = useRef<{ sig: string; key: string } | undefined>(undefined);
  const valid = KEY.test(key.trim().toUpperCase());
  const close = () => { if (!busy) { setOpen(false); setKey(''); setError(''); } };
  const send = async () => {
    if (busy || !valid) return;
    setBusy(true); setError('');
    const body = { destination_id: destination.id, recovery_key: key.trim().toUpperCase(), ...(reason.trim() ? { reason: reason.trim() } : {}) };
    const sig = JSON.stringify(body);
    if (attempt.current?.sig !== sig) attempt.current = { sig, key: uuid4() };
    try {
      const r = object(await sdk.call<unknown>({ method: 'POST', path: '/v1/backups/copies', body, retry: true, headers: { 'Idempotency-Key': attempt.current.key } }));
      if (typeof r.id !== 'string' || !r.id) throw new Error('The hub returned an incomplete reply');
      setFiled(r.id); setKey(''); setReason(''); setOpen(false); attempt.current = undefined;
    } catch (e) {
      setError(e instanceof OneMindError
        ? e.status === 403 ? 'Only an owner can ask for a copy.' : e.status === 409 ? `The box refused it: ${e.message}.` : e.message
        : `${e instanceof Error ? e.message : String(e)}. Try again; the request may already have been filed.`);
    } finally { setBusy(false); }
  };
  return <>
    <Button size="sm" variant="secondary" onClick={() => { setFiled(undefined); setOpen(true); }} aria-label={`Ask for an independent copy on ${destination.label}`}>Independent copy…</Button>
    {filed && <p role="status">Request filed for {destination.label}; nothing is copied until an owner approves it, and the request lapses after an hour. <Link to={href.approval(filed)}>Open it in Approvals</Link></p>}
    <Dialog role="alertdialog" open={open} onClose={close} title={`Independent copy on ${destination.label}`}
      description="Publishes the latest whole-box backup here as a copy that a new box can recover from, even if this box is lost."
      actions={<><Button variant="secondary" disabled={busy} onClick={close}>Cancel</Button><Button disabled={busy || !valid} onClick={() => void send()}>{busy ? 'Sending request…' : error ? 'Try again' : 'File request'}</Button></>}>
      <TextField id="copy-key" label="Recovery key (from your kit)" type="password" autoComplete="off" value={key} onChange={setKey} />
      {key.trim() !== '' && !valid && <p className="om-hint">The key is 13 groups of 4 letters and digits, like ABCD-EFGH-…</p>}
      <TextField id="copy-reason" label="Why (shown to the owner, optional)" value={reason} onChange={setReason} />
      <p className="om-hint">The key is sent once to check it against your kit, and is never stored or shown again. This only files a request: an owner approves it in Approvals.</p>
      {error && <p role="alert">{error}</p>}
    </Dialog>
  </>;
}

/**
 * On a fresh box: find the newest whole-box copy on a destination and check it against the kit (POST
 * /v1/onboarding/restore/copy). Read only: it changes nothing on this box, and the gateway refuses it once the box is
 * set up. The recovery key is write-only, as above. The CLI twin is `onemind backup copy discover`.
 */
export function FindCopy({ sdk, destinations }: { sdk: OneMind; destinations: { id: string; label: string }[] }) {
  const [dest, setDest] = useState('');
  const [box, setBox] = useState('');
  const [fp, setFp] = useState('');
  const [key, setKey] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [found, setFound] = useState<{ candidate: Record<string, unknown> | undefined; rejected: number }>();
  const destination = dest || destinations[0]?.id || '';
  const ready = !!destination && !!box.trim() && /^[a-f0-9]{64}$/.test(fp.trim().toLowerCase()) && KEY.test(key.trim().toUpperCase());
  const look = async () => {
    setBusy(true); setError(''); setFound(undefined);
    try {
      const r = object(await sdk.call<unknown>({ method: 'POST', path: '/v1/onboarding/restore/copy', body: { destination_id: destination, box_id: box.trim(), root_fingerprint: fp.trim().toLowerCase(), recovery_key: key.trim().toUpperCase() } }));
      setFound({ candidate: r.candidate && typeof r.candidate === 'object' ? object(r.candidate) : undefined, rejected: typeof r.rejected_candidates === 'number' ? r.rejected_candidates : 0 });
      setKey('');
    } catch (e) {
      setError(e instanceof OneMindError
        ? e.status === 403 ? 'Only an owner can look for a copy.' : e.status === 409 ? 'This box is already set up, so it does not look for copies. Use "Restore an app from another box’s backup" instead.' : e.status === 404 ? 'No copy of that box was found on that destination.' : e.message
        : e instanceof Error ? e.message : String(e));
    } finally { setBusy(false); }
  };
  if (destinations.length === 0) return null;
  const c = found?.candidate;
  return <section aria-label="Find a whole-box copy">
    <p>On a brand-new box, look for the newest independent copy of your old box on a destination and check that it matches your kit. This only looks; nothing on this box changes.</p>
    <form onSubmit={(e) => { e.preventDefault(); if (ready && !busy) void look(); }} aria-label="Find a copy">
      <label htmlFor="fc-dest">Where the copy is</label>
      <select id="fc-dest" value={destination} onChange={(e) => setDest(e.target.value)}>{destinations.map((d) => <option key={d.id} value={d.id}>Copy on {d.label}</option>)}</select>
      <TextField id="fc-box" label="Old box ID" value={box} onChange={setBox} />
      <TextField id="fc-fp" label="Old box fingerprint (from the kit)" value={fp} onChange={setFp} />
      <TextField id="fc-key" label="Recovery key (from the kit)" type="password" autoComplete="off" value={key} onChange={setKey} />
      <Button type="submit" disabled={!ready || busy}>{busy ? 'Looking…' : 'Look for the copy'}</Button>
    </form>
    {error && <p role="alert" className="om-note om-tone-bad">{error}</p>}
    {found && (c
      ? <p role="status">Found a copy that matches your kit: made {typeof c.created_at === 'string' ? new Date(c.created_at).toLocaleString() : 'at an unknown time'}, backed up {typeof c.backed_up_at === 'string' ? new Date(c.backed_up_at).toLocaleString() : 'at an unknown time'}.{found.rejected > 0 ? ` ${found.rejected} other copy(ies) did not check out and were skipped.` : ''}</p>
      : <p role="status">No copy on that destination checks out against your kit.{found.rejected > 0 ? ` ${found.rejected} were skipped because they did not match.` : ''}</p>)}
  </section>;
}
