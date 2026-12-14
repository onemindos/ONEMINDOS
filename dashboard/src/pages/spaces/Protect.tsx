// SPDX-License-Identifier: Apache-2.0
import { Link } from 'react-router';
import { PageHeader } from '@onemind/ui';
import { useHub } from '../../data/hub';
import { useGateway } from '../../lib/gateway';
import { useNow, usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { href } from '../../shell/routes';
import { object, read, rows, text, when } from '../backups/shared';
import { Panel, SlotList } from '../ControlHubPanels';

function recentSnapshots(value: unknown) {
  return rows(value).map(record => {
    const id = text(record.id, '');
    if (!id) throw new Error('The hub returned an invalid snapshot.');
    return {
      id,
      unit: text(record.app_id, text(record.unit)),
      takenAt: text(record.taken_at, ''),
      verifiedAt: text(record.verified_at, ''),
    };
  }).sort((a, b) => (Date.parse(b.takenAt) || 0) - (Date.parse(a.takenAt) || 0)).slice(0, 5);
}

export function Protect() {
  const { mock } = useSignedIn();
  if (mock) return <p>Connect to your OneMind box to see its system slots, backups and snapshots.</p>;
  return <ProtectLive />;
}

function ProtectLive() {
  const { token, principal } = useSignedIn();
  const sdk = useGateway(token);
  const { nodes } = useHub();
  const now = useNow();
  const backup = usePoll(async () => object(await read(sdk, '/v1/backups/status')), 30_000);
  const snapshots = usePoll(async () => recentSnapshots(await read(sdk, '/v1/backups/snapshots')), 60_000);

  return <div className="dash-stack">
    <PageHeader title="Protect" />
    <nav className="dash-actions" aria-label="Maintenance">
      <Link to={href.updates}>Open OS updates</Link>
      <Link to={href.backups}>Open Backups</Link>
      {principal?.role === 'owner' && <Link to={href.setting('recovery')}>Open Recovery</Link>}
    </nav>
    <div className="dash-grid">
      <Panel title="System slots" res={nodes} now={now} what="Loading system slots">
        {items => <SlotList nodes={items} />}
      </Panel>
      <Panel title="Backups" res={backup} now={now} what="Loading backup status">
        {status => <dl className="om-facts">
          <div><dt>Health</dt><dd>{text(status.health).replaceAll('_', ' ')}</dd></div>
          <div><dt>Last successful backup</dt><dd>{when(status.last_success_at)}</dd></div>
          <div><dt>Last verified restore</dt><dd>{when(status.last_verified_restore_at)}</dd></div>
        </dl>}
      </Panel>
      <Panel title="Recent snapshots" res={snapshots} now={now} what="Loading snapshots">
        {items => items.length === 0 ? <p>No snapshots reported.</p> : <ul className="dash-list">
          {items.map(snapshot => <li key={snapshot.id}>
            <strong>{snapshot.unit}</strong> · {when(snapshot.takenAt)}
            {snapshot.verifiedAt && <> · verified {when(snapshot.verifiedAt)}</>}
          </li>)}
        </ul>}
      </Panel>
    </div>
  </div>;
}
