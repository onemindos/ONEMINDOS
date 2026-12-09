// SPDX-License-Identifier: Apache-2.0
// Scenes: saved views of the Map (place, floor, view, layers, states, sites on or off) that one person recalls with one
// click, kept on the box with their account (GET and PUT /v1/me/map-scenes), so the phone and the desktop show the same ones.
import { useState } from 'react';
import { OneMindError, type OneMind } from '@onemind/sdk';
import { Button } from '@onemind/ui';
import { usePoll } from '../../lib/hooks';
import { TextField } from '../parts';
import { MAX_SCENES, captureScene, readScenes, saveScenes, type Scene, type View } from './twin';

export function Scenes({ sdk, current, onShow }: { sdk: OneMind; current: View; onShow: (scene: Scene) => void }) {
  const scenes = usePoll(() => readScenes(sdk), 0);
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [shown, setShown] = useState<string>();
  // A role that has no scenes (an agent) is not offered the section at all.
  if (scenes.error?.status === 403) return null;
  const list = scenes.data ?? [];
  const write = async (next: Scene[]) => {
    setBusy(true); setError('');
    try { await saveScenes(sdk, next); await scenes.reload(); return true; }
    catch (e) { setError(e instanceof OneMindError && e.status === 422 ? 'The box did not accept that scene. Give it a name on one line.' : e instanceof Error ? e.message : String(e)); return false; }
    finally { setBusy(false); }
  };
  const save = async () => { if (name.trim() && await write([...list, captureScene(name, list.map((s) => s.id), current)])) setName(''); };
  return <section aria-label="Scenes">
    <h2>Scenes</h2>
    {scenes.error ? <p className="om-note" role="alert">Could not read your scenes: {scenes.error.message}</p>
      : scenes.data === undefined ? <p className="om-note" role="status">Loading your scenes…</p>
        : list.length === 0 ? <p className="om-note">No scenes yet. Set the Map the way you like it, then save it here.</p>
          : <ul className="dash-map-scenes">{list.map((s) => <li key={s.id}>
            <Button size="sm" variant="ghost" aria-pressed={shown === s.id} onClick={() => { setShown(s.id); onShow(s); }}>{s.name}</Button>
            <Button size="sm" variant="ghost" disabled={busy} aria-label={`Delete the scene ${s.name}`} onClick={() => void write(list.filter((x) => x.id !== s.id))}>Delete</Button>
          </li>)}</ul>}
    {list.length < MAX_SCENES
      ? <form onSubmit={(e) => { e.preventDefault(); void save(); }} aria-label="Save this view">
        <TextField id="scene-name" label="Save this view as" value={name} onChange={setName} />
        <Button type="submit" size="sm" variant="secondary" disabled={busy || !name.trim()}>Save scene</Button>
      </form> : <p className="om-note">You have {MAX_SCENES} scenes, the most the box keeps. Delete one to save another.</p>}
    {error && <p className="om-note" role="alert">{error}</p>}
  </section>;
}
