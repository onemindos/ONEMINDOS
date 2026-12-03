// SPDX-License-Identifier: Apache-2.0
// Settings > About, Location (I2): where the box is, from GET /v1/system/position (the gateway reads gpsd on the
// box, which udev starts when a USB GNSS receiver is plugged in). Read only: nothing is ever sent to the receiver,
// and a box without a receiver or without a fix shows no coordinates, never an old or guessed position.
import { Card, StatusPill, type Tone } from '@onemind/ui';
import type { BoxPosition } from '../api/client';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';

function coord(v: number, pos: string, neg: string) {
  return `${Math.abs(v).toFixed(5)}° ${v >= 0 ? pos : neg}`;
}

function state(d: BoxPosition): { tone: Tone; label: string; hint: string } {
  if (!d.present) return { tone: 'neutral', label: 'No GNSS receiver', hint: 'Plug a USB GNSS (GPS) receiver into the box: it is found by itself, and the box then knows where it is.' };
  if (d.fix === 'none') return { tone: 'warn', label: 'Searching', hint: 'The receiver has no position yet. Give it a few minutes with a clear view of the sky.' };
  return { tone: 'ok', label: d.fix === '3d' ? 'Position (3D fix)' : 'Position (2D fix)', hint: 'Read from the receiver plugged into this box.' };
}

export function PositionCard() {
  const { api } = useSignedIn();
  const pos = usePoll(async () => (api.position ? api.position() : Promise.reject(new Error('unsupported'))), 15_000);

  let body;
  if (!api.position) body = <p className="om-hint">Demo mode has no GNSS receiver. A real hub shows its own position here.</p>;
  else if (pos.error?.status === 403) body = <p className="om-hint">Location details are not available for your account.</p>;
  else if (!pos.data) body = <p className="om-hint">{pos.error ? `Could not read the position: ${pos.error.message}` : 'Loading the position…'}</p>;
  else {
    const d = pos.data;
    const s = state(d);
    const facts: [string, string][] = [];
    if (d.latitude != null && d.longitude != null) {
      facts.push(['Latitude', coord(d.latitude, 'N', 'S')], ['Longitude', coord(d.longitude, 'E', 'W')]);
    }
    if (d.altitude_m != null) facts.push(['Altitude', `${Math.round(d.altitude_m)} m`]);
    if (d.accuracy_m != null) facts.push(['Accuracy', `about ${Math.round(d.accuracy_m)} m`]);
    if (d.satellites_used != null) facts.push(['Satellites', d.satellites_seen != null ? `${d.satellites_used} of ${d.satellites_seen} in use` : `${d.satellites_used} in use`]);
    if (d.receiver) facts.push(['Receiver', d.receiver]);
    body = (
      <>
        <p role="status"><StatusPill tone={s.tone} label={s.label} /></p>
        <p className="om-hint">{s.hint}</p>
        {facts.length > 0 && (
          <dl className="om-facts">
            {facts.map(([k, v]) => (
              <div key={k}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
        )}
      </>
    );
  }
  return <Card title="Location">{body}</Card>;
}
