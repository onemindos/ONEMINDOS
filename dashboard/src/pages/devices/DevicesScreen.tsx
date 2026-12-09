// SPDX-License-Identifier: Apache-2.0
// Devices (J3): everything that joined through an integration, with what it last reported and its age.
// Read only except one request: asking a device to stop files a physical action that waits in Approvals.
import { useState } from 'react';
import { Link } from 'react-router';
import { Button, Card, EmptyState, PageHeader } from '@onemind/ui';
import { useGateway, viaSdk } from '../../lib/gateway';
import { useSignedIn } from '../../session';
import { Load } from '../parts';
import { IntegrationsCard } from './IntegrationsCard';
import { ageOf, shortAge } from '../map/model';
import { DEVICE_ICON, DEVICE_TYPE_NAME, motionText, useIntegrationDevices, type IntegrationDevice } from '../map/devices';

export function DevicesScreen() {
  const { token, mock, account, principal } = useSignedIn();
  const gateway = useGateway(token);
  const owner = (account ?? principal)?.role === 'owner';
  const devices = useIntegrationDevices();
  const [notice, setNotice] = useState<{ text: string; error?: boolean }>();
  const [pending, setPending] = useState<string>();

  async function stop(d: IntegrationDevice) {
    setPending(d.id);
    setNotice(undefined);
    try {
      await viaSdk(() => gateway.integrationDevices.requestCommand(d.id, 'stop'));
      setNotice({ text: `Stop for ${d.name} is waiting for your approval.` });
    } catch (err) {
      setNotice({ text: err instanceof Error ? err.message : 'Could not ask for a stop.', error: true });
    } finally {
      setPending(undefined);
    }
  }

  if (mock) return <div className="dash-stack"><PageHeader title="Devices" /><p>Sign in to your box to see joined devices.</p></div>;
  return <div className="dash-stack">
    <PageHeader title="Devices" lede="Hardware that joined through an integration." actions={<Link to="/map">Open OneMap</Link>} />
    {notice && <p role={notice.error ? 'alert' : 'status'}>{notice.text}{!notice.error && <> <Link to="/approvals">Open Approvals</Link></>}</p>}
    <Load res={devices} what="joined devices">{(rows) => rows === undefined
      ? <p className="om-note" role="status">This account may not read devices.</p>
      : rows.length === 0
        ? <EmptyState icon="nodes" title="No devices yet"><p>When an integration joins and registers a device, it appears here and on OneMap with its last position.</p></EmptyState>
        : <Card title={`${rows.length} ${rows.length === 1 ? 'device' : 'devices'}`}><ul className="dash-stack">{rows.map((d) => {
          const age = shortAge(ageOf(d.fix?.at ?? d.updated_at, Date.now()));
          return <li key={d.id}>
            <h3><span aria-hidden="true">{DEVICE_ICON[d.type]}</span> {d.name}{d.simulated && <> <span className="dash-map-tag">simulated</span></>}</h3>
            <p>{DEVICE_TYPE_NAME[d.type]} · {d.integration_id} · {motionText(d)} · {age}{d.battery != null && ` · battery ${d.battery}%`}{d.health && ` · ${d.health}`}</p>
            {owner && <Button size="sm" variant="ghost" disabled={pending === d.id} onClick={() => void stop(d)}>Ask it to stop</Button>}
          </li>;
        })}</ul></Card>}</Load>
    <IntegrationsCard />
  </div>;
}
