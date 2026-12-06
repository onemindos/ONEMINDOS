// SPDX-License-Identifier: Apache-2.0
// The setup map: it starts empty, and each answer adds one honest thing to it. Naming the place draws
// the survey grid, contours and the box (the signature beat, once per visit; Replay plays it again,
// Escape finishes it). Giving the place a position moves the map there. The approval rule puts a ring
// around the box; the first Space, when its place is this site, outlines the place; picked apps wait
// under it; a backup choice draws a dashed line out.
// Everything is drawn from props first, then animated, so finishing or skipping a beat shows the same
// picture (HANDBACK O3). Only transform, opacity and stroke-dashoffset move; at most 9 at once.
import { useCallback, useEffect, useId, useRef, useState } from 'react';
import { animate, useReducedMotion } from '../../motion';
import { formatLocation, type PlaceLocation } from './location';
import { reachSentence, type BasemapPin, type ReachStatus, type SetupBasemap } from './live';

export interface SetupMapProps {
  boxName: string;
  timeZone: string;
  placeName?: string;
  address?: string;
  location?: PlaceLocation;
  /** The place has been named: the grid, contours and box are on the map. */
  drawn?: boolean;
  /** Bump to play the signature beat (the map draws itself). */
  play?: number;
  /** The first Space's name, when its place is this site: a dashed outline around the place. */
  space?: string;
  /** The approval rule has been seen: the ring around the box. */
  approvals?: boolean;
  /** Install requests waiting for the owner, one tile each (at most 6 drawn). */
  waiting?: number;
  /** A backup destination was chosen (an intention; nothing is backed up yet). */
  backup?: boolean;
  /** Show the Replay control. */
  ready?: boolean;
  /** A phone has paired (the box saw its one-time code used): its pin joins the map. */
  phone?: boolean;
  /** Where the paired phone said it is (shared with permission). Without it the phone pin sits at the box, labelled so. */
  phoneAt?: { lat: number; lon: number };
  /** Where "Add map data" goes when the box's map tiles cannot be read. */
  mapDataHref?: string;
  /** Reach from anywhere as the box reports it, once the owner has seen that step. */
  reach?: ReachStatus;
  /** The host's real map (MapLibre over the box's PMTiles). Without it, or without tiles, the drawn map shows. */
  basemap?: SetupBasemap;
}

const SOURCE: Record<PlaceLocation['source'], string> = {
  typed: 'from coordinates you typed',
  link: 'from a map link you pasted',
  device: 'from this device’s location',
  place: 'the town centre, found on this box',
};

/** Said on the map when the phone has not shared a position: it is drawn at the box, not where it is. */
export const PHONE_AT_BOX = 'Your phone (shown at the box: it has not shared its position)';

const EASE_DRAW = 'cubic-bezier(.45,0,.2,1)';
const EASE_ENTER = 'cubic-bezier(.2,0,0,1)';

export function SetupMap({ boxName, timeZone, placeName = '', address = '', location, drawn = true, play = 0, space, approvals = false, waiting = 0, backup = false, ready = false, phone = false, phoneAt, mapDataHref = '/map?data=1', reach, basemap }: SetupMapProps) {
  const [base, setBase] = useState<'real' | 'stand-in'>();
  const onStatus = useCallback((s: 'real' | 'stand-in') => setBase(s), []);
  const [replays, setReplays] = useState(0);
  const reduced = useReducedMotion();
  const map = useRef<SVGSVGElement>(null);
  const clipId = useId();
  const beat = play + replays;
  const where = location ? `${location.lat},${location.lon}` : '';
  const lastWhere = useRef(where);
  const beatRun = useRef<Array<Animation | undefined>>([]);

  // The signature: the grid fades in, four contours draw, the box settles, one ring. Colours stay tokens,
  // so the grid is not revealed through a luminance mask (that would need a literal white).
  useEffect(() => {
    if (!beat || !map.current || !drawn) return;
    const svg = map.current;
    const run: Array<Animation | undefined> = [];
    const grid = svg.querySelector('[data-map-grid]');
    if (grid) run.push(animate(grid, [{ opacity: 0 }, { opacity: 1 }], { duration: 620, easing: EASE_DRAW, fill: 'backwards' }, reduced));
    svg.querySelectorAll('[data-map-draw]').forEach((path, order) => {
      run.push(animate(path, [{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], { duration: 900, delay: 260 + order * 90, easing: EASE_DRAW, fill: 'backwards' }, reduced));
    });
    const pin = svg.querySelector('[data-map-pin]');
    if (pin) run.push(animate(pin, [{ opacity: 0, transform: 'translateY(-14px)' }, { opacity: 1, transform: 'none' }], { duration: 240, delay: 1000, easing: EASE_ENTER, fill: 'backwards' }, reduced));
    const ring = svg.querySelector('[data-map-ring]');
    if (ring) run.push(animate(ring, [{ opacity: 0 }, { opacity: 1 }], { duration: 240, delay: 1180, fill: 'backwards' }, reduced));
    beatRun.current = run;
    return () => run.forEach((a) => a?.cancel());
  }, [beat, drawn, reduced]);

  // A new position: the whole map slides in from the direction of travel and the box settles on it.
  useEffect(() => {
    if (!map.current || where === lastWhere.current) return;
    const before = lastWhere.current;
    lastWhere.current = where;
    if (!where) return;
    const [lat0, lon0] = before ? before.split(',').map(Number) : [0, 0];
    const [lat1, lon1] = where.split(',').map(Number);
    const angle = Math.atan2((lat1 ?? 0) - (lat0 ?? 0), (lon1 ?? 0) - (lon0 ?? 0));
    const dx = Math.round(Math.cos(angle) * 48);
    const dy = Math.round(-Math.sin(angle) * 48);
    // A position given while the map is still drawing: the drawing finishes first, so at most the two
    // movements below run (the animation cap holds).
    beatRun.current.forEach((a) => a?.finish());
    beatRun.current = [];
    const pan = map.current.querySelector('[data-map-pan]');
    const pin = map.current.querySelector('[data-map-pin]');
    const run = [
      pan && animate(pan, [{ transform: `translate(${dx}px, ${dy}px)`, opacity: 0.4 }, { transform: 'none', opacity: 1 }], { duration: 620, easing: EASE_DRAW }, reduced),
      pin && animate(pin, [{ opacity: 0, transform: 'translateY(-12px)' }, { opacity: 1, transform: 'none' }], { duration: 240, delay: 520, easing: EASE_ENTER, fill: 'backwards' }, reduced),
    ];
    return () => run.forEach((a) => a?.cancel());
  }, [where, reduced]);

  // The first Space arrives as one fade (motion.enter, opacity only), never during the signature beat.
  const hasSpace = !!space;
  useEffect(() => {
    const outline = hasSpace && map.current?.querySelector('[data-map-space]');
    if (!outline) return;
    const run = animate(outline, [{ opacity: 0 }, { opacity: 1 }], { duration: 240, delay: 120, easing: 'linear', fill: 'backwards' }, reduced);
    return () => run?.cancel();
  }, [hasSpace, reduced]);

  // A paired phone arrives as one settle (motion.settle), only when it really pairs while this map is open.
  useEffect(() => {
    const pin = phone && map.current?.querySelector('[data-map-phone]');
    if (!pin) return;
    const run = animate(pin, [{ opacity: 0, transform: 'translateY(-10px)' }, { opacity: 1, transform: 'none' }], { duration: 240, easing: EASE_ENTER, fill: 'backwards' }, reduced);
    return () => run?.cancel();
  }, [phone, reduced]);

  const tiles = Math.min(waiting, 6);
  const pins: BasemapPin[] = [
    ...(location && drawn ? [{ id: 'box', kind: 'box' as const, label: boxName || 'This box' }] : []),
    ...(location && space ? [{ id: 'space', kind: 'space' as const, label: space }] : []),
    ...(phone && phoneAt ? [{ id: 'phone', kind: 'phone' as const, label: 'Your phone, where it said it is', at: phoneAt }]
      : phone && location ? [{ id: 'phone', kind: 'phone' as const, label: PHONE_AT_BOX }] : []),
  ];
  const reachFact = reachSentence(reach);
  const facts = [
    drawn && `${boxName || 'Your box'}, this box`,
    location && `${placeName.trim() || 'Your place'} at ${formatLocation(location)}`,
    space && `${space}, your first Space, covers this place`,
    approvals && 'A ring around the box: AI can ask, only you approve',
    waiting > 0 && `${waiting} install ${waiting === 1 ? 'request' : 'requests'} waiting for you`,
    backup && 'Backups: a destination chosen, not set up yet',
    phone && (phoneAt ? `Your phone paired with this box, at ${formatLocation(phoneAt)} (the position it shared)` : 'Your phone paired with this box. It has not shared its position, so it is shown at the box'),
    reachFact,
  ].filter((x): x is string => !!x);

  return (
    <figure className="oms-setup-map" data-drawn={drawn || undefined} data-basemap={base}>
      {(() => { const drawing = (
      <svg ref={map} aria-hidden="true" viewBox="0 0 320 160" fill="none">
        <defs>
          <clipPath id={clipId}><rect width="320" height="160" rx="16" /></clipPath>
        </defs>
        <g clipPath={`url(#${clipId})`}>
          {drawn ? (
            <g data-map-pan="">
              <path data-map-grid="" className="oms-setup-map-grid" d="M0 40h320M0 80h320M0 120h320M40 0v160M80 0v160M120 0v160M160 0v160M200 0v160M240 0v160M280 0v160" />
              <g className="oms-setup-map-contours">
                <path data-map-draw="" pathLength="1" d="M-10 114C52 139 70 30 132 38s64 72 117 54 57-85 93-56" />
                <path data-map-draw="" pathLength="1" d="M-14 128C50 158 77 45 128 51s66 79 124 56 60-94 92-60" />
                <path data-map-draw="" pathLength="1" d="M-20 142C53 172 82 58 128 65s68 76 127 52 60-89 89-58" />
                <path data-map-draw="" pathLength="1" d="M-24 155C52 185 93 74 128 79s66 69 131 50 62-87 85-62" />
              </g>
              {space && <rect data-map-space="" className="oms-setup-map-space" x="116" y="50" width="92" height="66" rx="10" />}
              {backup && <g className="oms-setup-map-backup"><path d="M168 85H262" /><rect x="262" y="77" width="16" height="16" rx="3" /></g>}
              {phone && <circle data-map-phone="" className="oms-setup-map-phone" cx="196" cy="68" r="4.5" />}
              {approvals && <circle className="oms-setup-map-gate" cx="162" cy="85" r="32" />}
              <circle data-map-ring="" className="oms-setup-map-ring" cx="162" cy="85" r="20" />
              <circle data-map-pin="" className="oms-setup-map-pin" cx="162" cy="85" r="6" />
              {Array.from({ length: tiles }, (_, i) => (
                <rect key={i} className="oms-setup-map-tile" x={162 - (tiles * 12 - 4) / 2 + i * 12} y="124" width="8" height="8" rx="2" />
              ))}
            </g>
          ) : (
            <circle className="oms-setup-map-empty" cx="162" cy="85" r="5" />
          )}
        </g>
      </svg>
      );
      // The tiles could not be read: an intentional card with the way to fix it, never a faint drawing posing as a map.
      const unavailable = (
        <div className="oms-setup-map-unavailable" role="status">
          <strong>The map could not load</strong>
          <span>This box could not read its map tiles. Your answers are kept; the map shows them once it has map data.</span>
          <a className="om-btn om-btn-secondary" href={mapDataHref}>Add map data</a>
        </div>
      );
      return basemap ? <div className="oms-setup-map-base">{basemap({ location, pins, reduced, fallback: base === 'stand-in' ? unavailable : drawing, onStatus })}</div> : drawing; })()}
      <figcaption>
        <span>{base === 'real' ? 'Your map, from the offline tiles on this box' : base === 'stand-in' ? 'No map: this box could not read its map tiles' : 'Asset map preview, planned'}</span>
        <strong>{placeName.trim() || boxName || 'Your map starts empty'}</strong>
        {address.trim() && <span>{address.trim()}</span>}
        {location ? <span>{location.source === 'place' && location.label ? `${location.label} · ` : ''}{formatLocation(location)} · {SOURCE[location.source]}</span> : <span>{timeZone.replaceAll('_', ' ')}</span>}
      </figcaption>
      {facts.length > 0 && (
        <ul className="om-visually-hidden" aria-label="On your map">
          {facts.map((f) => <li key={f}>{f}</li>)}
        </ul>
      )}
      {ready && drawn && <button type="button" className="om-btn om-btn-ghost" onClick={() => setReplays((run) => run + 1)}>
        {beat ? 'Replay' : 'Draw my map'}
      </button>}
    </figure>
  );
}
