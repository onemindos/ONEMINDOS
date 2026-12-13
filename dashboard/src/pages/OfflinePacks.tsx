// SPDX-License-Identifier: Apache-2.0
// Offline packs (offline first boot, founder 2026-12-07): the signed packs of models, books, maps and app images
// on this box's data disk, and whether each is genuine. Reads GET /v1/packs; "Check every file" runs the full
// check (GET /v1/packs/{folder}), which hashes each file. Read only: adopting a pack comes in a later step.
// The list is read only when the owner opens the card, so the Storage page itself asks the hub for nothing more.
import { useState } from 'react';
import { OneMind, OneMindError } from '@onemind/sdk';
import { Button, Card } from '@onemind/ui';
import { usePoll } from '../lib/hooks';
import { Load } from './parts';

type Rec = Record<string, unknown>;
function rec(v: unknown, what: string): Rec {
  if (!v || typeof v !== 'object' || Array.isArray(v)) throw new Error(`The hub returned an invalid ${what}.`);
  return v as Rec;
}
function str(v: unknown): string { return typeof v === 'string' ? v : ''; }
function size(v: unknown) { return typeof v === 'number' && v >= 0 ? `${(v / 1e9).toFixed(2)} GB` : ''; }
const LABEL: Record<string, string> = {
  verified: 'Verified', signed: 'Signed, files not fully checked', unsigned: 'Not signed', untrusted: 'Cannot be checked yet',
  bad_signature: 'Signature does not match', bad_manifest: 'Not a valid pack', wrong_arch: 'Built for another CPU',
  file_missing: 'A file is missing', file_mismatch: 'A file was changed',
};

export function parsePacks(raw: unknown): Rec {
  const v = rec(raw, 'offline packs answer');
  if (typeof v.dir_exists !== 'boolean' || typeof v.trusted_keys !== 'number' || !Array.isArray(v.packs)) {
    throw new Error('The hub returned an invalid offline packs answer.');
  }
  v.packs.forEach((p) => { if (typeof rec(p, 'pack').state !== 'string') throw new Error('The hub returned an invalid pack.'); });
  return v;
}

export function OfflinePacks({ client }: { client: OneMind }) {
  const [open, setOpen] = useState(false);
  if (!open) {
    return <Card title="Offline packs">
      <p>Packs hold big content the system image leaves out (AI models, offline books, region maps, app images), so the box works with no internet.</p>
      <Button onClick={() => setOpen(true)}>Show offline packs</Button>
    </Card>;
  }
  return <PackList client={client} />;
}

function PackList({ client }: { client: OneMind }) {
  const res = usePoll(async () => parsePacks(await client.call<unknown>({ method: 'GET', path: '/v1/packs' })), 60_000);
  const [full, setFull] = useState<Record<string, { busy?: boolean; v?: Rec; error?: string }>>({});
  async function checkAll(folder: string) {
    setFull((f) => ({ ...f, [folder]: { busy: true } }));
    try {
      const v = rec(await client.call<unknown>({ method: 'GET', path: `/v1/packs/${encodeURIComponent(folder)}` }), 'pack check');
      setFull((f) => ({ ...f, [folder]: { v } }));
    } catch (e) {
      setFull((f) => ({ ...f, [folder]: { error: e instanceof OneMindError ? e.message : 'The hub could not check the pack.' } }));
    }
  }
  return <Load res={res} what="Loading offline packs">{(v) => {
    const packs = (v.packs as unknown[]).map((p) => rec(p, 'pack'));
    return <Card title="Offline packs">
      <p>Packs hold big content the system image leaves out (AI models, offline books, region maps, app images), so the box works with no internet. A pack is used only when this OS trusts its signature and every file matches.</p>
      <p>Pack-signing keys this OS trusts: {v.trusted_keys as number}. Folder: <code>{str(v.dir)}</code></p>
      {str(v.message) && <p role="status">{str(v.message)}</p>}
      {packs.length > 0 && <ul>{packs.map((p) => {
        const folder = str(p.folder);
        const f = full[folder];
        const shown = f?.v ?? p;
        return <li key={folder}>
          <strong>{str(p.title) || folder}</strong>{str(p.kind) && ` · ${str(p.kind)}`}{str(p.version) && ` · ${str(p.version)}`}{size(p.total_bytes) && ` · ${size(p.total_bytes)}`}
          <br /><span>{LABEL[str(shown.state)] ?? str(shown.state)}: {str(shown.message)}</span>
          {str(p.built_at) && <><br /><span>Built {new Date(str(p.built_at)).toLocaleDateString()}; its content is as fresh as that date.</span></>}
          {f?.error && <p role="alert">{f.error}</p>}
          {['signed', 'verified', 'file_mismatch'].includes(str(p.state)) && <><br />
            <Button onClick={() => void checkAll(folder)} disabled={f?.busy}>{f?.busy ? 'Checking every file…' : 'Check every file'}</Button></>}
        </li>;
      })}</ul>}
    </Card>;
  }}</Load>;
}
