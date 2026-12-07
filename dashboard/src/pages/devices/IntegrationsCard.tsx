// SPDX-License-Identifier: Apache-2.0
// The integrations that joined this box and the devices each one brought (GET /v1/integrations and
// GET /v1/integrations/devices, #1232). Read only: devices are asked to do things from the list above or from OneMap.
import { useState } from 'react';
import { Button, Card, StatusPill } from '@onemind/ui';
import type { components } from '@onemind/sdk';
import { useGateway } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { Load } from '../parts';
import { asApiError } from '../records';
import { ageOf, shortAge } from '../map/model';

type Integration = components['schemas']['IntegrationView'];
type Device = components['schemas']['DeviceView'];

export function IntegrationsCard() {
  const { token, mock } = useSignedIn();
  if (mock) return null;
  return <Live token={token} />;
}

function Live({ token }: { token: string }) {
  const sdk = useGateway(token);
  const list = usePoll(() => sdk.call<Integration[]>({ method: 'GET', path: '/v1/integrations' }).catch((e) => { throw asApiError(e); }), 30_000);
  const [open, setOpen] = useState<string>();
  // An account that may not read integrations (403), or a hub without the route (404), simply has no such card.
  if (list.error && (list.error.status === 403 || list.error.status === 404)) return null;
  return <Card title="Integrations" subtitle="Each integration connects one kind of hardware or service to your box.">
    <Load res={list} what="integrations">{(rows) => rows.length === 0
      ? <p className="om-hint">No integration has joined yet. When one does, it appears here with the devices it brought.</p>
      : <ul className="dash-list" aria-label="Integrations">{rows.map((i) => <li key={i.id}>
        <div className="dash-actions">
          <strong>{i.name}</strong>
          {i.simulated && <StatusPill tone="warn" label="Simulated" />}
          <span className="om-hint">{i.devices} {i.devices === 1 ? 'device' : 'devices'}</span>
          {i.devices > 0 && <Button size="sm" variant="ghost" aria-expanded={open === i.id} aria-label={`${open === i.id ? 'Hide' : 'Show'} the devices of ${i.name}`} onClick={() => setOpen(open === i.id ? undefined : i.id)}>{open === i.id ? 'Hide devices' : 'Show devices'}</Button>}
        </div>
        {open === i.id && <IntegrationDevices sdk={sdk} id={i.id} name={i.name} />}
      </li>)}</ul>}</Load>
  </Card>;
}

function IntegrationDevices({ sdk, id, name }: { sdk: ReturnType<typeof useGateway>; id: string; name: string }) {
  const all = usePoll(() => sdk.call<Device[]>({ method: 'GET', path: '/v1/integrations/devices' }).catch((e) => { throw asApiError(e); }), 30_000);
  return <Load res={all} what="devices">{(rows) => {
    const mine = rows.filter((d) => d.integration === id);
    return mine.length === 0 ? <p className="om-hint">{name} has no device registered right now.</p> : <ul aria-label={`Devices of ${name}`}>{mine.map((d) => <li key={d.id}>
      <strong>{d.name}</strong>{d.simulated && <> <StatusPill tone="warn" label="Simulated" /></>}
      <span className="om-hint"> · {d.state ?? 'state not reported'}{d.battery != null ? ` · battery ${Math.round(d.battery)}%` : ''}{d.last_seen ? ` · seen ${shortAge(ageOf(d.last_seen, Date.now()))} ago` : ''}{d.commands.length > 0 ? ` · can ${d.commands.join(', ')}` : ''}</span>
    </li>)}</ul>;
  }}</Load>;
}
