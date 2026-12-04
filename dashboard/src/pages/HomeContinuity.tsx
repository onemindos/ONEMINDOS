// SPDX-License-Identifier: Apache-2.0
// "Pick up where you left off" on Home (#1661): what your OTHER devices have open now, from
// GET /v1/me/continuity. A pointer only (a kind, a title and an onemind:// address), kept 12 hours, one per device,
// never the contents of a draft. "Share this screen" PUTs this browser's pointer; "Stop sharing" DELETEs it at once.
import { useState } from 'react';
import { Link, useLocation } from 'react-router';
import type { components } from '@onemind/sdk';
import { Button, Card } from '@onemind/ui';
import { useGateway, viaSdk } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { formatAgo, secondsSince } from '../lib/time';
import { uuidv4 } from '../lib/uuid';
import { useSignedIn } from '../session';
import { Load, useRun } from './parts';

type PickUps = components['schemas']['PickUps'];
type Kind = components['schemas']['Pointer']['kind'];

const KEY = 'om.continuity.device';
/** This browser as a continuity device: a random id kept in this browser only. */
export function webDeviceId(): string {
  try {
    const have = localStorage.getItem(KEY);
    if (have && /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/.test(have)) return have;
    const id = `web-${uuidv4().replace(/-/g, '').slice(0, 12)}`;
    localStorage.setItem(KEY, id);
    return id;
  } catch {
    return 'web-this-tab';
  }
}

/** The dashboard screen a pointer can open here; kinds without a screen here show as text only. */
const OPENS: Partial<Record<Kind, string>> = { legacy: '/legacy', map: '/map', space: '/spaces' };

/** The pointer for the screen being viewed: its kind from the path, its address from the path's own segments. */
export function pointerFor(pathname: string, title: string): components['schemas']['Pointer'] {
  const first = pathname.split('/')[1] ?? '';
  const kind: Kind = first === 'legacy' ? 'legacy' : first === 'map' ? 'map' : 'space';
  const segs = pathname.split('/').filter((s) => /^[A-Za-z0-9._~%-]{1,80}$/.test(s) && s !== '.' && s !== '..').slice(0, 4);
  return { kind, link: `onemind://web${segs.map((s) => `/${s}`).join('')}`, title: (title.trim() || 'OneMind').slice(0, 120) };
}

export function HomeContinuity() {
  const { token, mock } = useSignedIn();
  if (mock) return null;
  return <LiveContinuity token={token} />;
}

function LiveContinuity({ token }: { token: string }) {
  const sdk = useGateway(token);
  const run = useRun();
  const here = useLocation();
  const [device] = useState(webDeviceId);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string>();
  const items = usePoll(() => viaSdk(() => sdk.call<PickUps>({ method: 'GET', path: `/v1/me/continuity?device=${encodeURIComponent(device)}` })), 30_000);
  const now = Date.now();

  const share = async () => {
    setBusy(true);
    setNote(undefined);
    const ok = await run(() => viaSdk(() => sdk.call({ method: 'PUT', path: '/v1/me/continuity', body: { device: { id: device, label: 'This browser', kind: 'other' }, pointer: pointerFor(here.pathname, document.title) } })), 'Could not share this screen');
    setBusy(false);
    if (ok) setNote('Your other devices can pick this up for the next 12 hours.');
  };
  const stop = async () => {
    setBusy(true);
    setNote(undefined);
    const ok = await run(async () => { await viaSdk(() => sdk.call({ method: 'DELETE', path: `/v1/me/continuity?device=${encodeURIComponent(device)}` })); return true; }, 'Could not stop sharing');
    setBusy(false);
    if (ok) setNote('This browser no longer shares what it has open.');
  };

  return (
    <Card title="Pick up where you left off" level={2} subtitle="What your other devices have open. Only a pointer is kept, for 12 hours."
      aside={<span className="dash-actions">
        <Button size="sm" variant="ghost" disabled={busy} onClick={() => void share()}>Share this screen</Button>
        <Button size="sm" variant="ghost" disabled={busy} onClick={() => void stop()}>Stop sharing</Button>
      </span>}>
      {note && <p className="om-hint" role="status">{note}</p>}
      <Load res={items} what="Loading your other devices">
        {(v) => v.items.length === 0
          ? <p className="om-hint">None of your other devices has anything open.</p>
          : <ul>{v.items.map((p) => {
            const to = OPENS[p.pointer.kind];
            return <li key={p.device.id}>{to ? <Link to={to}>{p.pointer.title}</Link> : p.pointer.title}{' '}
              <span className="om-hint">on {p.device.label}, {formatAgo(secondsSince(p.updated_at, now))}</span></li>;
          })}</ul>}
      </Load>
    </Card>
  );
}
