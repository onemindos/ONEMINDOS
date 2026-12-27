// SPDX-License-Identifier: Apache-2.0
// Add: the one place to bring something into Fabric. Each kind with the way that exists today. A way that does
// not exist yet is shown and says so; it is not a button.
import { useState } from 'react';
import { Link, useLocation } from 'react-router';
import { Button, Dialog, Icon, PageHeader, QrSvg, type IconName, type PhonePairing } from '@onemind/ui';
import { useNow } from '../../../lib/hooks';
import { useSignedIn } from '../../../session';
import { useShell } from '../../../shell/Shell';
import { AddMachine } from '../../AddMachine';
import { Migrate } from '../../Migrate';
import { partPath } from './parts';

export function FabricAdd() {
  // The addresses from before Fabric was one app are the ways for a computer and for a cluster.
  const { pathname } = useLocation();
  if (pathname !== '/add-machine' && pathname !== '/migrate') return <Choices />;
  return <><p className="fab-more"><Link to={partPath('add')}>Add something else</Link></p>{pathname === '/migrate' ? <Migrate /> : <AddMachine />}</>;
}

type Pairing = { state: 'busy' } | { state: 'code'; code: PhonePairing } | { state: 'none' } | { state: 'error'; message: string };

function Choices() {
  const { api } = useSignedIn();
  const { role } = useShell();
  const [pairing, setPairing] = useState<Pairing>();
  const pair = async () => {
    setPairing({ state: 'busy' });
    let next: Pairing;
    try {
      const code = await api.createPhoneJoinTicket?.();
      next = code ? { state: 'code', code } : { state: 'none' };
    } catch (e) { next = { state: 'error', message: e instanceof Error ? e.message : String(e) }; }
    // Closed while the hub was busy: the code is dropped and never shown.
    setPairing(now => now && next);
  };
  const phone = !api.createPhoneJoinTicket ? 'Not connected yet: this hub makes no code for a phone.' : role !== 'owner' ? 'Only an owner can make the code for a phone.' : undefined;
  return <>
    <PageHeader title="Add" lede="What do you want to add? Nothing joins until an owner says yes." />
    <ul className="fab-ways">
      <Way icon="monitor" name="Computer" text="Make a code, enter it on the other computer, then approve it." to="/add-machine" />
      <Way icon="layers" name="Virtual machine" text="A computer inside this one. Choose its system and its size." to={partPath('virtual-machines')} />
      <Way icon="phone" name="Phone" text="Scan a code with the OneMind app on the phone." onClick={() => void pair()} not={phone} />
      <Way icon="radio" name="Device" text="A sensor, a light or a radio joins through its integration." not="Not connected yet: an integration cannot be added from here." />
      <Way icon="hub" name="Move from a cluster" text="Bring apps and their data from an older Kubernetes cluster." to="/migrate" />
    </ul>
    <p className="fab-more"><Link to={partPath('devices')}>Devices and integrations that joined</Link></p>
    {pairing && <PairPhone pairing={pairing} onAgain={() => void pair()} onClose={() => setPairing(undefined)} />}
  </>;
}

function Way({ icon, name, text, to, onClick, not }: { icon: IconName; name: string; text: string; to?: string; onClick?: () => void; /** Why this way is not open. */ not?: string }) {
  const inside = <><span className="fab-dot"><Icon name={icon} size={22} /></span><span><strong>{name}</strong><small>{text}</small>{not && <em>{not}</em>}</span></>;
  return <li>{not ? <div className="fab-way" data-off>{inside}</div> : to ? <Link className="fab-way" to={to}>{inside}</Link> : <button type="button" className="fab-way" onClick={onClick}>{inside}</button>}</li>;
}

function PairPhone({ pairing, onAgain, onClose }: { pairing: Pairing; onAgain: () => void; onClose: () => void }) {
  const now = useNow(1_000);
  const code = pairing.state === 'code' ? pairing.code : undefined;
  const over = !!code && Date.parse(code.expiresAt) <= now;
  return <Dialog open onClose={onClose} title="Add a phone" actions={<Button onClick={onClose}>{code && !over ? 'Done' : 'Close'}</Button>}>
    {pairing.state === 'busy' && <p role="status">Making a code…</p>}
    {pairing.state === 'none' && <p role="status">Not connected yet: this hub makes no code for a phone.</p>}
    {(pairing.state === 'error' || over) && <p role="alert">{over ? 'This code is over.' : `The hub could not make a code: ${(pairing as { message: string }).message}`} <Button size="sm" onClick={onAgain}>Make a new one</Button></p>}
    {code && !over && <div className="om-net-ticket">
      <QrSvg text={code.payload} label="Phone pairing QR code" />
      <div className="om-net-ticket-body">
        <p>In the OneMind app on the phone, choose Pair with your box and scan this. Then sign in there.</p>
        <p className="om-net-bigcode"><code>{code.code}</code></p>
        <details><summary>Pairing text</summary><code className="om-net-pairing-text">{code.payload}</code></details>
      </div>
    </div>}
  </Dialog>;
}
