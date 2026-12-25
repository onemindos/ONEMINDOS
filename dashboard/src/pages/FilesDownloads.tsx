// SPDX-License-Identifier: Apache-2.0
// Files > Held downloads: browser downloads the box keeps in quarantine (#693) until a person decides.
// GET /v1/files/downloads lists them (a person sees their own, an owner all). Asking release files an
// approval (owner only; nothing reaches Files until an owner approves it in Approvals); discard deletes
// the held file for good. Nothing here opens or scans a file.
import { useRef, useState } from 'react';
import { Link } from 'react-router';
import { uuid4 } from '@onemind/sdk';
import { Button, Card, Dialog } from '@onemind/ui';
import { human, type FilesApi, type HeldDownload } from '../files/api';
import { usePoll } from '../lib/hooks';
import { href } from '../shell/routes';
import { Load, type useRun } from './parts';

const when = (iso: string) => (Number.isNaN(Date.parse(iso)) ? iso : new Date(iso).toLocaleString());

export function FilesDownloads({ api, run, owner }: { api: FilesApi; run: ReturnType<typeof useRun>; owner: boolean }) {
  const held = usePoll(() => api.heldDownloads(), 30_000);
  const keys = useRef(new Map<string, string>()); // one Idempotency-Key per download: a retried ask files one approval
  const [asked, setAsked] = useState<Record<string, string>>({});
  const [doomed, setDoomed] = useState<HeldDownload>();
  const ask = (d: HeldDownload) => void run(async () => {
    if (!keys.current.has(d.id)) keys.current.set(d.id, uuid4());
    const action = await api.askReleaseDownload(d.id, keys.current.get(d.id)!);
    setAsked((a) => ({ ...a, [d.id]: action.id }));
  }, `Could not ask to release ${d.name}`);
  return (
    <Card title="Held downloads" as="section">
      <p>Downloads from the browser wait here, unopened, until they are checked and released. Nothing listed here is in Files.</p>
      <Load res={held} what="Reading held downloads">
        {(rows) => rows.length === 0 ? <p className="om-hint">No downloads are being held.</p> : (
          <ul aria-label="Held downloads">
            {rows.map((d) => (
              <li key={d.id}>
                <strong>{d.name}</strong> · {human(d.size)} · received {when(d.received_at)}
                {owner && d.person_id ? ` · from ${d.person_id}` : ''}
                <br />{d.state === 'waiting_for_space' ? `${d.verdict === 'clean' ? 'Checked and clean' : 'Not checked for viruses'}; waiting for room in Files. ` : ''}{d.reason}
                <br />
                {asked[d.id]
                  ? <span role="status">Release requested. <Link to={href.approval(asked[d.id]!)}>Decide it in Approvals</Link>.</span>
                  : owner
                    ? <Button size="sm" variant="secondary" aria-label={`Ask to release ${d.name}`} onClick={() => ask(d)}>Ask to release</Button>
                    : <span className="om-hint">An owner can release this.</span>}{' '}
                <Button size="sm" variant="secondary" aria-label={`Discard ${d.name}`} onClick={() => setDoomed(d)}>Discard</Button>
              </li>
            ))}
          </ul>
        )}
      </Load>
      <Dialog role="alertdialog" open={!!doomed} onClose={() => setDoomed(undefined)} title={`Discard ${doomed?.name ?? ''}?`}
        description="The held file is deleted for good. It never reaches Files."
        actions={<Button onClick={() => void run(async () => { await api.discardDownload(doomed!.id); setDoomed(undefined); await held.reload(); }, 'Could not discard the download')}>Discard for good</Button>}>
        <p>{doomed ? `${human(doomed.size)}, received ${when(doomed.received_at)}.` : ''}</p>
      </Dialog>
    </Card>
  );
}
