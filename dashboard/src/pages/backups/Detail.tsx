// SPDX-License-Identifier: Apache-2.0
// Detail views for the Backups page, each a read: one backup run (GET /v1/backups/runs/{id}), one restore point with its
// folders and files (GET /v1/backups/snapshots/{id}, /tree, /file; the folder list and the download are owner-only
// and audited by the gateway) and one restore (GET /v1/restores/{id}). Nothing here changes anything: a restore is
// still asked for from the Restore points card and decided in Approvals. Internal ids are never shown.
import { useState } from 'react';
import { Link } from 'react-router';
import type { OneMind } from '@onemind/sdk';
import { Button, Dialog, StatusPill } from '@onemind/ui';
import { usePoll } from '../../lib/hooks';
import { bearer } from '../../lib/browserSession';
import { gatewayFetch } from '../../lib/gateway';
import { href } from '../../shell/routes';
import { Load } from '../parts';
import { bytes, object, read, rows, stateWord, strings, text, when } from './shared';

/** Parts of a backup in words: `app:notes` is Notes' data, `system` is the box's own settings. */
export function unitName(unit: unknown): string {
  const u = text(unit, '');
  if (u === 'system') return 'The box itself (settings and system data)';
  if (u.startsWith('app:')) return `${u.slice(4)} (app data)`;
  return u || 'A backup part';
}

export function RunDetail({ sdk, id, onClose }: { sdk: OneMind; id: string; onClose: () => void }) {
  const run = usePoll(async () => object(await read(sdk, `/v1/backups/runs/${encodeURIComponent(id)}`)), 5_000);
  return <Dialog open onClose={onClose} title="Backup run" actions={<Button variant="secondary" onClick={onClose}>Close</Button>}>
    <Load res={run} what="Loading this backup run">{(r) => {
      const w = stateWord(r.state);
      const units = Array.isArray(r.units) ? r.units.filter((u): u is Record<string, unknown> => !!u && typeof u === 'object') : [];
      return <>
        <p><StatusPill tone={w.tone} label={w.word} /></p>
        <dl className="om-facts">
          <div><dt>Started</dt><dd>{when(r.started_at)}</dd></div>
          <div><dt>Finished</dt><dd>{when(r.finished_at, r.state === 'running' ? 'Still running' : 'Not reported')}</dd></div>
          <div><dt>Data added</dt><dd>{bytes(r.bytes_done)}</dd></div>
          {typeof r.reason === 'string' && r.reason && <div><dt>Why it ran</dt><dd>{r.reason}</dd></div>}
        </dl>
        {typeof r.error === 'string' && r.error && <p role="alert" className="om-note om-tone-bad">{r.error}</p>}
        {units.length > 0 && <><h3>What it saved</h3>
          <ul aria-label="Parts of this backup">{units.map((u, i) => <li key={i}>{unitName(u.unit)}{typeof u.state === 'string' ? ` · ${stateWord(u.state).word}` : ''}{typeof u.error === 'string' && u.error ? ` · ${u.error}` : ''}</li>)}</ul></>}
        {typeof r.action_id === 'string' && <p><Link to={href.approval(r.action_id)}>Open the request in Approvals</Link></p>}
      </>;
    }}</Load>
  </Dialog>;
}

interface Entry { name: string; path: string; type: string; size: number | undefined }
function entry(r: Record<string, unknown>): Entry {
  if (typeof r.path !== 'string' || !r.path) throw new Error('The hub returned an invalid folder entry.');
  return { name: text(r.name, r.path.split('/').pop() ?? r.path), path: r.path, type: text(r.type, 'file'), size: typeof r.size === 'number' ? r.size : undefined };
}
const parent = (p: string) => { const i = p.replace(/\/+$/, '').lastIndexOf('/'); return i <= 0 ? '/' : p.slice(0, i); };

/** One restore point: what it is, and (owner only) its folders and files, each file downloadable. */
export function SnapshotBrowser({ sdk, token, id, owner, onClose }: { sdk: OneMind; token: string; id: string; owner: boolean; onClose: () => void }) {
  const snap = usePoll(async () => object(await read(sdk, `/v1/backups/snapshots/${encodeURIComponent(id)}`)), 0);
  const [dir, setDir] = useState('/');
  const [failed, setFailed] = useState('');
  const download = async (e: Entry) => {
    setFailed('');
    try {
      const res = await gatewayFetch(`${window.location.origin}/v1/backups/snapshots/${encodeURIComponent(id)}/file?path=${encodeURIComponent(e.path)}`, { headers: bearer(token) });
      if (!res.ok) throw new Error(res.status === 403 ? 'Only an owner can download from a backup.' : `The box could not give out ${e.name} (${res.status}).`);
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement('a');
      a.href = url; a.download = e.name; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    } catch (err) { setFailed(err instanceof Error ? err.message : String(err)); }
  };
  return <Dialog open onClose={onClose} size="lg" title="Restore point" actions={<Button variant="secondary" onClick={onClose}>Close</Button>}>
    <Load res={snap} what="Loading this restore point">{(s) => <dl className="om-facts">
      <div><dt>Of</dt><dd>{typeof s.app_id === 'string' && s.app_id ? `${s.app_id} (app data)` : unitName(s.unit)}</dd></div>
      <div><dt>Taken</dt><dd>{when(s.taken_at)}</dd></div>
      {typeof s.reason === 'string' && s.reason && <div><dt>Why</dt><dd>{s.reason}</dd></div>}
      <div><dt>Checked</dt><dd>{s.verified_at ? `Restore-tested ${when(s.verified_at)}` : 'Not tested yet'}</dd></div>
      {strings(s.paths).length > 0 && <div><dt>Folders saved</dt><dd>{strings(s.paths).join(', ')}</dd></div>}
    </dl>}</Load>
    {!owner ? <p className="om-note">Only an owner can look inside a backup.</p> : <>
      <h3>Inside</h3>
      <p className="om-note">Looking inside and downloading a file are recorded in the activity log. Nothing here changes your files; to put data back, use Restore on the card.</p>
      <p>You are in <code>{dir}</code>{dir !== '/' && <> <Button size="sm" variant="ghost" onClick={() => setDir(parent(dir))}>Up one folder</Button></>}</p>
      {failed && <p role="alert" className="om-note om-tone-bad">{failed}</p>}
      <Folder key={dir} sdk={sdk} id={id} dir={dir} onOpen={setDir} onDownload={(e) => void download(e)} />
    </>}
  </Dialog>;
}

function Folder({ sdk, id, dir, onOpen, onDownload }: { sdk: OneMind; id: string; dir: string; onOpen: (path: string) => void; onDownload: (e: Entry) => void }) {
  const tree = usePoll(async () => rows(await read(sdk, `/v1/backups/snapshots/${encodeURIComponent(id)}/tree?path=${encodeURIComponent(dir)}`)).map(entry), 0);
  return <Load res={tree} what="Loading this folder">{(items) => items.length === 0 ? <p>This folder is empty.</p> : <ul aria-label="Folder contents">{items.map((e) => <li key={e.path}>
    {e.type === 'dir'
      ? <Button size="sm" variant="ghost" onClick={() => onOpen(e.path)} aria-label={`Open folder ${e.name}`}>{e.name}/</Button>
      : <>{e.name} · {bytes(e.size)}{' '}{e.type === 'file' && <Button size="sm" variant="secondary" onClick={() => onDownload(e)} aria-label={`Download ${e.name}`}>Download</Button>}</>}
  </li>)}</ul>}</Load>;
}

export function RestoreDetail({ sdk, id, onClose }: { sdk: OneMind; id: string; onClose: () => void }) {
  const res = usePoll(async () => object(await read(sdk, `/v1/restores/${encodeURIComponent(id)}`)), 5_000);
  return <Dialog open onClose={onClose} size="lg" title="Restore" actions={<Button variant="secondary" onClick={onClose}>Close</Button>}>
    <Load res={res} what="Loading this restore">{(r) => {
      const w = stateWord(r.state);
      const plan = r.plan && typeof r.plan === 'object' && !Array.isArray(r.plan) ? object(r.plan) : undefined;
      const steps = Array.isArray(r.steps) ? r.steps : [];
      const gate = r.health_gate && typeof r.health_gate === 'object' && !Array.isArray(r.health_gate) ? object(r.health_gate) : undefined;
      return <>
        <p><StatusPill tone={w.tone} label={w.word} /> {plan && <strong>{text(plan.summary, '')}</strong>}</p>
        <dl className="om-facts">
          <div><dt>Where it goes</dt><dd>{r.target === 'in_place' ? 'Back inside the app' : r.target === 'new_folder' ? 'A new folder in your Files' : text(r.target)}</dd></div>
          <div><dt>Asked</dt><dd>{when(r.created_at)}</dd></div>
          <div><dt>Started</dt><dd>{when(r.started_at, 'Not started yet')}</dd></div>
          <div><dt>Finished</dt><dd>{when(r.finished_at, 'Not finished')}</dd></div>
          {typeof r.pre_restore_snapshot_id === 'string' && <div><dt>Undo point</dt><dd>Today's data was saved first (<code>{r.pre_restore_snapshot_id.slice(0, 8)}</code>)</dd></div>}
        </dl>
        {typeof r.error === 'string' && r.error && <p role="alert" className="om-note om-tone-bad">{r.error}</p>}
        {plan && strings(plan.warnings).map((x) => <p key={x} className="om-note om-tone-warn">{x}</p>)}
        {steps.length > 0 && <><h3>Steps</h3><ol aria-label="Restore steps">{steps.map((st, i) => {
          const o = st && typeof st === 'object' ? st as Record<string, unknown> : undefined;
          return <li key={i}>{o ? `${text(o.name ?? o.step ?? o.id, `Step ${i + 1}`)}${typeof o.state === 'string' ? ` · ${stateWord(o.state).word}` : ''}` : String(st)}</li>;
        })}</ol></>}
        {gate && <p>Health check after restore: {text(gate.state ?? gate.result ?? gate.status, 'not reported')}.</p>}
        {typeof r.action_id === 'string' && r.state === 'awaiting_approval' && <p><Link to={href.approval(r.action_id)}>Approve it in Approvals</Link></p>}
      </>;
    }}</Load>
  </Dialog>;
}
