// SPDX-License-Identifier: Apache-2.0
// "Place your box on the map" (and a node or machine): the owner says where it is. Three ways, all kept on the box:
// a town found offline (GET /v1/map/places, city-centre precision), the position the owner's phone last shared
// (GET /v1/find), or typed latitude and longitude. Placing writes the owner's word (PUT /v1/map/twin/places/{key});
// the Map labels it "placed by you", never as measured. The box's own GNSS receiver, when it has a fix, wins for the box.
import { useState } from 'react';
import { OneMindError, type OneMind } from '@onemind/sdk';
import { Button, Dialog } from '@onemind/ui';
import type { PlaceMatch } from '@onemind/ui';
import { TextField } from '../parts';
import { lookupPlace, phonePosition } from './places';
import { parseLatLon, placeThing, unplaceThing } from './twin';

export interface PlaceTarget { key: string; name: string; placed: boolean }
interface Chosen { lat: number; lon: number; label: string }

const why = (e: unknown) => e instanceof OneMindError
  ? e.status === 403 ? 'Only the owner can place things on the map.' : e.status === 422 ? 'That is not a position on Earth.' : e.message
  : e instanceof Error ? e.message : String(e);

export function PlaceOnMap({ sdk, target, onClose, onChanged }: { sdk: OneMind; target: PlaceTarget; onClose: () => void; onChanged: () => void }) {
  const [query, setQuery] = useState('');
  const [matches, setMatches] = useState<PlaceMatch[]>();
  const [note, setNote] = useState('');
  const [lat, setLat] = useState('');
  const [lon, setLon] = useState('');
  const [chosen, setChosen] = useState<Chosen>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const typed = parseLatLon(lat, lon);
  const at = chosen ?? (typed && { ...typed, label: 'the numbers you typed' });
  const what = target.key === 'box' ? 'your box' : target.name;
  const guard = async (job: () => Promise<void>) => { setBusy(true); setError(''); try { await job(); } catch (e) { setError(why(e)); } finally { setBusy(false); } };
  const search = () => guard(async () => {
    setMatches(undefined); setNote('');
    const r = await lookupPlace(sdk, query.trim());
    if (r.state === 'not_installed') setNote('This box has no town index installed. Use your phone’s position or type the numbers.');
    else if (r.places.length === 0) setNote('No town or city by that name on this box.');
    setMatches(r.places);
  });
  const fromPhone = () => guard(async () => {
    const p = await phonePosition(sdk);
    if (!p) { setNote('No phone has shared its position yet. Share it from the Find app on your phone, or pick another way.'); return; }
    setChosen({ ...p, label: 'where your phone last shared its position' });
  });
  const place = () => guard(async () => {
    if (!at) return;
    await placeThing(sdk, target.key, at.lat, at.lon);
    onChanged(); onClose();
  });
  const remove = () => guard(async () => { await unplaceThing(sdk, target.key); onChanged(); onClose(); });
  return <Dialog role="alertdialog" open onClose={() => { if (!busy) onClose(); }} title={`Place ${what} on the map`}
    description="You say where it is. The Map shows it as placed by you, not as measured, and nothing leaves this box."
    actions={<>
      {target.placed && <Button variant="secondary" disabled={busy} onClick={() => void remove()}>Take it off the map</Button>}
      <Button variant="secondary" disabled={busy} onClick={onClose}>Cancel</Button>
      <Button disabled={busy || !at} onClick={() => void place()}>{busy ? 'Placing…' : `Place ${what} here`}</Button>
    </>}>
    <form onSubmit={(e) => { e.preventDefault(); if (query.trim() && !busy) void search(); }} aria-label="Find a town">
      <TextField id="place-town" label="Find a town or city (works offline)" value={query} onChange={setQuery} />
      <Button type="submit" size="sm" variant="secondary" disabled={busy || !query.trim()}>Search</Button>
    </form>
    {matches && matches.length > 0 && <ul aria-label="Matching places">{matches.map((m) => <li key={`${m.label}${m.lat}${m.lon}`}>
      <Button size="sm" variant="ghost" onClick={() => setChosen({ lat: m.lat, lon: m.lon, label: m.label })}>{m.label}</Button></li>)}</ul>}
    <Button size="sm" variant="secondary" disabled={busy} onClick={() => void fromPhone()}>Use my phone’s shared position</Button>
    <fieldset><legend>Or type the numbers</legend>
      <TextField id="place-lat" label="Latitude (north is positive)" value={lat} onChange={(v) => { setLat(v); setChosen(undefined); }} />
      <TextField id="place-lon" label="Longitude (east is positive)" value={lon} onChange={(v) => { setLon(v); setChosen(undefined); }} />
      {(lat.trim() !== '' || lon.trim() !== '') && !typed && <p className="om-hint">Latitude is between -90 and 90, longitude between -180 and 180.</p>}
    </fieldset>
    {note && <p role="status">{note}</p>}
    {at && <p role="status">Ready: {at.lat.toFixed(5)}, {at.lon.toFixed(5)} ({at.label}).</p>}
    {error && <p role="alert">{error}</p>}
  </Dialog>;
}
