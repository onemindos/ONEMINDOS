// SPDX-License-Identifier: Apache-2.0
// Map data (the OneMap data flow): which map packs are on this box, which regions its signed catalogue offers,
// and the map files the owner copied onto the box's own storage. Everything here only FILES a request
// (map.pack.add, map.pack.import, map.catalogue.set) that waits in Approvals for an owner; the screen then
// follows the action's own progress. Nothing is invented: with no catalogue and no pack it says how to get one.
import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
import { type components, type OneMind } from '@onemind/sdk';
import { Button } from '@onemind/ui';
import { viaSdk } from '../../lib/gateway';
import { usePoll, type Polled } from '../../lib/hooks';

type Packs = components['schemas']['Packs'];
type Region = components['schemas']['CatalogueRegion'];
type ImportFile = components['schemas']['ImportFile'];
type Action = components['schemas']['Action'];

const TERMINAL = new Set(['succeeded', 'failed', 'cancelled', 'expired', 'outcome_unknown', 'denied']);
const mb = (n: number) => (n >= 1e9 ? `${(n / 1e9).toFixed(n >= 1e10 ? 0 : 1)} GB` : `${(n / 1e6).toFixed(n >= 1e8 ? 0 : 1)} MB`);

export function MapData({ sdk, packs }: { sdk: OneMind; packs: Polled<Packs | undefined> }) {
  const [problem, setProblem] = useState<string>();
  // A failed request is said on this panel (nothing else on the Map screen owns toasts).
  const run = async (job: () => Promise<void>, title: string) => {
    try { await job(); setProblem(undefined); } catch (e) { setProblem(`${title}: ${e instanceof Error ? e.message : 'try again'}`); }
  };
  const regions = usePoll(async () => {
    const r = await viaSdk(() => sdk.maps.regions());
    if (!r || !Array.isArray(r.regions)) throw new Error('The hub returned an invalid region list.');
    return r;
  }, 120_000);
  const imports = usePoll(async () => {
    const r = await viaSdk(() => sdk.maps.imports());
    if (!r || !Array.isArray(r.files)) throw new Error('The hub returned an invalid import list.');
    return r;
  }, 120_000);
  const [filed, setFiled] = useState<{ id: string; what: string }[]>([]);
  const [editing, setEditing] = useState(false);
  const [url, setUrl] = useState('');
  const [key, setKey] = useState('');

  const track = (action: Action, what: string) => setFiled((f) => [...f, { id: action.id, what }]);
  const refresh = useCallback(() => { void packs.reload(); void regions.reload(); void imports.reload(); },
    // The poll objects change identity every render; their reload callbacks are stable.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [packs.reload, regions.reload, imports.reload]);

  const catalogue = regions.data;
  const importDenied = imports.error?.status === 403;
  const form = (
    <form className="dash-mapdata-form" onSubmit={(e) => {
      e.preventDefault();
      void run(async () => {
        track(await viaSdk(() => sdk.maps.requestCatalogue({ url: url.trim() || undefined, publicKey: key.trim() || undefined })), 'Set the map catalogue');
        setEditing(false); setUrl(''); setKey('');
      }, 'Could not file the request');
    }}>
      <label>Catalogue address (HTTPS, the signature is at the same address plus .sig)
        <input type="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://maps.example.org/regions.json" autoComplete="off" />
      </label>
      <label>Public key that signs it (Ed25519, PEM)
        <textarea value={key} onChange={(e) => setKey(e.target.value)} rows={4} spellCheck={false} placeholder="-----BEGIN PUBLIC KEY-----" />
      </label>
      <p className="om-note">The box keeps the catalogue only if it verifies against this key. Use a key you hold or trust; the box ships none.</p>
      <Button type="submit" size="sm" disabled={catalogue?.state === 'not_configured' ? !url.trim() || !key.trim() : !url.trim() && !key.trim()}>
        File the request
      </Button>
    </form>
  );

  return (
    <section className="dash-mapdata" aria-label="Map data">
      <h2>Map data</h2>
      <p className="om-note">
        Maps work with no internet once a pack is on this box. Adding anything is a request that waits in{' '}
        <Link to="/approvals">Approvals</Link> until an owner approves it.
      </p>

      {problem && <p className="om-note om-tone-bad" role="alert">{problem}</p>}
      {filed.map((f) => <ActionProgress key={f.id} sdk={sdk} id={f.id} what={f.what} onDone={refresh} />)}

      <h3>On this box</h3>
      {packs.data && packs.data.packs.length > 0 ? (
        <ul aria-label="Installed map packs">
          {packs.data.packs.map((p) => (
            <li key={p.id}><strong>{p.region}</strong> · {mb(p.bytes)}{p.source === 'import' ? ' · your own file' : p.source === 'builtin' ? ' · built into OneMind (© OpenStreetMap contributors), the whole world at low detail; add your region for streets' : ''}</li>
          ))}
        </ul>
      ) : packs.error && !packs.data ? (
        <div className="om-note om-tone-bad" role="alert">
          <p>Could not read the map packs on this box: {packs.error.message} You can still add a region or import a map file below.</p>
          <button type="button" className="om-btn" onClick={() => { void packs.reload(); }}>Try again</button>
        </div>
      ) : <p className="om-note">{packs.data ? 'No map pack is installed yet.' : 'Reading the installed packs…'}</p>}
      {packs.data?.free_bytes != null && <p className="om-note">{mb(packs.data.free_bytes)} free for map packs.</p>}

      <h3>Regions you can add</h3>
      {regions.error && !catalogue ? <p className="om-note" role="status">Could not read the region list: {regions.error.message}</p>
        : !catalogue ? <p className="om-note" role="status">Reading the region list…</p>
        : catalogue.state === 'not_configured' ? (
          <>
            <p>This box has no map catalogue yet, so it has no list of regions. A catalogue is a signed list of map downloads; you choose where it comes from and which key to trust. Or skip it and import a map file you already have, below.</p>
            {form}
          </>
        ) : catalogue.state === 'unavailable' ? (
          <>
            <p role="status">The catalogue on this box does not verify against its key{catalogue.problem ? `: ${catalogue.problem}` : ''}. Nothing can be added from it until it is replaced.</p>
            {form}
          </>
        ) : (
          <>
            {catalogue.regions.length === 0 ? <p className="om-note">The catalogue lists no regions.</p> : (
              <ul aria-label="Regions in the catalogue">
                {catalogue.regions.map((r: Region) => (
                  <li key={r.id}>
                    <strong>{r.region}</strong> · {mb(r.bytes)}{' '}
                    {r.installed ? <span className="om-note">installed</span> : (
                      <Button size="sm" aria-label={`Add region ${r.region}`} onClick={() => void run(async () => {
                        track(await viaSdk(() => sdk.maps.requestPackAdd(r)), `Add ${r.region}`);
                      }, 'Could not file the request')}>Add region</Button>
                    )}
                  </li>
                ))}
              </ul>
            )}
            <p className="om-note">
              Catalogue {catalogue.url ? <code>{catalogue.url}</code> : 'installed with this box'}
              {catalogue.key_sha256 ? <> · key {catalogue.key_sha256.slice(0, 16)}…</> : null}{' '}
              <Button size="sm" variant="ghost" onClick={() => void run(async () => {
                track(await viaSdk(() => sdk.maps.requestCatalogue()), 'Refresh the map catalogue');
              }, 'Could not file the request')}>Refresh</Button>
              <Button size="sm" variant="ghost" onClick={() => setEditing((v) => !v)}>{editing ? 'Cancel' : 'Change catalogue'}</Button>
            </p>
            {editing && form}
          </>
        )}

      <h3>Import a map file</h3>
      <p className="om-note">
        For a map you built or downloaded yourself (a PMTiles file with OpenStreetMap vector tiles, for example a whole-planet file). Copy it into
        the <code>.incoming</code> folder inside this box&apos;s map packs folder, then import it here. It is checked, then recorded in place with no second copy.
        MBTiles files must be converted to PMTiles first.
      </p>
      {importDenied ? <p className="om-note">Only an owner can import map files.</p>
        : imports.error && !imports.data ? <p className="om-note" role="status">Could not read the .incoming folder: {imports.error.message}</p>
        : !imports.data ? <p className="om-note" role="status">Looking in the .incoming folder…</p>
        : imports.data.files.length === 0 ? <p className="om-note">No file is waiting in the .incoming folder.</p> : (
          <ul aria-label="Map files waiting to be imported">
            {imports.data.files.map((f: ImportFile) => (
              <li key={f.name}>
                <strong>{f.name}</strong> · {mb(f.bytes)}{' '}
                {f.ok ? (
                  <Button size="sm" aria-label={`Import ${f.name}`} onClick={() => void run(async () => {
                    track(await viaSdk(() => sdk.maps.requestPackImport({ file: f.name })), `Import ${f.name}`);
                  }, 'Could not file the request')}>Import</Button>
                ) : <span className="om-note" role="status">Cannot import: {f.problem}</span>}
              </li>
            ))}
          </ul>
        )}
    </section>
  );
}

/** Follows one filed action: waiting for approval, then its own step and percentage, then how it ended. */
function ActionProgress({ sdk, id, what, onDone }: { sdk: OneMind; id: string; what: string; onDone: () => void }) {
  const [action, setAction] = useState<Action>();
  const [lost, setLost] = useState(false);
  const done = useRef(onDone);
  done.current = onDone;
  useEffect(() => {
    let live = true;
    let timer: number | undefined;
    const tick = async () => {
      try {
        const a = await sdk.actions.get(id);
        if (!live) return;
        setAction(a); setLost(false);
        if (TERMINAL.has(a.state)) { done.current(); return; }
      } catch { if (live) setLost(true); }
      if (live) timer = window.setTimeout(() => void tick(), 2000);
    };
    void tick();
    return () => { live = false; window.clearTimeout(timer); };
  }, [sdk, id]);

  const progress = action?.progress as { step?: string; pct?: number } | null | undefined;
  const message = (action?.result as { message?: string } | null | undefined)?.message;
  let line: string;
  if (!action) line = lost ? 'Could not reach the box to follow this request.' : 'Filed.';
  else if (action.state === 'awaiting_approval') line = 'Waiting for an owner to approve it.';
  else if (action.state === 'succeeded') line = message ?? 'Done.';
  else if (TERMINAL.has(action.state)) line = `${action.state.replace('_', ' ')}${message ? `: ${message}` : ''}`;
  else line = progress?.step ?? 'Starting…';
  const pct = progress?.pct;
  return (
    <p className="dash-mapdata-action" role="status">
      <strong>{what}</strong>: {line}{' '}
      {action?.state === 'awaiting_approval' && <Link to="/approvals">Review in Approvals</Link>}
      {typeof pct === 'number' && action && !TERMINAL.has(action.state) && <progress max={100} value={pct} aria-label={`${what} progress`}>{pct}%</progress>}
    </p>
  );
}
