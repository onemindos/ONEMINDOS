// SPDX-License-Identifier: Apache-2.0
// Gateway storage view. Disk changes are only requested from storage/Changes.tsx (plan first, owner approves in Approvals); no recovery keys or device probing in the browser.
import { Link } from 'react-router';
import type { OneMind } from '@onemind/sdk';
import { Button, Card, EmptyState, PageHeader } from '@onemind/ui';
import { useSignedIn } from '../session';
import { href } from '../shell/routes';
import { SCREEN_PATHS } from '../screens/registry';
import { Load } from './parts';
import { StorageCare } from './StorageCare';
import { StorageChanges } from './storage/Changes';
import { NetworkLocations } from './storage/NetworkLocations';
import { useStorageRead } from './storage/useStorageRead';
import { OfflineMaps } from './OfflineMaps';
import { useGateway } from '../lib/gateway';

function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('The hub returned an invalid storage record.');
  return value as Record<string, unknown>;
}
function records(value: unknown) {
  if (!Array.isArray(value)) throw new Error('The hub returned an invalid storage list.');
  return value.map(record);
}
function status(value: unknown) {
  const s = record(value);
  if (typeof s.enabled !== 'boolean' || typeof s.available !== 'boolean') throw new Error('The hub returned an invalid storage status.');
  if (s.available) records(s.members);
  return s;
}
function text(value: unknown, missing = 'Not reported') { return typeof value === 'string' && value ? value : missing; }
function number(value: unknown, unit: string) { return typeof value === 'number' && Number.isFinite(value) && value >= 0 ? `${value} ${unit}` : 'Not reported'; }
function messages(value: unknown) { return Array.isArray(value) ? value.filter((v): v is string => typeof v === 'string').join('; ') : ''; }
function NetworkStorage({ client }: { client: OneMind }) {
  const files = SCREEN_PATHS.get('files');
  return <>
    <Card as="article" title="Share folders from this box">
      <p>File sharing shows who has an SMB share for their own files or Time Machine. An owner approves new shares and can stop existing ones.</p>
      <p><Link to={href.fileSharing}>Manage SMB shares and revoke access</Link></p>
      <p>Selected-folder SMB permissions and NFS exports are unavailable in OneMind.</p>
    </Card>
    <NetworkLocations client={client} />
    <Card as="article" title="Independent backups">
      <p>Keep encrypted, versioned backups on separate storage. A disk mirror keeps this box running through some disk failures. It also mirrors deletions.</p>
      <p><Link to={href.backups}>Open backup and restore status</Link> to check destinations, restore points and verification. For a supported app restore, choose a new folder to keep current files intact.</p>
    </Card>
    <Card as="article" title="Local file snapshots">
      <p>On boxes with Snapper snapshots, use History on a file to see earlier versions and restore a copy beside the current file.</p>
      {files && <p><Link to={files}>Open Files for version history</Link></p>}
      <p>The last scheduled checksum scrub result is unavailable in Storage.</p>
    </Card>
  </>;
}
export function Storage() {
  const { token, key, account, principal, mock } = useSignedIn();
  const actor = account ?? principal;
  return mock ? <><PageHeader title="Storage" lede="Storage and disk health reported by your hub." /><EmptyState icon="storage" title="No storage reported yet" action={<Link className="om-btn om-btn-primary" to={href.settings}>Open Settings</Link>}>A hub lists its disks and their health once its storage service has reported. Demo mode has no storage data; connect a real hub to see them.</EmptyState></> : <LiveStorage key={JSON.stringify([key, actor?.id, actor?.kind, actor?.role])} token={token} />;
}
const readStorage = (client: OneMind) => client.call<unknown>({ method: 'GET', path: '/v1/storage' });
const readStorageDevices = (client: OneMind) => client.call<unknown>({ method: 'GET', path: '/v1/storage/devices' });

function LiveStorage({ token }: { token: string }) {
  const client = useGateway(token);
  const summary = useStorageRead(client, readStorage, status);
  const devices = useStorageRead(client, readStorageDevices, records);
  return <div className="dash-stack">
    <PageHeader title="Storage" lede="Storage and disk health reported by your hub. Safely removing a USB drive and changing the disks (at the bottom) always wait for an owner's approval." />
    <NetworkStorage client={client} />
    <Button onClick={() => { void summary.reload(); void devices.reload(); }}>Refresh storage</Button>
    {[summary, devices].some((r) => r.error && r.data !== undefined) && <p role="status">Could not refresh. Showing previously fetched storage data; refresh to check again.</p>}
    <Load res={summary} what="Loading storage status">{(s) => <Card as="article" title="Storage health">
      {!s.enabled ? <p>Storage is disabled on this hub.</p> : !s.available ? <p>Storage service unavailable. {text(s.error, '')}</p> : <>
        <dl className="om-facts">
          <div><dt>Node</dt><dd>{text(s.node_id)}</dd></div>
          <div><dt>State</dt><dd>{text(s.state)}</dd></div>
          <div><dt>Encrypted</dt><dd>{typeof s.encrypted === 'boolean' ? s.encrypted ? 'Yes' : 'No' : 'Not reported'}</dd></div>
          <div><dt>Used data</dt><dd>{number(s.used_bytes, 'bytes')}</dd></div>
          <div><dt>Available space</dt><dd>{number(s.available_bytes, 'bytes')}</dd></div>
          <div><dt>Reported at</dt><dd>{text(s.at)}</dd></div>
        </dl>
        {messages(s.reasons) && <p>{messages(s.reasons)}</p>}
        <h3>Btrfs redundancy</h3>
        {s.state === 'ext4' ? <p>Btrfs redundancy is unavailable on this ext4 data volume.</p> :
          s.state === 'unsupported' ? <p>The filesystem does not support OneMind's Btrfs redundancy controls.</p> :
            Array.isArray(s.profiles) && s.profiles.length > 0
              ? <ul>{s.profiles.filter((p) => p && typeof p === 'object').map((p, i) => <li key={i}>{text(p.kind)}: {text(p.profile)}</li>)}</ul>
              : <p>Redundancy profiles were not reported.</p>}
        {s.needs_scrub === true && <p role="status">A checksum scrub is required after the set ran with a missing member.</p>}
        <p>Linux software RAID (mdadm) array health is unavailable in Storage.</p>
        <p>Member capacity and allocation are raw device values, not usable free space.</p>
        <ul>{records(s.members).map((m, i) => <li key={i}>Member {typeof m.devid === 'number' ? m.devid : 'unknown'}{m.missing === true ? ' · missing' : ''} · capacity {number(m.size_bytes, 'bytes')} · allocated {number(m.allocated_bytes, 'bytes')}</li>)}</ul>
      </>}
    </Card>}</Load>
    <Load res={devices} what="Loading owner-only disk health">{(items) => <Card title="Disk health">
      <p>Disk identities are owner-only. Missing SMART data never means a healthy disk.</p>
      {items.length === 0 ? <p>No disks reported.</p> : <ul>{items.map((d, i) => {
        const health = d.health && typeof d.health === 'object' && !Array.isArray(d.health) ? record(d.health) : {};
        return <li key={i}>
          <strong>{text(d.model, text(d.path))}</strong> · {text(d.role)} · {number(d.size_bytes, 'bytes')}
          <dl className="om-facts">
            <div><dt>Device</dt><dd>{text(d.path)}</dd></div>
            <div><dt>Serial ending</dt><dd>{text(d.serial_tail)}</dd></div>
            <div><dt>SMART verdict</dt><dd>{text(health.verdict, 'Unknown')}</dd></div>
            <div><dt>Temperature</dt><dd>{number(health.temperature_c, '°C')}</dd></div>
            <div><dt>Wear</dt><dd>{number(health.wear_percent, '%')}</dd></div>
          </dl>
          {messages(health.reasons) && <p>{messages(health.reasons)}</p>}
        </li>;
      })}</ul>}
    </Card>}</Load>
    <StorageCare client={client} />
    {summary.data !== undefined && devices.data !== undefined && <StorageChanges key={`${summary.revision}:${devices.revision}`} summary={summary.data} disks={devices.data} />}
    <OfflineMaps token={token} />
  </div>;
}
