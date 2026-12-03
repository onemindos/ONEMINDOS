// SPDX-License-Identifier: Apache-2.0
import { Link } from 'react-router';
import { uuid4, type components, type OneMind } from '@onemind/sdk';
import { Button, Card } from '@onemind/ui';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load, useBusy, useRun } from '../parts';

type Status = components['schemas']['GithubBackupStatus'];
const MESSAGES: Record<string, string> = {
  connection_changed: 'The connected repository changed. Enable the schedule again to back up the new repository.',
  provider_unavailable: 'GitHub did not provide a complete archive. OneMind will retry in one hour.',
  rate_limited: 'GitHub rate limited this backup. OneMind will retry in one hour.',
  archive_too_large: 'The GitHub archive exceeded the snapshot size limit.',
  files_unavailable: 'OneMind could not save the archive in your Files. OneMind will retry in one hour.',
};

export function GithubIssuesBackup({ client }: { client: OneMind }) {
  const status = usePoll(() => viaSdk(() => client.call<Status>({ method: 'GET', path: '/v1/connectors/github/offline-backup' })), 30_000);
  const run = useRun();
  const [busy, withBusy] = useBusy();
  const configure = (enabled: boolean, repository: string | null) => void withBusy(async () => {
    await run(() => viaSdk(() => client.call<Status>({
      method: 'PUT', path: '/v1/connectors/github/offline-backup', body: { enabled, ...(enabled ? { repository } : {}) },
      headers: { 'Idempotency-Key': uuid4() },
    })),
      'Could not change the GitHub Issues backup schedule');
    await status.reload();
  });

  return <Card title="GitHub Issues backup" as="article">
    <Load res={status} what="Loading the GitHub Issues backup schedule">{(value) => <>
      <p>Save an offline copy of issues and their discussion comments in your private Files every day.</p>
      {value.connected
        ? <><p>Repository <strong>{value.repository}</strong></p>
          <Button busy={busy} onClick={() => configure(!value.enabled, value.repository)}>
            {value.enabled ? 'Turn off daily backup' : 'Turn on daily backup'}
          </Button></>
        : <p>Connect one repository with <code>onemind connect github --repo OWNER/REPO</code> to enable backups.</p>}
      {value.next_run_at && <p>Next run <time dateTime={value.next_run_at}>{new Date(value.next_run_at).toLocaleString()}</time></p>}
      {value.last_success_at && <p>Last successful run <time dateTime={value.last_success_at}>{new Date(value.last_success_at).toLocaleString()}</time></p>}
      {value.snapshot_path && <p>Copy in <Link to="/files">Files</Link> <code>{value.snapshot_path}</code></p>}
      {value.error && <p role="status">{MESSAGES[value.error] ?? 'The last backup did not finish.'}</p>}
    </>}</Load>
  </Card>;
}
