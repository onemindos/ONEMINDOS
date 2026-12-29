// SPDX-License-Identifier: Apache-2.0
import { useState, type FormEvent } from 'react';
import { Link } from 'react-router';
import { OneMindError, type OneMind, type components } from '@onemind/sdk';
import { Button, Card } from '@onemind/ui';
import { useNow, usePoll } from '../lib/hooks';
import { uuidv4 } from '../lib/uuid';
import { href } from '../shell/routes';

type Network = components['schemas']['WiFiNetwork'];
type Change = components['schemas']['WiFiChange'];
type Zone = NonNullable<Network['zone']>;

function message(error: unknown) {
  return error instanceof OneMindError ? error.message : 'The hub could not be reached. Check the current connection and try again.';
}

function strength(value: number) {
  if (value >= 75) return 'Strong';
  if (value >= 50) return 'Good';
  if (value >= 25) return 'Weak';
  return 'Very weak';
}

function JoinForm({ client, network, onCancel, onFiled }: {
  client: OneMind; network: Network; onCancel: () => void; onFiled: (id: string) => void;
}) {
  const [zone, setZone] = useState<Zone | ''>(network.zone ?? '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const zoneSupported = !!zone && !!network.join_zones?.includes(zone);
  const needsPassword = network.security !== 'open' && !network.profile;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (network.security === 'unsupported' || !zoneSupported || busy) return;
    const field = event.currentTarget.elements.namedItem('wifi-password') as HTMLInputElement | null;
    const password = field?.value;
    if (field) field.value = '';
    setBusy(true);
    setError('');
    try {
      const action = await client.network.joinWifi({
        interface: network.interface, ap: network.ap, name: network.name, security: network.security,
        profile: network.profile, zone, password, idempotency_key: uuidv4(),
      });
      onFiled(action.id);
    } catch (error) {
      setError(message(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} autoComplete="off">
      <p>This may interrupt the hub’s current connection. Your passkey is required after you submit this request.</p>
      {network.security === 'open' && <p>This network has no password. Nearby people may see unencrypted traffic.</p>}
      {needsPassword && zoneSupported && <p>
        <label>Wi-Fi password <input name="wifi-password" type="password" autoComplete="off" minLength={network.security === 'sae' ? 1 : 8} maxLength={64} required /></label>
      </p>}
      {network.profile ? <p>This connection is saved as {zone}.</p> :
        <p><label>Where are you connecting? <select value={zone} required onChange={(event) => setZone(event.target.value as Zone | '')}>
          <option value="">Choose the network’s location</option>
          <option value="home" disabled={!network.join_zones?.includes('home')}>Home, on a trusted network</option>
          <option value="away" disabled={!network.join_zones?.includes('away')}>Away, keep local access closed</option>
        </select></label></p>}
      <Button type="submit" disabled={busy || !zoneSupported}>Request {network.profile ? 'reconnect' : 'join'}</Button>{' '}
      <Button type="button" onClick={onCancel}>Cancel</Button>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}

const resultText: Record<Exclude<Change['result'], 'pending_confirmation'>, string> = {
  connected: 'Connected. The saved profile can reconnect when this network is in reach.',
  connected_unsaved: 'Connected for now. The profile could not be saved. Check the network before disconnecting.',
  observing: 'The current Wi-Fi state is uncertain. OneMind is checking again. Keeping the trial is unavailable.',
  connection_unverified: 'The last kept connection could not be checked. Refresh Wi-Fi status.',
  connection_lost: 'The Wi-Fi connection is no longer verified. Refresh Connections before retrying.',
  recovering: 'OneMind has not verified the previous connection. Refresh Wi-Fi status to check recovery.',
  previous_verified: 'The previous Wi-Fi connection is active again and its firewall zone has been verified.',
  rolled_back: 'The previous connection state has returned. Refresh and try again when ready.',
  recovery_unverified: 'The previous connection could not be verified. Use the box screen or a cable and check Connections.',
};

function Trial({ client, change, reload }: { client: OneMind; change: Change; reload: () => Promise<void> }) {
  const now = useNow();
  const left = Math.max(0, Math.ceil((Date.parse(change.deadline) - now) / 1000));
  const [attested, setAttested] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function keep() {
    setBusy(true);
    setError('');
    try {
      await client.network.keepWifi(change.action_id);
    } catch (error) {
      setError(message(error));
    } finally {
      await reload();
      setBusy(false);
    }
  }

  if (change.result !== 'pending_confirmation') return <p role="status">{resultText[change.result]}</p>;
  return (
    <div>
      <p role="status">
        {left > 0 ? <>Connected to <bdi>{change.name}</bdi>. The previous connection returns in {left} s unless you confirm.</> :
          'The confirmation time ended. Refresh Connections to read back the previous connection.'}
      </p>
      {!change.can_keep ? <p>OneMind has no verified path from another device on this Wi-Fi connection. Keeping the trial is unavailable.</p> : <>
      <p>OneMind verified a separate device on this Wi-Fi connection. Wi-Fi address: <strong>{change.address}</strong>.</p>
      <p><label><input type="checkbox" checked={attested} onChange={(event) => setAttested(event.target.checked)} /> I verified the hub from another device.</label></p>
      <Button disabled={!attested || !left || busy} onClick={() => void keep()}>Keep Wi-Fi connection</Button>
      </>}
      {error && <p role="alert">{error}</p>}
    </div>
  );
}

export function WiFiConnections({ client }: { client: OneMind }) {
  const view = usePoll(() => client.network.wifi(), 8_000);
  const [selected, select] = useState<Network | null>(null);
  const [request, setRequest] = useState('');
  const [scanError, setScanError] = useState('');
  const [scanning, setScanning] = useState(false);
  const change = view.error ? undefined : view.data?.change;
  const selectable = !view.error && view.data?.can_join && !view.data.recovery_pending && change?.result !== 'pending_confirmation';
  const currentSelection = selectable && selected && view.data?.networks?.find(
    n => n.ap === selected.ap && n.interface === selected.interface && n.name === selected.name &&
      n.security === selected.security && n.profile === selected.profile && n.zone === selected.zone && !n.connected && n.join_zones?.length,
  );
  const trialStarted = change?.action_id === request &&
    ['pending_confirmation', 'connected', 'connected_unsaved'].includes(change.result);
  const ordered = [...(view.data?.networks ?? [])].sort((a, b) =>
    Number(b.connected) - Number(a.connected) || Number(Boolean(b.profile)) - Number(Boolean(a.profile)) || b.strength - a.strength);
  const unique = new Map<string, Network>();
  for (const network of ordered) {
    const key = JSON.stringify([network.interface, network.name, network.security]);
    if (!unique.has(key)) unique.set(key, network);
  }

  async function scan() {
    setScanning(true);
    setScanError('');
    try {
      const scanned = await client.network.wifi(true);
      if (scanned.scan_fresh === false) setScanError('No fresh scan arrived in time. Showing the last results.');
      await view.reload();
    } catch (error) {
      setScanError(message(error));
    } finally {
      setScanning(false);
    }
  }

  return (
    <Card as="article" title="Connections">
      <p>See nearby Wi-Fi networks and the current connection.</p>
      <Button disabled={scanning} onClick={() => void scan()}>Look for networks</Button>{' '}
      <Button onClick={() => void view.reload()}>Refresh Wi-Fi status</Button>
      {scanError && <p role="alert">{scanError}</p>}
      {view.loading && <p role="status">Reading connections…</p>}
      {view.error && <p role="alert">{message(view.error)}</p>}
      {view.data?.message && <p role="status">{view.data.message}</p>}
      {view.data?.available && unique.size === 0 && <p>No Wi-Fi networks found. Look again or check the box’s Wi-Fi adapter.</p>}
      {change && <Trial key={change.action_id} client={client} change={change} reload={view.reload} />}
      {request && !trialStarted && <p role="status"><Link to={href.approval(request)}>Open Wi-Fi request in Approvals</Link></p>}
      <ul>
        {[...unique.entries()].map(([key, network]) => (
          <li key={key}>
            <bdi>{network.name}</bdi> · {strength(network.strength)} · {network.interface}
            {' · '}{network.connected ? 'Connected' : network.profile ? 'Saved' : network.security === 'open' ? 'Open' :
              network.security === 'unsupported' ? 'Security type unsupported' : 'Password required'}
            {!network.connected && network.security !== 'unsupported' && selectable && !!network.join_zones?.length &&
              <>{' '}<Button size="sm" onClick={() => select(network)}>{network.profile ? 'Reconnect' : 'Select'} <bdi>{network.name}</bdi></Button></>}
          </li>
        ))}
      </ul>
      {currentSelection && <JoinForm key={JSON.stringify([currentSelection.ap, currentSelection.join_zones])} client={client} network={currentSelection} onCancel={() => select(null)}
        onFiled={(id) => { setRequest(id); select(null); }} />}
    </Card>
  );
}
