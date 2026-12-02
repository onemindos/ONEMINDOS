// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { Link } from 'react-router';
import { uuid4, type components } from '@onemind/sdk';
import { Button, Card, PageHeader } from '@onemind/ui';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load } from '../../pages/parts';
import { useSignedIn } from '../../session';

type FindView = components['schemas']['FindView'];
type FindDevice = components['schemas']['FindDevice'];
type Action = components['schemas']['Action'];

export function useFindDevices() {
  const { token, mock, account, principal } = useSignedIn();
  const enabled = !mock && (account ?? principal)?.role === 'owner';
  const gateway = useGateway(token);
  const view = usePoll(() => enabled
    ? viaSdk(() => gateway.call<FindView>({ method: 'GET', path: '/v1/find' }))
    : Promise.resolve(undefined), enabled ? 15_000 : 0);
  return { enabled, view, gateway };
}

export default function FindScreen() {
  const { enabled, view, gateway } = useFindDevices();
  const [pending, setPending] = useState<string>();
  const [notice, setNotice] = useState<{ message: string; error?: boolean; action?: string }>();
  const request = async (device: FindDevice) => {
    setPending(device.id);
    setNotice(undefined);
    try {
      const action = await viaSdk(() => gateway.call<Action>({
        method: 'POST', path: `/v1/find/devices/${encodeURIComponent(device.id)}/ring`,
        headers: { 'Idempotency-Key': uuid4() },
      }));
      setNotice({ message: `Sound request for ${device.label} is waiting for approval.`, action: action.id });
    } catch (err) {
      setNotice({ message: err instanceof Error ? err.message : 'Could not request a sound.', error: true });
    } finally {
      setPending(undefined);
    }
  };

  return <div className="dash-stack">
    <PageHeader title="Find" actions={<Link to="/map">Open OneMap</Link>} />
    {!enabled ? <p>Sign in to your box as an owner to use Find.</p> : <Card title="My devices">
      {notice && <p role={notice.error ? 'alert' : 'status'}>{notice.message}{notice.action && <> <Link to="/approvals">Open Approvals</Link></>}</p>}
      <Load res={view} what="your paired devices">{(data) => data && (data.devices.length ?
        <ul className="dash-stack">{data.devices.map((device) => <li key={device.id}>
          <h3>{device.label}{device.current && ' (this device)'}</h3>
          <p>Last seen {device.last_seen_at ? new Date(device.last_seen_at).toLocaleString() : 'time unknown'}</p>
          {device.location ? <p>
            {device.location.latitude.toFixed(5)}, {device.location.longitude.toFixed(5)}
            {' · Shared '}{new Date(device.location.recorded_at).toLocaleString()}
          </p>
            : <p>{device.location_enabled ? 'No location shared yet.' : 'Location sharing is off.'}</p>}
          <Button disabled={pending !== undefined || !device.ring_available} onClick={() => void request(device)}>
            Request a sound
          </Button>
          {!device.ring_available && <p>Turn on sound requests from Find on the phone.</p>}
        </li>)}</ul> : <p>No devices are paired yet.</p>)}</Load>
      <p>Approved sound requests appear while Find is open on the phone.</p>
    </Card>}
  </div>;
}
