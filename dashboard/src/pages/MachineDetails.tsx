// SPDX-License-Identifier: Apache-2.0
// Machine details (a dialog on the Machines screen): one machine read fresh from GET /v1/machines/{name}, and the USB
// devices and graphics cards of its box with who holds each, from GET /v1/machines/{name}/devices. Read-only: giving a
// machine a device is a request in Approvals and takes effect the next time the machine starts.
import { Button, Dialog, StatusPill } from '@onemind/ui';
import type { components } from '@onemind/sdk';
import { useGateway, viaSdk } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { Load } from './parts';

type Devices = components['schemas']['MachineDevices'];

export function MachineDetails({ name, onClose }: { name?: string; onClose: () => void }) {
  return <Dialog open={!!name} title={`Details of ${name ?? ''}`} onClose={onClose} actions={<Button variant="ghost" onClick={onClose}>Close</Button>}>
    {name && <Body key={name} name={name} />}
  </Dialog>;
}

function Body({ name }: { name: string }) {
  const { token } = useSignedIn();
  const sdk = useGateway(token);
  const enc = encodeURIComponent(name);
  const row = usePoll(() => viaSdk(() => sdk.call<Record<string, unknown>>({ method: 'GET', path: `/v1/machines/${enc}` })), 0);
  const devices = usePoll(() => viaSdk(() => sdk.call<Devices>({ method: 'GET', path: `/v1/machines/${enc}/devices` })), 0);
  const num = (v: unknown) => (typeof v === 'number' ? v : undefined);
  return <>
    <Load res={row} what="Loading the machine">{(m) => <dl className="om-facts">
      <div><dt>State</dt><dd>{typeof m.state === 'string' ? m.state.replace(/_/g, ' ') : 'Not reported'}</dd></div>
      <div><dt>Memory</dt><dd>{num(m.ram_mb) !== undefined ? `${m.ram_mb} MB` : 'Not reported'}</dd></div>
      <div><dt>Cores</dt><dd>{num(m.cpus) ?? 'Not reported'}</dd></div>
      <div><dt>Disk</dt><dd>{num(m.disk_gb) !== undefined ? `${m.disk_gb} GB` : 'Not reported'}</dd></div>
      <div><dt>Created</dt><dd>{typeof m.created_at === 'string' ? m.created_at : 'Not reported'}</dd></div>
    </dl>}</Load>
    <h4>Devices</h4>
    <Load res={devices} what="Looking for devices">{(d) => <>
      {!d.iommu && <p className="om-note om-tone-warn" role="status">This box runs without an IOMMU (VT-d or AMD-Vi), so no device can be given to a machine.</p>}
      {d.devices.length === 0 ? <p>No USB devices or graphics cards were found on the box.</p> : <ul aria-label="Devices">{d.devices.map((x) => <li key={`${x.kind}:${x.device}`}>
        <strong>{[x.vendor, x.model].filter(Boolean).join(' ') || (x.kind === 'gpu' ? 'Graphics card' : 'USB device')}</strong>{' '}
        <StatusPill tone={x.granted_to === name ? 'ok' : x.granted_to ? 'info' : x.refusal ? 'warn' : 'neutral'}
          label={x.granted_to === name ? 'Given to this machine' : x.granted_to ? `Given to ${x.granted_to}` : x.refusal ? 'Cannot be given' : 'Free'} />
        {x.refusal && <p className="om-hint">{x.refusal.message}</p>}
        {x.busy && !x.granted_to && <p className="om-hint">The box is using it, so giving it away needs an owner's confirmation.</p>}
      </li>)}</ul>}
      <p className="om-hint">A change to devices applies the next time the machine starts.</p>
    </>}</Load>
  </>;
}
