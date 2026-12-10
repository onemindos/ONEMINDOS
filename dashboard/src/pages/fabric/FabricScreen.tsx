// SPDX-License-Identifier: Apache-2.0
import { Card, Icon, PageHeader } from '@onemind/ui';
import { useId } from 'react';
import { useHub } from '../../data/hub';
import { formatDate, formatNumber } from '../../i18n';
import { useGateway } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { MODE_LABELS, useHubMode } from '../../shell/modes/hubMode';
import { useSpacesDesktop } from '../../shell/spacesDesktop';
import { connectedNodes, GROUPS, shownOrigins, type Origin, type WireEvent } from './model';
import { useFabricWire, WIRE_LIMIT } from './useFabricWire';
import './fabric.css';

export function FabricScreen() {
  const { enabled } = useSpacesDesktop();
  if (!enabled) return <div className="dash-stack">
    <PageHeader title="Fabric" />
    <Card><p>Turn on the Spaces desktop to open NATS Fabric.</p><a href="/settings/desktop">Desktop settings</a></Card>
  </div>;
  return <FabricPanel />;
}

function FabricPanel() {
  const title = useId();
  const wireTitle = useId();
  const { token, api, mock } = useSignedIn();
  const hub = useHub();
  const mode = useHubMode();
  const modeName = mode?.mode && MODE_LABELS[mode.mode];
  const modeStale = mode?.refreshFailed || hub.freshness === 'stale' || hub.freshness === 'offline';
  const sdk = useGateway(token);
  const wire = useFabricWire(sdk, !mock);
  const summary = usePoll(() => mock ? Promise.resolve(undefined) : api.fabricSummary?.() ?? Promise.resolve(undefined), 15_000);
  const fabric = summary.error ? undefined : summary.data;
  const nodes = connectedNodes(fabric);
  const origins = shownOrigins(wire.rows, nodes);
  const recent = wire.rows[0];
  const recentOrigin = wire.rows.findIndex(row => row.origin);
  const status = wire.stream === 'off' ? 'Fabric needs a real hub.'
    : wire.stream === 'denied' ? 'This account cannot read the live event stream.'
    : wire.stream === 'unavailable' ? 'The hub event stream is unavailable. Showing any events already received.'
    : wire.stream === 'reconnecting' ? 'Event stream disconnected. Reconnecting while showing events already received.'
    : hub.freshness === 'offline' ? 'The hub stopped responding.'
    : hub.freshness === 'stale' ? 'Hub responses are stale. Showing events already received.'
    : wire.stream === 'waiting' ? 'Waiting for the hub’s event stream.'
    : 'Event stream is live. Showing events the hub allows your account to read.';

  return <section className="fabric-panel" aria-labelledby={title}>
    <div className="fabric-heading">
      <Icon name="hub" size={24} />
      <div><h1 id={title}>NATS Fabric</h1><p role="status">{status}</p></div>
    </div>
    <dl className="fabric-stats">
      <div><dt>Hub mode</dt><dd>{modeName ? `${modeName}${modeStale ? ' · last reported' : ''}` : mode?.loading ? 'Reading…' : 'Unavailable'}</dd></div>
      <div><dt>Events received in this view</dt><dd>{wire.stream === 'received' || recent ? formatNumber(wire.count) : 'Unavailable'}</dd></div>
      <div><dt>Linked nodes</dt><dd>{fabric ? formatNumber(nodes.length) : 'Unavailable'}</dd></div>
      <div><dt>Types in recent events</dt><dd>{recent ? formatNumber(new Set(wire.rows.map(row => row.type)).size) : 'Unavailable'}</dd></div>
    </dl>
    <div className="fabric-body">
      <Radial origins={origins} recent={wire.rows[recentOrigin]?.origin} sequence={wire.count - recentOrigin} />
      <section className="fabric-wire" aria-labelledby={wireTitle}>
        <h2 id={wireTitle}>Event wire</h2>
        {wire.gap && <p role="status">The stream restarted. Some events may be missing.</p>}
        {recent ? <ol tabIndex={0} aria-label={`Latest ${WIRE_LIMIT} events`}>
          {wire.rows.map((row, index) => <WireRow key={wire.count - index} row={row} />)}
        </ol> : <p>No events received yet.</p>}
      </section>
    </div>
    <p className="fabric-note">Links show reported node connections and event participants. Broker subscriber counts and latency are unavailable.</p>
  </section>;
}

const CENTRE = { x: 320, y: 174 };

function Radial({ origins, recent, sequence }: { origins: Origin[]; recent?: Origin; sequence: number }) {
  const links = origins.length ? ` · ${origins.map(endpoint => endpoint.label).join(', ')}` : '';
  return <figure className="fabric-radial">
    <svg viewBox="0 0 640 350" role="img" aria-label={`Hub event stream with ${origins.length} shown links${links}`}>
      {[42, 80, 116].map(radius => <circle key={radius} className="fabric-ring" cx={CENTRE.x} cy={CENTRE.y} r={radius} />)}
      {origins.map((endpoint, index) => {
        const angle = -Math.PI / 2 + index * 2 * Math.PI / origins.length;
        const x = CENTRE.x + Math.cos(angle) * 176;
        const y = CENTRE.y + Math.sin(angle) * 116;
        const side = Math.cos(angle) > 0.2 ? 'start' : Math.cos(angle) < -0.2 ? 'end' : 'middle';
        const offset = side === 'start' ? 12 : side === 'end' ? -12 : 0;
        const pulse = recent?.key === endpoint.key;
        return <g key={endpoint.key} className="fabric-endpoint" data-group={endpoint.group} data-legacy={endpoint.legacy || undefined}>
          <title>{GROUPS[endpoint.group]} · {endpoint.label}</title>
          <line x1={CENTRE.x} y1={CENTRE.y} x2={x} y2={y} />
          {pulse && <circle key={sequence} cx={x} cy={y} r={10} className="fabric-pulse" />}
          <circle cx={x} cy={y} r={5} />
          <text x={x + offset} y={y + (side === 'middle' ? (y < CENTRE.y ? -13 : 22) : 4)} textAnchor={side}>
            {endpoint.label.length > 19 ? endpoint.label.slice(0, 18) + '…' : endpoint.label}
          </text>
        </g>;
      })}
      <circle className="fabric-core" cx={CENTRE.x} cy={CENTRE.y} r={37} />
      <text className="fabric-core-title" x={CENTRE.x} y={CENTRE.y - 2} textAnchor="middle">Hub</text>
      <text className="fabric-core-sub" x={CENTRE.x} y={CENTRE.y + 13} textAnchor="middle">Event stream</text>
    </svg>
    <figcaption>
      {Object.entries(GROUPS).filter(([id]) => origins.some(origin => origin.group === id)).map(([id, label]) =>
        <span key={id} data-group={id}><i aria-hidden="true" />{label}</span>)}
      {origins.some(origin => origin.legacy) && <span data-legacy="true"><i aria-hidden="true" />Legacy</span>}
      {!origins.length && <span>No participants or linked nodes reported yet.</span>}
    </figcaption>
  </figure>;
}

function WireRow({ row }: { row: WireEvent }) {
  const time = Date.parse(row.time ?? '');
  return <li data-legacy={row.origin?.legacy || undefined}>
    <div>
      <code>{row.type}</code>
      {Number.isFinite(time) ? <time dateTime={row.time}>{formatDate(new Date(time), { hour: '2-digit', minute: '2-digit', second: '2-digit' })}</time> : null}
    </div>
    {row.subject && <code className="fabric-subject">{row.subject}</code>}
    {(row.origin || row.actor) && <small>{row.origin?.label ?? row.actor}</small>}
  </li>;
}
