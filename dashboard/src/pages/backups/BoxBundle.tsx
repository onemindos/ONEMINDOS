// SPDX-License-Identifier: Apache-2.0
// Box bundle (#1287, #1766): export a sealed recovery bundle of this box's settings, look inside one, and ask to
// import it. Every change only FILES a request that the owner approves in Approvals; nothing is written here.
// - Export: GET /v1/box/bundle/preview (what it would hold), POST /v1/box/exports (the kit key, held in the box's
//   memory for the approval only), GET /v1/box/exports/{id}/file (the sealed file, once, within an hour).
// - Import: POST /v1/box/imports/inspect (open it in memory, show what would change), POST /v1/box/imports (a plan
//   bound request for the chosen sections). Keys and passphrases live in this form's memory and are cleared when sent.
// The CLI twin is `onemind box export|download|inspect|import`.
import { useRef, useState } from 'react';
import { Link } from 'react-router';
import { OneMindError, uuid4, type OneMind } from '@onemind/sdk';
import { Button, Card, Dialog, TableScroll } from '@onemind/ui';
import { usePoll } from '../../lib/hooks';
import { href } from '../../shell/routes';
import { Load, TextField } from '../parts';
import { object, read, rows, text, when } from './shared';

const KEY = /^(?:[A-Z2-7]{4}-){12}[A-Z2-7]{4}$/;
const MAX_BASE64 = 1_398_105;
const LAYER_WORD: Record<string, string> = {
  box_config: 'Box settings: name, time zone, update policy and backup choices',
  people: 'People and their sign-in', policies: 'Approval rules', apps: 'Installed apps', app_data_refs: 'Where app data lives',
  fabric: 'Joined machines', box_keys: 'The box’s own keys',
};
const SECTION_WORD: Record<string, string> = { box: 'Box name and time zone', updates: 'Update policy', backups: 'Backups', unknown: 'Unknown settings' };
const ACTION_WORD: Record<string, string> = {
  change: 'Would change', same: 'Already the same', keep: 'This box keeps its own', needs_owner: 'Only you can finish this', skipped: 'Set aside (unknown)',
};
const IMPORTABLE = new Set(['box', 'updates']);
const layerWord = (id: unknown) => LAYER_WORD[typeof id === 'string' ? id : ''] ?? 'Another part of the box';
const shown = (v: unknown) => (v === null || v === undefined ? 'nothing' : typeof v === 'string' ? v : typeof v === 'object' ? 'a set of values' : String(v));
const why = (e: unknown) => e instanceof OneMindError
  ? e.status === 403 ? 'Only the owner can do this.' : e.status === 413 ? 'That file is too large for the box to open here (about 1 MB).' : e.status === 422 ? `The box could not open it: ${e.message}` : e.message
  : `${e instanceof Error ? e.message : String(e)}`;

function toBase64(bytes: Uint8Array): string {
  let s = '';
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}
const readFile = (file: File) => new Promise<Uint8Array>((ok, no) => {
  const r = new FileReader();
  r.onload = () => ok(new Uint8Array(r.result as ArrayBuffer));
  r.onerror = () => no(new Error('The file could not be read.'));
  r.readAsArrayBuffer(file);
});

const STORED = 'onemind.box-export';
const remembered = () => { try { return window.sessionStorage.getItem(STORED) ?? undefined; } catch { return undefined; } };
const remember = (id?: string) => { try { if (id) window.sessionStorage.setItem(STORED, id); else window.sessionStorage.removeItem(STORED); } catch { /* the id is only a convenience */ } };

function Export({ sdk }: { sdk: OneMind }) {
  const preview = usePoll(async () => object(await read(sdk, '/v1/box/bundle/preview')), 0);
  const [open, setOpen] = useState(false);
  const [key, setKey] = useState('');
  const [pass, setPass] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [filed, setFiled] = useState(remembered);
  const [note, setNote] = useState('');
  const attempt = useRef<{ sig: string; key: string } | undefined>(undefined);
  const valid = KEY.test(key.trim().toUpperCase()) && (pass === '' || pass.length >= 12);
  const close = () => { if (!busy) { setOpen(false); setKey(''); setPass(''); setError(''); } };
  const send = async () => {
    if (busy || !valid) return;
    setBusy(true); setError('');
    const body = { recovery_key: key.trim().toUpperCase(), ...(pass ? { passphrase: pass } : {}), ...(reason.trim() ? { reason: reason.trim() } : {}) };
    const sig = JSON.stringify(body);
    if (attempt.current?.sig !== sig) attempt.current = { sig, key: uuid4() };
    try {
      const r = object(await sdk.call<unknown>({ method: 'POST', path: '/v1/box/exports', body, retry: true, headers: { 'Idempotency-Key': attempt.current.key } }));
      if (typeof r.id !== 'string' || !r.id) throw new Error('The hub returned an incomplete reply');
      setFiled(r.id); remember(r.id); setNote(''); setKey(''); setPass(''); setReason(''); setOpen(false); attempt.current = undefined;
    } catch (e) {
      if (e instanceof OneMindError && e.status === 409) attempt.current = undefined;
      setError(e instanceof OneMindError && e.status === 409 ? 'That is not the confirmed recovery key of this box, or the box settings did not pass their checks.' : why(e));
    } finally { setBusy(false); }
  };
  const download = async () => {
    if (!filed) return;
    setBusy(true); setNote('');
    try {
      const f = object(await sdk.call<unknown>({ method: 'GET', path: `/v1/box/exports/${encodeURIComponent(filed)}/file` }));
      if (typeof f.bundle !== 'string' || typeof f.filename !== 'string') throw new Error('The hub returned an incomplete file');
      const raw = atob(f.bundle);
      const bytes = Uint8Array.from(raw, (c) => c.charCodeAt(0));
      const url = URL.createObjectURL(new Blob([bytes], { type: 'application/octet-stream' }));
      const a = document.createElement('a');
      a.href = url; a.download = f.filename; a.click();
      URL.revokeObjectURL(url);
      setFiled(undefined); remember(undefined);
      setNote(`Saved ${f.filename}. The box gave you this file once; to get another, export again. Keep it with your recovery kit: it opens only with the kit's key.`);
    } catch (e) {
      setNote(e instanceof OneMindError && (e.status === 404 || e.status === 409)
        ? 'Not ready yet: the export has to be approved first, and the file can be taken once within an hour of approval.'
        : why(e));
    } finally { setBusy(false); }
  };
  return <section aria-label="Export a bundle">
    <h3>Export a recovery bundle</h3>
    <Load res={preview} what="Loading what a bundle holds">{(p) => <>
      <p>A bundle is one sealed file with this box’s settings. It opens only with your kit’s key (or a passphrase you add). It would hold:</p>
      <ul>{rows(p.layers).map((l, i) => <li key={`${text(l.id)}${i}`}>{layerWord(l.id)}{typeof l.items === 'number' ? ` (${l.items} ${l.items === 1 ? 'item' : 'items'})` : ''}</li>)}</ul>
      {rows(p.excluded).length > 0 && <><p>Left out on purpose:</p><ul>{rows(p.excluded).map((x, i) => <li key={i}>{text(x.what)}{typeof x.why === 'string' ? `: ${x.why}` : ''}</li>)}</ul></>}
      {Array.isArray(p.not_yet) && p.not_yet.length > 0 && <p className="om-hint">Not in a bundle yet: {(p.not_yet as unknown[]).map(layerWord).join('; ')}.</p>}
    </>}</Load>
    <Button onClick={() => { setNote(''); setOpen(true); }}>Export now…</Button>
    {filed && <p role="status">Your export request is filed. After you approve it in <Link to={href.approval(filed)}>Approvals</Link>, <Button size="sm" variant="secondary" disabled={busy} onClick={() => void download()}>Download the bundle</Button> (once, within an hour).</p>}
    {note && <p role="status">{note}</p>}
    <Dialog role="alertdialog" open={open} onClose={close} title="Export a recovery bundle"
      description="This files a request. Nothing is sealed until you approve it in Approvals."
      actions={<><Button variant="secondary" disabled={busy} onClick={close}>Cancel</Button><Button disabled={busy || !valid} onClick={() => void send()}>{busy ? 'Sending request…' : error ? 'Try again' : 'File request'}</Button></>}>
      <TextField id="bundle-key" label="Recovery key (from your kit)" type="password" autoComplete="off" value={key} onChange={setKey} />
      {key.trim() !== '' && !KEY.test(key.trim().toUpperCase()) && <p className="om-hint">The key is 13 groups of 4 letters and digits, like ABCD-EFGH-…</p>}
      <TextField id="bundle-pass" label="Passphrase (optional second way to open the file)" type="password" autoComplete="new-password" value={pass} onChange={setPass} />
      {pass !== '' && pass.length < 12 && <p className="om-hint">A passphrase needs 12 characters or more.</p>}
      <TextField id="bundle-reason" label="Why (shown to the owner, optional)" value={reason} onChange={setReason} />
      <p className="om-hint">The key is held in the box’s memory for this approval only, then forgotten.</p>
      {error && <p role="alert">{error}</p>}
    </Dialog>
  </section>;
}

type Plan = { section: string; field: string; action: string; incoming: unknown };

function Import({ sdk }: { sdk: OneMind }) {
  const [bundle, setBundle] = useState<{ name: string; base64: string }>();
  const [key, setKey] = useState('');
  const [pass, setPass] = useState('');
  const [fp, setFp] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [seen, setSeen] = useState<Record<string, unknown>>();
  const [picked, setPicked] = useState<ReadonlySet<string>>(new Set());
  const [filed, setFiled] = useState<string>();
  const attempt = useRef<{ sig: string; key: string } | undefined>(undefined);
  const creds = () => ({ ...(key.trim() ? { recovery_key: key.trim().toUpperCase() } : {}), ...(pass ? { passphrase: pass } : {}), ...(fp.trim() ? { root_fingerprint: fp.trim().toLowerCase() } : {}) });
  const ready = !!bundle && (KEY.test(key.trim().toUpperCase()) || pass.length >= 12) && (fp.trim() === '' || /^[a-f0-9]{64}$/.test(fp.trim().toLowerCase()));
  const choose = async (file: File | undefined) => {
    setSeen(undefined); setFiled(undefined); setError('');
    if (!file) return setBundle(undefined);
    try {
      const base64 = toBase64(await readFile(file));
      if (base64.length > MAX_BASE64) { setBundle(undefined); return setError('That file is too large for the box to open here (about 1 MB).'); }
      setBundle({ name: file.name, base64 });
    } catch (e) { setBundle(undefined); setError(why(e)); }
  };
  const inspect = async () => {
    if (!ready || busy || !bundle) return;
    setBusy(true); setError(''); setSeen(undefined); setFiled(undefined);
    try {
      const r = object(await sdk.call<unknown>({ method: 'POST', path: '/v1/box/imports/inspect', body: { bundle: bundle.base64, ...creds() } }));
      setSeen(r);
      setPicked(new Set(rows(r.plan).filter((l) => l.action === 'change' && IMPORTABLE.has(String(l.section))).map((l) => String(l.section))));
    } catch (e) { setError(why(e)); }
    finally { setBusy(false); }
  };
  const file = async () => {
    if (!bundle || picked.size === 0 || busy) return;
    setBusy(true); setError('');
    const body = { bundle: bundle.base64, ...creds(), sections: [...picked].sort(), ...(reason.trim() ? { reason: reason.trim() } : {}) };
    const sig = JSON.stringify({ ...body, bundle: String(seen?.bundle_sha256) });
    if (attempt.current?.sig !== sig) attempt.current = { sig, key: uuid4() };
    try {
      const r = object(await sdk.call<unknown>({ method: 'POST', path: '/v1/box/imports', body, retry: true, headers: { 'Idempotency-Key': attempt.current.key } }));
      if (typeof r.id !== 'string' || !r.id) throw new Error('The hub returned an incomplete reply');
      setFiled(r.id); setKey(''); setPass(''); setSeen(undefined); setBundle(undefined); attempt.current = undefined;
    } catch (e) {
      if (e instanceof OneMindError && e.status === 409) attempt.current = undefined;
      setError(e instanceof OneMindError && e.status === 409 ? 'This box already matches the chosen parts of the bundle, or another request is waiting.' : why(e));
    } finally { setBusy(false); }
  };
  const plan = seen ? rows(seen.plan).map((l): Plan => ({ section: text(l.section, ''), field: text(l.field, ''), action: text(l.action, ''), incoming: l.incoming })) : [];
  const source = seen ? object(seen.source) : undefined;
  const sections = [...new Set(plan.filter((l) => l.action === 'change' && IMPORTABLE.has(l.section)).map((l) => l.section))];
  const toggle = (s: string) => setPicked((cur) => { const n = new Set(cur); if (!n.delete(s)) n.add(s); return n; });
  return <section aria-label="Restore a OneMind box">
    <h3>Restore a OneMind box from a bundle</h3>
    <p>Look inside a bundle file first: the box opens it in memory, checks it and shows what an import would change. Nothing is written until you approve the import in Approvals.</p>
    <form onSubmit={(e) => { e.preventDefault(); void inspect(); }} aria-label="Open a bundle">
      <label htmlFor="bundle-file">Bundle file (.omb)</label>
      <input id="bundle-file" type="file" accept=".omb,application/octet-stream" onChange={(e) => void choose(e.target.files?.[0])} />
      <TextField id="import-key" label="Recovery key (from the kit)" type="password" autoComplete="off" value={key} onChange={setKey} />
      <TextField id="import-pass" label="Or the passphrase it was sealed with" type="password" autoComplete="off" value={pass} onChange={setPass} />
      <TextField id="import-fp" label="Fingerprint of the box it came from (optional, printed on its kit)" value={fp} onChange={setFp} />
      <Button type="submit" disabled={!ready || busy}>{busy && !seen ? 'Opening…' : 'Look inside'}</Button>
    </form>
    {error && <p role="alert" className="om-note om-tone-bad">{error}</p>}
    {seen && source && <div aria-label="What the bundle holds">
      <p>From the box “{text(source.box_name, 'unnamed')}”, made {when(source.created_at)}.</p>
      {plan.length === 0 ? <p>Nothing in this bundle can be compared with this box.</p> : <TableScroll label="What an import would do"><table aria-label="What an import would do">
        <thead><tr><th>Setting</th><th>The bundle has</th><th>What happens</th></tr></thead>
        <tbody>{plan.map((l, i) => <tr key={i}><td>{SECTION_WORD[l.section] ?? l.section}{l.section === 'box' || l.section === 'updates' ? '' : ` · ${l.field}`}{l.section === 'box' ? ` · ${l.field.replace('_', ' ')}` : ''}</td><td>{shown(l.incoming)}</td><td>{ACTION_WORD[l.action] ?? l.action}</td></tr>)}</tbody>
      </table></TableScroll>}
      {rows(seen.layers).some((l) => l.importable === false) && <p className="om-hint">Parts of the bundle this box cannot import yet are shown to you but never applied: {rows(seen.layers).filter((l) => l.importable === false).map((l) => layerWord(l.id)).join('; ')}.</p>}
      {sections.length === 0 ? <p role="status">Nothing to import: this box already matches the parts of the bundle it can take.</p> : <>
        <fieldset><legend>Import these parts</legend>
          {sections.map((s) => <label key={s}><input type="checkbox" checked={picked.has(s)} onChange={() => toggle(s)} /> {SECTION_WORD[s] ?? s}</label>)}
        </fieldset>
        <TextField id="import-reason" label="Why (shown to the owner, optional)" value={reason} onChange={setReason} />
        <Button disabled={busy || picked.size === 0} onClick={() => void file()}>{busy ? 'Sending request…' : 'Ask to import'}</Button>
      </>}
    </div>}
    {filed && <p role="status">Request filed; nothing changes until you approve it. <Link to={href.approval(filed)}>Open it in Approvals</Link></p>}
  </section>;
}

/** Owner only: the whole card is hidden for everyone else, and the gateway refuses them anyway. */
export function BoxBundle({ sdk }: { sdk: OneMind }) {
  return <Card as="section" title="Box bundle">
    <p>Take this box’s settings with you, or bring them to a new box. The bundle is sealed and opens only with your recovery kit.</p>
    <Export sdk={sdk} />
    <Import sdk={sdk} />
  </Card>;
}
