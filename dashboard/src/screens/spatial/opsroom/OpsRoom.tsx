// SPDX-License-Identifier: Apache-2.0
/**
 * The spatial operations room (issue #817): read-only windows in an arc around the viewer for system
 * status, the hub's assets and the live event stream (#606, GET /v1/events through @onemind/sdk). The
 * data comes from the dashboard's shared hub poll (useHub) and the session's SDK client: no new
 * backend, no writes, and no action controls (a headset never approves).
 *
 * Windows are DOM panels on a CSS 3D arc, so they work in the headset browser's page view and on a
 * desk. Each one turns, lifts and resizes by its controls, by dragging its title bar or by its corner;
 * the layout is saved only on this device (layout.ts). Lazy-loaded by Spatial.tsx: no three.js here.
 */
import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent, type ReactNode } from 'react';
import { Button, Card } from '@onemind/ui';
import { useHub } from '../../../data/hub';
import { useSignedIn } from '../../../session';
import { DEFAULT_LAYOUT, STEP, TITLES, WINDOWS, loadLayout, moveBy, resizeBy, saveLayout, type Layout, type WindowId } from './layout';

/** The event window keeps the newest events only. */
export const EVENTS_KEPT = 50;
/** Arc radius and the stage's perspective (px): the window straight ahead sits at its natural size. */
const RADIUS = 900;
/** Horizontal drag (px) per degree of turn. */
const PX_PER_DEGREE = 6;

interface SeenEvent { n: number; type: string; at: number }
type StreamState = 'connecting' | 'live' | 'unavailable';

function useLiveEvents() {
  const { api } = useSignedIn();
  const [events, setEvents] = useState<SeenEvent[]>([]);
  const [state, setState] = useState<StreamState>(api.watchEvents ? 'connecting' : 'unavailable');
  useEffect(() => {
    if (!api.watchEvents) { setState('unavailable'); return; }
    const ctrl = new AbortController();
    let n = 0;
    setState('live');
    api.watchEvents(type => {
      const seen = { n: ++n, type, at: Date.now() };
      setEvents(list => [seen, ...list].slice(0, EVENTS_KEPT));
    }, ctrl.signal).then(
      () => { if (!ctrl.signal.aborted) setState('unavailable'); },
      () => { if (!ctrl.signal.aborted) setState('unavailable'); },
    );
    return () => ctrl.abort();
  }, [api]);
  return { events, state };
}

function StatusBody() {
  const hub = useHub();
  const nodes = hub.nodes.data ?? [];
  const online = nodes.filter(n => hub.nodeStatus(n) === 'online').length;
  const waiting = hub.actionList.filter(a => a.state === 'requested' || a.state === 'awaiting_approval').length;
  const inst = hub.instance.data;
  return <dl className="om-facts">
    <div><dt>Hub</dt><dd>{inst?.name ?? 'Loading…'}</dd></div>
    <div><dt>Version</dt><dd>{inst?.version ?? '…'}</dd></div>
    <div><dt>Answers</dt><dd>{hub.freshness}{hub.ageS !== undefined ? ` (${hub.ageS} s old)` : ''}</dd></div>
    <div><dt>Machines online</dt><dd>{hub.nodes.data ? `${online} of ${nodes.length}` : '…'}</dd></div>
    <div><dt>Waiting for an owner</dt><dd>{hub.actions.data ? waiting : '…'}</dd></div>
  </dl>;
}

function AssetsBody() {
  const hub = useHub();
  const nodes = hub.nodes.data, apps = hub.apps.data?.filter(a => a.installed);
  return <>
    <h4>Machines</h4>
    {nodes ? <ul>{nodes.map(n => <li key={n.node_id}><strong>{n.hostname}</strong> · {n.role} · {hub.nodeStatus(n)}</li>)}</ul> : <p>Loading…</p>}
    <h4>Apps</h4>
    {apps ? (apps.length ? <ul>{apps.map(a => <li key={a.id}><strong>{a.name ?? a.id}</strong> · {a.status}</li>)}</ul> : <p>No apps installed.</p>) : <p>Loading…</p>}
  </>;
}

function EventsBody({ events, state }: ReturnType<typeof useLiveEvents>) {
  const line = state === 'unavailable' ? 'This hub has no live event stream right now; the other windows still refresh.'
    : state === 'connecting' ? 'Connecting to the event stream…' : 'Live: new events appear here as the hub reports them.';
  return <>
    <p role="status">{line}</p>
    <ol aria-label="Events, newest first" className="om-opsroom-events">
      {events.map(e => <li key={e.n} data-type={e.type}><code>{e.type}</code> · <time dateTime={new Date(e.at).toISOString()}>{new Date(e.at).toLocaleTimeString()}</time></li>)}
    </ol>
  </>;
}

/** Pointer drag: `onMove` gets the distance from where the drag started, applied to the place it started from. */
function useDrag(onStart: () => void, onMove: (dx: number, dy: number) => void) {
  const start = useRef<{ id: number; x: number; y: number } | null>(null);
  return {
    onPointerDown(e: ReactPointerEvent<HTMLElement>) {
      if ((e.target as HTMLElement).closest('button')) return; // the move and size controls click as usual
      start.current = { id: e.pointerId, x: e.clientX, y: e.clientY };
      onStart();
      e.currentTarget.setPointerCapture?.(e.pointerId);
    },
    onPointerMove(e: ReactPointerEvent<HTMLElement>) {
      const s = start.current;
      const dx = e.clientX - (s?.x ?? 0), dy = e.clientY - (s?.y ?? 0);
      if (s && s.id === e.pointerId && Number.isFinite(dx) && Number.isFinite(dy)) onMove(dx, dy);
    },
    onPointerUp(e: ReactPointerEvent<HTMLElement>) {
      if (start.current?.id === e.pointerId) start.current = null;
    },
    onPointerCancel() { start.current = null; },
  };
}

function RoomWindow({ id, layout, setLayout, children }: { id: WindowId; layout: Layout; setLayout: (f: (l: Layout) => Layout) => void; children: ReactNode }) {
  const p = layout[id], title = TITLES[id];
  const base = useRef(layout);
  const remember = () => { base.current = layout; };
  const drag = useDrag(remember, (dx, dy) => setLayout(() => moveBy(base.current, id, dx / PX_PER_DEGREE, dy)));
  const corner = useDrag(remember, (dx, dy) => setLayout(() => resizeBy(base.current, id, dx, dy)));
  // "Turn left" names "Turn Status left": the window's name goes after the verb.
  const control = (label: string, text: string, f: (l: Layout) => Layout) => {
    const [verb, ...rest] = label.split(' ');
    const name = [verb, title, ...rest].join(' ');
    return <Button size="sm" variant="ghost" aria-label={name} title={name} onClick={() => setLayout(f)}>{text}</Button>;
  };
  return <section
    role="region" aria-label={title} className="om-opsroom-window"
    data-testid={`opsroom-window-${id}`} data-angle={p.angle} data-lift={p.lift} data-width={p.width} data-height={p.height}
    style={{
      position: 'absolute', left: '50%', top: '50%', width: p.width, height: p.height,
      marginLeft: -p.width / 2, marginTop: -p.height / 2 + p.lift,
      transform: `rotateY(${-p.angle}deg) translateZ(${-RADIUS}px)`,
      display: 'flex', flexDirection: 'column', overflow: 'hidden',
      background: 'var(--om-color-surface-raised)', color: 'var(--om-color-text)',
      border: '1px solid var(--om-color-border-strong)', borderRadius: 12,
    }}>
    <header data-testid="opsroom-drag" {...drag}
      style={{ cursor: 'grab', touchAction: 'none', padding: '6px 10px', display: 'flex', alignItems: 'center', gap: 4, borderBottom: '1px solid var(--om-color-border)' }}>
      <h3 style={{ margin: 0, flex: 1, fontSize: '1rem' }}>{title}</h3>
      {control('Turn left', '◀', l => moveBy(l, id, -STEP.angle, 0))}
      {control('Turn right', '▶', l => moveBy(l, id, STEP.angle, 0))}
      {control('Raise', '▲', l => moveBy(l, id, 0, -STEP.lift))}
      {control('Lower', '▼', l => moveBy(l, id, 0, STEP.lift))}
      {control('Narrow', '−', l => resizeBy(l, id, -STEP.size, 0))}
      {control('Widen', '+', l => resizeBy(l, id, STEP.size, 0))}
      {control('Shorten', '⌃', l => resizeBy(l, id, 0, -STEP.size))}
      {control('Lengthen', '⌄', l => resizeBy(l, id, 0, STEP.size))}
    </header>
    <div style={{ flex: 1, overflow: 'auto', padding: '8px 12px' }}>{children}</div>
    <div data-testid="opsroom-resize" aria-hidden="true" {...corner}
      style={{ position: 'absolute', right: 0, bottom: 0, width: 18, height: 18, cursor: 'nwse-resize', touchAction: 'none', background: 'linear-gradient(135deg, transparent 50%, var(--om-color-border-strong) 50%)' }} />
  </section>;
}

export default function OpsRoom() {
  const [initial] = useState(() => loadLayout());
  const [layout, setLayout] = useState<Layout>(initial ?? DEFAULT_LAYOUT);
  const [note, setNote] = useState(initial ? 'Saved layout restored.' : 'Default layout.');
  const live = useLiveEvents();
  const bodies: Record<WindowId, ReactNode> = { status: <StatusBody />, assets: <AssetsBody />, events: <EventsBody {...live} /> };
  const tallest = Math.max(...WINDOWS.map(id => layout[id].height + 2 * Math.abs(layout[id].lift)));
  return <Card title="Operations room" subtitle="Read-only windows around you: status, assets and live events. Turn, lift or resize them, then save the layout on this device.">
    <div className="om-opsroom-stage" style={{ position: 'relative', height: tallest + 40, overflow: 'hidden', perspective: RADIUS }}>
      <div style={{ position: 'absolute', inset: 0, transformStyle: 'preserve-3d', transform: `translateZ(${RADIUS}px)` }}>
        {WINDOWS.map(id => <RoomWindow key={id} id={id} layout={layout} setLayout={setLayout}>{bodies[id]}</RoomWindow>)}
      </div>
    </div>
    <Button onClick={() => setNote(saveLayout(layout) ? 'Layout saved on this device.' : 'This browser keeps nothing, so the layout could not be saved.')}>Save layout</Button>
    <Button variant="ghost" onClick={() => { setLayout(DEFAULT_LAYOUT); setNote('Default layout (not saved yet).'); }}>Reset layout</Button>
    <p role="status">{note}</p>
  </Card>;
}
