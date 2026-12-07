// SPDX-License-Identifier: Apache-2.0
// Find a town or city on this box, offline (GET /v1/map/places, GeoNames in the image, city-centre precision), and move the
// street map there. Read only: nothing is saved and nothing leaves the box.
import { useState } from 'react';
import type { OneMind } from '@onemind/sdk';
import type { PlaceMatch } from '@onemind/ui';
import { Button } from '@onemind/ui';
import { TextField } from '../parts';
import { lookupPlace } from './places';

export function GoToTown({ sdk, onGo }: { sdk: OneMind; onGo: (lon: number, lat: number, label: string) => void }) {
  const [query, setQuery] = useState('');
  const [matches, setMatches] = useState<PlaceMatch[]>();
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const search = async () => {
    setBusy(true); setNote(''); setMatches(undefined);
    try {
      const r = await lookupPlace(sdk, query.trim());
      if (r.state === 'not_installed') setNote('This box has no town index installed.');
      else if (r.places.length === 0) setNote('No town or city by that name on this box.');
      setMatches(r.places);
    } catch (e) { setNote(`Could not search: ${e instanceof Error ? e.message : String(e)}`); }
    finally { setBusy(false); }
  };
  return <section aria-label="Go to a town">
    <h2>Go to a town</h2>
    <form onSubmit={(e) => { e.preventDefault(); if (query.trim() && !busy) void search(); }}>
      <TextField id="map-town" label="Town or city (works offline)" value={query} onChange={setQuery} />
      <Button type="submit" size="sm" variant="secondary" disabled={busy || !query.trim()}>Find</Button>
    </form>
    {matches && matches.length > 0 && <ul aria-label="Towns found">{matches.map((m) => <li key={`${m.label}${m.lat}${m.lon}`}>
      <Button size="sm" variant="ghost" onClick={() => onGo(m.lon, m.lat, m.label)}>{m.label}</Button></li>)}</ul>}
    {note && <p className="om-note" role="status">{note}</p>}
  </section>;
}
