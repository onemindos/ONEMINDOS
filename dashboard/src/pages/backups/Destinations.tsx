// SPDX-License-Identifier: Apache-2.0
// Add a backup destination (usb, box, rest, s3) as an approval request: POST /v1/backups/destinations.
// Credentials are write-only: held in memory, sent once, cleared on success, never stored or shown again.
import { useState } from 'react';
import { Link } from 'react-router';
import type { OneMind } from '@onemind/sdk';
import { Button, Dialog, StatusPill } from '@onemind/ui';
import { href } from '../../shell/routes';
import { TextField } from '../parts';
import { CopyRequest } from './Copies';
import { stateWord, text, useFiling, when } from './shared';

const KINDS = [
  { id: 'usb', label: 'USB disk', hint: 'A disk plugged into this box, found by its filesystem UUID.' },
  { id: 'box', label: 'Another OneMind box', hint: 'Append-only: this box can add backups but not erase them.' },
  { id: 'rest', label: 'Restic REST server', hint: 'Your own server speaking the restic REST protocol, over https.' },
  { id: 's3', label: 'S3 off-site bucket', hint: 'Off-site copy in an S3-compatible bucket, over https.' },
] as const;
type Kind = (typeof KINDS)[number]['id'];
const FIELDS: Record<Kind, { cfg: [string, string][]; cred: [string, string][] }> = {
  usb: { cfg: [['usb_uuid', 'Disk filesystem UUID']], cred: [] },
  box: { cfg: [['url', 'Address (https://…)'], ['user', 'User name']], cred: [['password', 'Repository password']] },
  rest: { cfg: [['url', 'Address (https://…)'], ['user', 'User name']], cred: [['password', 'Repository password']] },
  s3: { cfg: [['endpoint', 'Endpoint (https://…)'], ['bucket', 'Bucket'], ['prefix', 'Folder in the bucket (optional)'], ['region', 'Region (optional)']],
    cred: [['access_key', 'Access key'], ['secret_key', 'Secret key']] },
};
const OPTIONAL = new Set(['prefix', 'region']);

export function DestinationForm({ sdk }: { sdk: OneMind }) {
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<Kind>('s3');
  const [label, setLabel] = useState('');
  const [primary, setPrimary] = useState(false);
  const [vals, setVals] = useState<Record<string, string>>({});
  const [receipt, setReceipt] = useState<{ id: string; state: string }>();
  const { file, busy, error } = useFiling(sdk);
  const f = FIELDS[kind];
  const all = [...f.cfg, ...f.cred];
  const missing = !label.trim() || all.some(([k]) => !OPTIONAL.has(k) && !(vals[k] ?? '').trim());
  const insecure = f.cfg.some(([k]) => ['url', 'endpoint'].includes(k) && !!vals[k] && !vals[k].startsWith('https://'));
  const close = () => { if (!busy) { setOpen(false); setVals({}); setLabel(''); setPrimary(false); } };
  const send = async () => {
    const config: Record<string, string> = {};
    for (const [k] of f.cfg) { const v = (vals[k] ?? '').trim(); if (v) config[k] = v; }
    const credentials: Record<string, string> = {};
    for (const [k] of f.cred) credentials[k] = vals[k] ?? '';
    const r = await file('/v1/backups/destinations', 'backup.destination.add', { kind, label: label.trim(), primary, config, ...(f.cred.length ? { credentials } : {}) });
    if (r) { setReceipt({ id: r.id, state: r.state }); setVals({}); setLabel(''); setPrimary(false); setOpen(false); }
  };
  return <>
    <Button variant="secondary" onClick={() => { setReceipt(undefined); setOpen(true); }}>Add destination</Button>
    {receipt && <p role="status">Request {receipt.id}: {receipt.state}. Nothing was added yet. <Link to={href.approval(receipt.id)}>Open request in Approvals</Link></p>}
    <Dialog role="alertdialog" open={open} onClose={close} title="Add a backup destination"
      description="This files a request. The destination is added only when the owner approves it."
      actions={<><Button variant="secondary" disabled={busy} onClick={close}>Cancel</Button><Button disabled={busy || missing || insecure} onClick={() => void send()}>{busy ? 'Sending request…' : error ? 'Retry same request' : 'File request'}</Button></>}>
      <label htmlFor="dest-kind">Where backups go</label>
      <select id="dest-kind" value={kind} onChange={(e) => { setKind(e.target.value as Kind); setVals({}); }}>
        {KINDS.map((k) => <option key={k.id} value={k.id}>{k.label}</option>)}
      </select>
      <p className="om-hint">{KINDS.find((k) => k.id === kind)?.hint}</p>
      <TextField id="dest-label" label="Name" value={label} onChange={setLabel} />
      {all.map(([k, name]) => <TextField key={`${kind}-${k}`} id={`dest-${k}`} label={name} value={vals[k] ?? ''} onChange={(v) => setVals({ ...vals, [k]: v })}
        type={f.cred.some(([c]) => c === k) ? 'password' : 'text'} autoComplete="off" />)}
      <label><input type="checkbox" checked={primary} onChange={(e) => setPrimary(e.target.checked)} /> Make this the primary destination</label>
      {insecure && <p role="alert">The address must start with https://.</p>}
      <p className="om-hint">Keys and passwords are sent once, held by the box only after approval, and never shown again.</p>
      {error && <p role="alert">{error}</p>}
    </Dialog>
  </>;
}

export interface DestinationRow { id: string; label: string; kind: string; primary: boolean; appendOnly: boolean }
const KIND_WORD: Record<string, string> = { usb: 'USB disk', box: 'Another OneMind box', rest: 'Restic REST server', s3: 'S3 off-site bucket' };

/**
 * One backup destination with its own status: the result of its last run, the last time a backup there worked and when
 * the next one is due (the schedule is the box's, one for every destination). An owner can remove it or ask for an
 * independent copy; removing files an approval request (DELETE /v1/backups/destinations/{id}) and never deletes
 * backups already stored there.
 */
export function DestinationItem({ sdk, owner, dest, status, lastSuccess, lastRun, nextRun, onOpenRun, onFiled }: {
  sdk: OneMind; owner: boolean; dest: DestinationRow; status: unknown; lastSuccess: unknown; lastRun: Record<string, unknown> | undefined; nextRun: unknown; onOpenRun: (id: string) => void; onFiled: () => void;
}) {
  const [ask, setAsk] = useState(false);
  const [receipt, setReceipt] = useState<string>();
  const { file, busy, error } = useFiling(sdk);
  const w = stateWord(status);
  const run = lastRun ? stateWord(lastRun.state) : undefined;
  const remove = async () => {
    const r = await file(`/v1/backups/destinations/${encodeURIComponent(dest.id)}`, 'backup.destination.remove', {}, 'DELETE');
    if (r) { setReceipt(r.id); setAsk(false); onFiled(); }
  };
  return <li>
    <strong>{dest.label}</strong> — {KIND_WORD[dest.kind] ?? dest.kind}{dest.primary ? ' · primary' : ''}{dest.appendOnly ? ' · append-only' : ''}{' '}
    <StatusPill tone={w.tone} label={w.word} />
    <dl className="om-facts">
      <div><dt>Last backup that worked</dt><dd>{when(lastSuccess, 'None yet')}</dd></div>
      <div><dt>Last run</dt><dd>{lastRun && run ? <>{run.word}{typeof lastRun.finished_at === 'string' ? `, ${when(lastRun.finished_at)}` : ''}{typeof lastRun.error === 'string' && lastRun.error ? `: ${lastRun.error}` : ''}{typeof lastRun.id === 'string' && <> <Button size="sm" variant="ghost" onClick={() => onOpenRun(lastRun.id as string)} aria-label={`Details of the last run on ${dest.label}`}>Details</Button></>}</> : 'No run on this destination yet'}</dd></div>
      <div><dt>Next run</dt><dd>{text(nextRun, '') ? when(nextRun) : 'Not scheduled'}</dd></div>
    </dl>
    {owner && <p>
      <CopyRequest sdk={sdk} destination={{ id: dest.id, label: dest.label }} />{' '}
      <Button size="sm" variant="secondary" onClick={() => setAsk(true)} aria-label={`Remove ${dest.label}`}>Remove…</Button>
    </p>}
    {receipt && <p role="status">Request to remove {dest.label} filed; it stays until an owner approves it. <Link to={href.approval(receipt)}>Open it in Approvals</Link></p>}
    <Dialog role="alertdialog" open={ask} onClose={() => { if (!busy) setAsk(false); }} title={`Remove ${dest.label}?`}
      description="This files a request. The destination is taken off the list only when an owner approves it."
      actions={<><Button variant="secondary" disabled={busy} onClick={() => setAsk(false)}>Keep it</Button><Button disabled={busy} onClick={() => void remove()}>{busy ? 'Sending request…' : error ? 'Retry same request' : 'File removal request'}</Button></>}>
      <p>New backups stop going there. Backups already stored there are left untouched: removing a destination never deletes them.</p>
      {dest.primary && <p className="om-note om-tone-warn">This is the primary destination.</p>}
      {error && <p role="alert">{error}</p>}
    </Dialog>
  </li>;
}
