// SPDX-License-Identifier: Apache-2.0
// Files > Held downloads: one card for each browser download the box keeps in quarantine (#693, WO-98) until a person
// decides. GET /v1/files/downloads lists them (a person sees their own, an owner all) and says in plain words why each is
// held. Asking release files an approval (owner only; nothing reaches Files until an owner approves it in Approvals);
// deleting removes the held file for good. Nothing here opens, runs, installs or scans a file.
import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
import { uuid4 } from '@onemind/sdk';
import { Button, Card, Dialog } from '@onemind/ui';
import type { UserInfo } from '../api/wiring';
import { human, type FilesApi, type HeldDownload } from '../files/api';
import { programName } from '../files/programName';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { href } from '../shell/routes';
import { NotHeldNow } from './FileDownload';
import { Load, type useRun } from './parts';

const when = (iso: string) => (Number.isNaN(Date.parse(iso)) ? iso : new Date(iso).toLocaleString());
const KIND: Record<string, string> = {
  infected: 'A file with a virus', name: 'A file with a name Files does not allow', executable: 'A program from the web', archive: 'A packed file',
};
/** What the check itself said, where it adds something: the virus's name, or why the check did not finish. */
const detail = (d: HeldDownload) => d.state === 'held' && (d.verdict === 'infected' || d.verdict === 'unscanned') ? ` ${d.reason}` : '';

export function FilesDownloads({ api, run, owner, me, focus }: {
  api: FilesApi; run: ReturnType<typeof useRun>; owner: boolean; me?: string; focus?: string;
}) {
  const { api: hub } = useSignedIn();
  const held = usePoll(() => api.heldDownloads(), 30_000);
  const people = usePoll<UserInfo[]>(() => owner ? hub.users() : Promise.resolve([]), 0);
  const keys = useRef(new Map<string, string>()); // one Idempotency-Key per download: a retried ask files one approval
  const [asked, setAsked] = useState<Record<string, string>>({});
  const [doomed, setDoomed] = useState<HeldDownload>();
  const [kept, setKept] = useState<Record<string, boolean>>({});
  const ask = (d: HeldDownload) => void run(async () => {
    if (!keys.current.has(d.id)) keys.current.set(d.id, uuid4());
    const action = await api.askReleaseDownload(d.id, keys.current.get(d.id)!);
    setAsked((a) => ({ ...a, [d.id]: action.id }));
  }, `Could not ask to release ${d.display_name}`);
  /** People have names here, never ids. */
  const from = (id: string | null | undefined) => !owner || !id ? undefined
    : id === me ? 'you' : people.data?.find((u) => u.id === id)?.display_name || 'somebody whose name is not known here';
  return (
    <Card title="Held downloads" as="section">
      <p>Downloads from the browser wait here, unopened, until they are checked and released. Nothing listed here is in Files.</p>
      <Load res={held} what="Reading held downloads">
        {(rows) => <>
          {focus && !rows.some((d) => d.id === focus) && <NotHeldNow key={focus} api={api} id={focus} me={me} />}
          {rows.length === 0 ? <p className="om-hint">No downloads are being held.</p> : (
            <ul aria-label="Held downloads" className="dash-list">
              {rows.map((d) => <HeldCard key={d.id} d={d} from={from(d.person_id)} owner={owner} focus={d.id === focus} asked={asked[d.id]} kept={!!kept[d.id]}
                onAsk={() => ask(d)} onDelete={() => setDoomed(d)} onKeep={(k) => setKept((all) => ({ ...all, [d.id]: k }))} />)}
            </ul>
          )}
        </>}
      </Load>
      <Dialog role="alertdialog" open={!!doomed} onClose={() => setDoomed(undefined)} title={`Delete ${doomed?.display_name ?? ''}?`}
        description="The held file is deleted for good. It never reaches Files."
        actions={<Button onClick={() => void run(async () => { await api.discardDownload(doomed!.id); setDoomed(undefined); await held.reload(); }, 'Could not delete the download')}>Delete for good</Button>}>
        <p>{doomed ? `${human(doomed.size)}, received ${when(doomed.received_at)}.` : ''}</p>
      </Dialog>
    </Card>
  );
}

function HeldCard({ d, from, owner, focus, asked, kept, onAsk, onDelete, onKeep }: {
  d: HeldDownload; from?: string; owner: boolean; focus: boolean; asked?: string; kept: boolean;
  onAsk: () => void; onDelete: () => void; onKeep: (keep: boolean) => void;
}) {
  const card = useRef<HTMLLIElement>(null);
  const more = useRef<HTMLButtonElement>(null);
  const name = d.display_name;
  useEffect(() => {
    if (!focus) return;
    card.current?.scrollIntoView?.({ block: 'center' });
    card.current?.focus();
  }, [focus]);
  useEffect(() => { if (kept) more.current?.focus(); }, [kept]); // the button that was pressed is gone: stay on this card
  const waiting = d.state === 'waiting_for_space';
  return (
    <li ref={card} tabIndex={-1} aria-label={name} className={`dash-held${focus ? ' dash-held-focus' : ''}`}>
      <strong>{name}</strong>
      {kept ? <p role="status">It stays held. <Button ref={more} size="sm" variant="ghost" aria-label={`What now? ${name}`} onClick={() => onKeep(false)}>What now?</Button></p> : <>
        <p>{d.message}{detail(d)}{waiting ? ` ${d.verdict === 'clean' ? 'Checked and clean' : 'Not checked for viruses'}; waiting for room in Files.` : ''}</p>
        <dl className="om-facts">
          <div><dt>What it is</dt><dd>{waiting ? 'A file that waits for room' : KIND[d.verdict] ?? 'A file'}</dd></div>
          <div><dt>Came</dt><dd>{when(d.received_at)}</dd></div>
          <div><dt>Size</dt><dd>{human(d.size)}</dd></div>
          {from && <div><dt>Downloaded by</dt><dd>{from}</dd></div>}
        </dl>
        {!waiting && d.verdict === 'executable' && <p className="dash-actions">
          <Link to={`${href.market}?q=${encodeURIComponent(programName(d.name))}`} aria-label={`Look in the Market for ${name}`}>Look in the Market</Link>
          <Link to={href.desktopApps}>Desktop apps</Link>
        </p>}
        {!waiting && !owner && d.verdict !== 'no_home' && <p className="om-hint">An owner can move it to your Files.</p>}
        <div className="dash-actions">
          {asked
            ? <span role="status">Release requested. <Link to={href.approval(asked)}>Decide it in Approvals</Link>.</span>
            : owner && <Button size="sm" variant="secondary" aria-label={`Ask to release ${name}`} onClick={onAsk}>Ask to release</Button>}
          <Button size="sm" variant="secondary" aria-label={`Delete it: ${name}`} onClick={onDelete}>Delete it</Button>
          <Button size="sm" variant="secondary" aria-label={`Keep it held: ${name}`} onClick={() => onKeep(true)}>Keep it held</Button>
        </div>
      </>}
    </li>
  );
}
