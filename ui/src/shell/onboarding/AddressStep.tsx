// SPDX-License-Identifier: Apache-2.0
// "Where is your place?": the owner types their address and the setup map moves there.
// Sovereignty rule (founder, 2026-11-28): offline first, no outside account, the owner's own data.
//  1. Offline: coordinates or a pasted map link are read on this device (location.ts). A town or city is
//     looked up on the box (lookupPlace: GET /v1/map/places, the GeoNames index in the image) and placed at
//     its centre. The box has no street index yet, so the screen says the position is town-level.
//  2. The owner enters the coordinates, or asks this device for its position. That second path is the
//     browser's own permission prompt; the screen says the browser may ask its maker's location
//     service. OneMind itself sends the address nowhere and adds no online lookup.
//  3. Skippable: without a position the Map starts with no place, and one can be drawn later.
import { useEffect, useId, useRef, useState } from 'react';
import { cx } from '../../lib/cx';
import { ShellIcon } from '../icons';
import { formatLocation, locationProblem, parseLocation, type PlaceLocation } from './location';

/** Said next to the device-location button, and read out with it. */
export const DEVICE_DISCLOSURE = 'Your browser asks first. Most browsers send nearby Wi-Fi networks and your IP address to an online location service (Google, Apple or Microsoft) to work this out. OneMind does not.';

/** One line, no control characters or bidirectional overrides: what the gateway accepts as an address. */
export function cleanAddress(text: string): string {
  // eslint-disable-next-line no-control-regex -- removing control characters is the point
  return text.replace(/[\u0000-\u001f\u007f]+/g, ' ').replace(/[\u202a-\u202e\u2066-\u2069]/g, '');
}

/** One town or city the box's own place index knows (core geo/places.py). */
export interface PlaceMatch {
  name: string;
  admin1?: string | null;
  country: string;
  lat: number;
  lon: number;
  label: string;
}

/** What the box answered: its index is missing ("not_installed"), or the matches, best first. */
export interface PlaceLookup {
  state: 'ready' | 'not_installed';
  places: PlaceMatch[];
  attribution?: string;
}

export interface AddressStepProps {
  address: string;
  location?: PlaceLocation;
  onChange: (patch: { address?: string; location?: PlaceLocation }) => void;
  /** Looks a typed town or city up on the box, offline. Without it a street address cannot be placed. */
  lookupPlace?: (query: string) => Promise<PlaceLookup>;
  /** Whether this device can be asked for its position (a secure page with the Geolocation API). */
  deviceLocation?: () => Promise<{ lat: number; lon: number }>;
}

/** The browser's own position, when the page may ask for it (HTTPS or localhost). */
export function browserLocation(): AddressStepProps['deviceLocation'] {
  if (typeof window === 'undefined' || !window.isSecureContext || !('geolocation' in navigator)) return undefined;
  return () => new Promise((resolve, reject) => navigator.geolocation.getCurrentPosition(
    (p) => resolve({ lat: p.coords.latitude, lon: p.coords.longitude }),
    (e) => reject(new Error(e.code === e.PERMISSION_DENIED ? 'You did not allow this device to share its location.' : 'This device could not find its location.')),
    { enableHighAccuracy: true, timeout: 15_000, maximumAge: 60_000 },
  ));
}

export function AddressStep({ address, location, onChange, deviceLocation, lookupPlace }: AddressStepProps) {
  const ids = { address: useId(), town: useId(), coords: useId(), status: useId(), device: useId() };
  const [coords, setCoords] = useState(location ? `${location.lat}, ${location.lon}` : '');
  const [note, setNote] = useState<{ tone: 'ok' | 'warn' | 'bad'; text: string }>();
  const [pending, setPending] = useState<'lookup' | 'device'>();
  const [offerTown, setOfferTown] = useState(false);
  const [town, setTown] = useState('');
  const [matches, setMatches] = useState<PlaceMatch[]>([]);
  const [choosingTown, setChoosingTown] = useState(false);
  const [credit, setCredit] = useState<string>();
  const request = useRef(0);
  useEffect(() => () => { request.current += 1; }, []);

  const supersedePositionRequest = () => {
    request.current += 1;
    setPending(undefined);
  };

  // The browser and the box may still answer after the owner has moved on.
  const requestPosition = async <T,>(
    kind: 'lookup' | 'device',
    load: () => Promise<T>,
    accept: (result: T) => void,
    reject: (error: unknown) => void,
  ) => {
    const id = ++request.current;
    setPending(kind);
    try {
      const result = await load();
      if (request.current === id) accept(result);
    } catch (error) {
      if (request.current === id) reject(error);
    } finally {
      if (request.current === id) setPending(undefined);
    }
  };

  const place = (where: PlaceLocation) => {
    onChange({ location: where });
    setCoords(`${where.lat}, ${where.lon}`);
    setNote({ tone: 'ok', text: `Your map moved to ${formatLocation(where)}.` });
  };

  const pick = (match: PlaceMatch) => {
    const where: PlaceLocation = { lat: match.lat, lon: match.lon, source: 'place', label: match.label };
    onChange({ location: where });
    setCoords(`${where.lat}, ${where.lon}`);
    setNote({ tone: 'ok', text: `Your map moved to the centre of ${match.label}. The box finds towns and cities, not streets yet: enter coordinates below to be exact.` });
  };

  const find = (townOnly = false) => {
    if (pending === 'lookup') return;
    // A pasted link or coordinates in the address box count too: read on this device, never opened.
    const fromAddress = townOnly ? undefined : parseLocation(address);
    setMatches([]);
    if (fromAddress) {
      supersedePositionRequest();
      return place(fromAddress);
    }
    const query = townOnly ? town.trim() : address;
    if (!query.trim()) return setNote({ tone: 'warn', text: 'Type your address first, or enter coordinates below.' });
    if (!lookupPlace) {
      return setNote({ tone: 'warn', text: 'This box has no address index yet, so it cannot turn a street address into a position by itself. Nothing was sent anywhere. Enter the coordinates below, or ask this device.' });
    }
    void requestPosition('lookup', () => lookupPlace(query), (found) => {
      setCredit(found.attribution);
      if (found.state === 'not_installed') {
        setNote({ tone: 'warn', text: 'This box has no place list installed, so it cannot find a town by name. Nothing was sent anywhere. Enter the coordinates below, or ask this device.' });
      } else if (found.places.length === 0) {
        setOfferTown(true);
        setNote({ tone: 'warn', text: 'No town or city by that name on this box. Try the town with its region or country, enter coordinates, or skip this step.' });
      } else {
        setChoosingTown(townOnly);
        if (townOnly) setNote(undefined);
        else pick(found.places[0]!);
        setMatches(found.places);
      }
    }, () => {
      setOfferTown(true);
      setNote({ tone: 'warn', text: townOnly
        ? 'The town search is unavailable. Enter coordinates or skip this step.'
        : 'The address lookup is unavailable. Search for the town or city offline, enter coordinates, or skip this step.' });
    });
  };

  const applyCoords = () => {
    supersedePositionRequest();
    const parsed = parseLocation(coords);
    if (parsed) return place(parsed);
    const [a, b] = coords.split(/[,;\s]+/).map(Number);
    setNote({ tone: 'bad', text: (a !== undefined && b !== undefined && locationProblem(a, b)) || 'Write it as latitude, longitude, for example 40.7128, -74.0060.' });
  };

  return (
    <>
      <div className="oms-field">
        <label htmlFor={ids.address} className="oms-label">Your address</label>
        <div className="oms-input-row">
          <input id={ids.address} className="oms-input" value={address} maxLength={256} autoComplete="street-address"
            placeholder="12 Orchard Lane, Springfield" aria-describedby={`${ids.address}-msg`}
            onChange={(e) => {
              supersedePositionRequest();
              setMatches([]);
              onChange({ address: cleanAddress(e.target.value) });
            }}
            onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); void find(); } }} />
          <button type="button" className="om-btn om-btn-secondary" aria-busy={pending === 'lookup' || undefined} disabled={pending === 'lookup'} onClick={() => find()}><ShellIcon name="search" size={16} /> {pending === 'lookup' ? 'Looking on this box…' : 'Find it on this box'}</button>
        </div>
        <p id={`${ids.address}-msg`} className="oms-field-hint">Kept on this box as the place’s address. OneMind never sends it to an outside service.{lookupPlace ? ' The town or city is found on this box, offline.' : ''}</p>
        {offerTown && lookupPlace && (
          <>
            <label htmlFor={ids.town} className="oms-label">Town or city</label>
            <div className="oms-input-row">
              <input id={ids.town} className="oms-input" value={town} maxLength={256} disabled={pending === 'lookup'}
                placeholder="Town, region, country"
                onChange={(e) => { setTown(cleanAddress(e.target.value)); setMatches([]); }}
                onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); if (town.trim()) void find(true); } }} />
              <button type="button" className="om-btn om-btn-secondary" disabled={pending === 'lookup' || !town.trim()} onClick={() => void find(true)}>Find town or city</button>
            </div>
          </>
        )}
        {(matches.length > 1 || (choosingTown && matches.length === 1)) && (
          <div className="oms-place-matches" role="group" aria-label="Places with this name">
            <p className="oms-field-hint">Choose a town centre for the map.</p>
            {matches.map((m) => (
              <button key={`${m.label}:${m.lat},${m.lon}`} type="button" className="om-btn om-btn-ghost"
                aria-pressed={location?.source === 'place' && location.lat === m.lat && location.lon === m.lon}
                onClick={() => { supersedePositionRequest(); pick(m); }}>{m.label}</button>
            ))}
          </div>
        )}
        {matches.length > 0 && credit && <p className="oms-field-hint">{credit}</p>}
      </div>

      <div className="oms-field">
        <label htmlFor={ids.coords} className="oms-label">Coordinates</label>
        <div className="oms-input-row">
          <input id={ids.coords} className="oms-input" value={coords} inputMode="text" autoComplete="off" spellCheck={false}
            placeholder="40.7128, -74.0060" aria-describedby={`${ids.coords}-msg`}
            onChange={(e) => { supersedePositionRequest(); setCoords(e.target.value); }}
            onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); applyCoords(); } }} />
          <button type="button" className="om-btn om-btn-secondary" onClick={applyCoords}><ShellIcon name="globe" size={16} /> Move my map here</button>
        </div>
        <p id={`${ids.coords}-msg`} className="oms-field-hint">Latitude, longitude. A link copied from a map app works too: the numbers are read here, the link is not opened.</p>
      </div>

      {deviceLocation && (
        <div className="oms-device-loc">
          <button type="button" className="om-btn om-btn-ghost" aria-describedby={ids.device} aria-busy={pending === 'device' || undefined} disabled={pending === 'device'} onClick={() => {
            void requestPosition('device', deviceLocation, (p) => {
              const problem = locationProblem(p.lat, p.lon);
              if (problem) setNote({ tone: 'bad', text: problem });
              else place({ lat: Number(p.lat.toFixed(6)), lon: Number(p.lon.toFixed(6)), source: 'device' });
            }, (e) => setNote({ tone: 'bad', text: e instanceof Error ? e.message : 'This device could not find its location.' }));
          }}>
            <ShellIcon name="nodes" size={16} /> {pending === 'device' ? 'Asking this device…' : 'Use this device’s location'}
          </button>
          <p id={ids.device} className="oms-field-hint">{DEVICE_DISCLOSURE}</p>
        </div>
      )}

      <div id={ids.status} role="status">
        {note && <p className={cx('oms-note', `om-tone-${note.tone}`)}><ShellIcon name={note.tone === 'ok' ? 'check' : 'alert'} size={16} /> {note.text}</p>}
      </div>
      {location && (
        <button type="button" className="oms-linkbtn" onClick={() => { supersedePositionRequest(); onChange({ location: undefined }); setCoords(''); setNote(undefined); setMatches([]); }}>
          Clear the position
        </button>
      )}
      <p className="om-hint">Optional. Skip it and the Map starts without a place; you can draw it later.</p>
    </>
  );
}
