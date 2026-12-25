// SPDX-License-Identifier: Apache-2.0
// The Files window (FILES-01, D-016): browse, upload over tus, download, preview, trash, and ask for
// folder access. The owner reviews rename, share link, folder grant and permanent trash requests in
// Sharing. Approvals are bound to the reviewed plan.
import { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react';
import { useLocation } from 'react-router';
import { uuid4, type components } from '@onemind/sdk';
import { Button, Card, Dialog, Meter, PageHeader, StatusPill } from '@onemind/ui';
import { MediaFacts, useMediaDetails } from '../apps/photos/media';
import { FilesApi, human, UploadCancelled, type CreatedShare, type Entry, type FileRequest, type FileRoot, type Preview, type ShareLink, type TrashItem } from '../files/api';
import { fileLocation, fileLocationRoot, type FileLocation } from '../files/location';
import { SendToButton } from './FilesSendTo';
import { postDocument } from '../files/office';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { useShell } from '../shell/Shell';
import { FilesQuotas } from './FilesQuotas';
import { NoLongerThere } from './FileDownload';
import { FilesDownloads } from './FilesDownloads';
import { FilesDropZone, FilesFooter, FilesLayout, useBackupState } from './files/FilesAtlas';
import { copiesOf } from './files/backupFacts';
import { FileHistory } from './files/FileHistory';
import { Load, TextField, useRun } from './parts';

type Tab = 'files' | 'documents' | 'trash' | 'sharing' | 'downloads' | 'quotas';
const tabName: Record<Tab, string> = {
  files: 'Files', documents: 'Documents', trash: 'Trash', sharing: 'Sharing', downloads: 'Held downloads', quotas: 'Storage limits',
};
type Office = components['schemas']['OfficeEngineView'];
const parent = (p: string) => p.replace(/\/[^/]+$/, '') || '/';
const when = (iso: string) => (Number.isNaN(Date.parse(iso)) ? iso : new Date(iso).toLocaleString());

export function Files() {
  const { token, person, mock, account, principal } = useSignedIn();
  const { role } = useShell();
  const { search } = useLocation();
  if (mock) return <><PageHeader title="Files" /><p role="status">Connect to a real hub to browse files. Demo mode has no file storage.</p></>;
  const query = new URLSearchParams(search);
  const linked = query.has('root') || query.has('path');
  const target = linked ? fileLocation(query) ?? null : undefined;
  const download = query.get('download') ?? undefined;
  return <LiveFiles key={`${person}:${linked || download ? search : ''}`} token={token} person={account?.id ?? principal?.id} role={role} target={target}
    show={query.get('show') === '1'} download={download} />;
}

export function FilesTrash() {
  const { token, mock } = useSignedIn();
  const { role } = useShell();
  const api = useMemo(() => new FilesApi(token), [token]);
  const run = useRun();
  const canUseTrash = role === 'owner' || role === 'adult' || role === 'teen' || role === 'child';
  return <div className="dash-stack">
    <PageHeader title="Trash" />
    {mock ? <p role="status">Connect to a real hub to browse the trash.</p>
      : canUseTrash ? <TrashTab api={api} run={run} owner={role === 'owner'} canUseSharedTrash={role === 'owner' || role === 'adult'} />
      : <p>This account has no personal trash.</p>}
  </div>;
}

// #1232: every person role uses Files for their own data. A guest has no Home (so no trash of their own) and
// only an owner stores limits or decides a request; the hub enforces all of it, this only decides what is offered.
function LiveFiles({ token, person, role, target, show, download }: {
  token: string; person?: string; role: string | null | undefined; target?: FileLocation | null; show?: boolean; download?: string;
}) {
  const owner = role === 'owner';
  const canUseSharedTrash = owner || role === 'adult';
  const canUseTrash = canUseSharedTrash || role === 'teen' || role === 'child';
  const canSeeHeld = role !== 'guest' || !!download; // a guest comes here only from the message about their own held file
  const canShare = owner || role === 'adult'; // share links (#1310): the owner and adults ask, the owner approves
  const api = useMemo(() => new FilesApi(token), [token]);
  const run = useRun();
  const roots = usePoll(() => api.roots(), 60_000);
  const engine = usePoll(() => owner ? api.officeEditor() : Promise.resolve(undefined), owner ? 60_000 : 0);
  const office = owner && engine.data?.origin ? engine.data : undefined;
  const [tab, setTab] = useState<Tab>(download ? 'downloads' : 'files');
  const [root, setRoot] = useState<FileRoot>();
  const current = root ?? (target ? fileLocationRoot(target, roots.data ?? []) : target === null ? undefined : roots.data?.[0]);
  const showTarget = !root && target !== undefined;
  const active = tab === 'documents' && !office ? 'files' : tab;
  return <div className="dash-stack">
    <PageHeader title="Files" lede="Your files on your box. The owner reviews rename and sharing requests, folder access and permanent trash deletion in Sharing." />
    <div role="group" aria-label="Files sections">
      {(['files', ...(office ? ['documents'] : []), ...(canUseTrash ? ['trash'] : []), 'sharing', ...(canSeeHeld ? ['downloads'] : []), ...(owner ? ['quotas'] : [])] as Tab[]).map((t) => <Button key={t} variant={active === t ? 'primary' : 'secondary'} aria-pressed={active === t} onClick={() => setTab(t)}>{tabName[t]}</Button>)}
    </div>
    {owner && engine.error?.reason === 'office_engine_unavailable' && <p role="status">The configured office engine is unavailable.</p>}
    <Load res={roots} what="Loading your spaces">{(rs) => rs.length === 0 ? <p>No space is available to this account.</p> : <>
      {(active === 'files' || active === 'documents') && <FilesLayout roots={rs} current={current} onPick={setRoot}>
        {current ? (showTarget && target && active === 'files'
          ? <FileLinkBrowser api={api} space={current} run={run} canShare={canShare} onChanged={() => void roots.reload()} path={target.path} show={show} person={person} />
          : <Browser key={`${active}:${current.root}:${current.path}`} api={api} space={current} run={run} canShare={canShare}
            office={active === 'documents' ? office : undefined} onChanged={() => void roots.reload()} />)
          : showTarget && <p role="status">{target === null ? 'This file link is invalid.' : 'That file location is unavailable to this account.'}</p>}
      </FilesLayout>}
      {tab === 'trash' && canUseTrash && <TrashTab api={api} run={run} canUseSharedTrash={canUseSharedTrash} owner={owner} />}
      {tab === 'downloads' && canSeeHeld && <FilesDownloads api={api} run={run} owner={owner} me={person} focus={download} />}
      {tab === 'quotas' && owner && <FilesQuotas api={api} run={run} />}
      {tab === 'sharing' && <Sharing api={api} run={run} person={person} roots={rs} canShare={canShare} owner={owner} />}
    </>}</Load>
  </div>;
}

type Run = ReturnType<typeof useRun>;

interface BrowserProps { api: FilesApi; space: FileRoot; run: Run; canShare: boolean; onChanged: () => void; office?: Office }

function FileLinkBrowser({ path, show, person, ...props }: BrowserProps & { path: string; show?: boolean; person?: string }) {
  const entry = usePoll(() => props.api.stat(props.space.root, path), 0);
  if (!entry.data && entry.error?.status === 404) return <NoLongerThere person={person} />;
  return <Load res={entry} what="Opening the file location">{(item) => item.type === 'dir'
    ? <Browser {...props} initialDir={item.path} />
    : item.type === 'file'
      ? <Browser {...props} initialDir={parent(item.path)} {...(show ? { marked: item } : { initialPreview: item })} />
      : <p role="status">This file type cannot be opened.</p>}</Load>;
}

/** "2 of 3 backups hold this version", or what changed since; nothing when the box cannot say (no ctime, no destination). */
function CopyCount({ entry }: { entry: Entry }) {
  const state = useBackupState();
  const c = entry.type === 'file' && state ? copiesOf(state, entry.changed_at) : undefined;
  if (!c) return null;
  const title = c.holding.length ? `Held by ${c.holding.join(', ')}${c.missing.length ? `. Not yet: ${c.missing.join(', ')}` : ''}` : `Not yet on ${c.missing.join(', ')}`;
  return <span title={title}>{c.have === 0 ? 'Not backed up since it changed' : `${c.have} of ${c.of} ${c.of === 1 ? 'copy' : 'copies'} of this version`}</span>;
}

function Browser({ api, space, run, canShare, onChanged, office, initialDir = space.path, initialPreview, marked }: BrowserProps & {
  initialDir?: string; initialPreview?: Entry; marked?: Entry;
}) {
  const [dir, setDir] = useState(initialDir);
  const entries = usePoll(() => api.list(space.root, dir), 30_000);
  const [seen, setSeen] = useState<{ entry: Entry; preview?: Preview; image?: string; error?: string }>();
  const [folderOpen, setFolderOpen] = useState(false);
  const [name, setName] = useState('');
  const [doomed, setDoomed] = useState<Entry>();
  const [renaming, setRenaming] = useState<Entry>();
  const [newName, setNewName] = useState('');
  const [renameRequest, setRenameRequest] = useState('');
  const [sharing, setSharing] = useState<Entry>();
  const [history, setHistory] = useState<Entry>();
  const [progress, setProgress] = useState<{ name: string; done: number; total: number }>();
  const [uploadError, setUploadError] = useState('');
  const [uploadNote, setUploadNote] = useState('');
  const uploading = useRef<{ stop: AbortController; id?: string } | undefined>(undefined);
  const input = useRef<HTMLInputElement>(null);
  const crumbs = dir.split('/').filter(Boolean);
  const imageUrl = useRef<string | undefined>(undefined);
  const frame = useRef<HTMLIFrameElement>(null);
  const frameName = useId();
  const [frameVersion, setFrameVersion] = useState(0);
  const [edited, setEdited] = useState<Entry>();
  const [opening, setOpening] = useState(false);
  const [officeError, setOfficeError] = useState('');
  const previewRequest = useRef(0);
  useEffect(() => { void entries.reload(); }, [dir]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => {
    previewRequest.current++;
    if (imageUrl.current) URL.revokeObjectURL(imageUrl.current);
  }, []);
  const closePreview = () => { previewRequest.current++; setSeen(undefined); };

  const edit = async (entry: Entry, origin: string) => {
    const target = frame.current;
    if (!target) return;
    setOpening(true);
    setOfficeError('');
    try {
      const grant = await api.openDocument(space.root, entry.path);
      if (!target.isConnected) return;
      postDocument(origin, target, grant);
      setEdited(entry);
    } catch (e) {
      setOfficeError(e instanceof Error ? e.message : 'Could not open this document.');
    } finally { setOpening(false); }
  };
  const look = useCallback(async (entry: Entry) => {
    const request = ++previewRequest.current;
    setSeen({ entry });
    try {
      const preview = await api.preview(space.root, entry.path);
      let image: string | undefined;
      if (preview.kind === 'image' && preview.inline_safe && preview.size <= 10_000_000) {
        if (request !== previewRequest.current) return;
        const blob = await api.fetchBlob(space.root, entry.path, true);
        if (request !== previewRequest.current) return;
        if (imageUrl.current) URL.revokeObjectURL(imageUrl.current);
        image = imageUrl.current = URL.createObjectURL(blob);
      }
      if (request === previewRequest.current) setSeen({ entry, preview, image });
    } catch (error) {
      if (request === previewRequest.current) setSeen({ entry, error: error instanceof Error ? error.message : String(error) });
    }
  }, [api, space.root]);
  useEffect(() => {
    if (initialPreview) void look(initialPreview);
  }, [initialPreview, look]);
  const open = (entry: Entry) => {
    if (entry.type === 'dir') { setDir(entry.path); closePreview(); }
    else if (office?.origin) void edit(entry, office.origin);
    else void look(entry);
  };
  const download = (e: Entry) => void run(async () => {
    const url = URL.createObjectURL(await api.fetchBlob(space.root, e.path));
    const a = document.createElement('a');
    a.href = url; a.download = e.name; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  }, `Could not download ${e.name}`);
  const upload = async (files: FileList | null) => {
    setUploadError(''); setUploadNote('');
    for (const f of Array.from(files ?? [])) {
      const stop = new AbortController();
      const sending: { stop: AbortController; id?: string } = { stop };
      uploading.current = sending;
      setProgress({ name: f.name, done: 0, total: f.size });
      try {
        await api.upload(f, space.root, dir, (done) => setProgress({ name: f.name, done, total: f.size }), false,
          { signal: stop.signal, onStarted: (id) => { sending.id = id; } });
      } catch (e) {
        if (e instanceof UploadCancelled || stop.signal.aborted) {
          // Delete what already arrived, so no half file is left waiting on the box.
          try { if (sending.id) await api.cancelUpload(sending.id); setUploadNote(`Upload of ${f.name} cancelled. Nothing was saved.`); }
          catch { setUploadNote(`Upload of ${f.name} cancelled. The part that arrived is removed by the box within a day.`); }
        } else setUploadError(`${f.name}: ${e instanceof Error ? e.message : String(e)}`);
        break;
      } finally { uploading.current = undefined; }
    }
    setProgress(undefined); if (input.current) input.current.value = '';
    void entries.reload(); onChanged();
  };
  // "Show" marks one file and brings it into view. The list has the first 500 entries, so it is put on top when it is not one of them.
  const markedRow = useRef<HTMLTableRowElement>(null);
  const listed = entries.data && marked && dir === initialDir && !entries.data.some((e) => e.path === marked.path) ? [marked, ...entries.data] : entries.data;
  const ready = !!entries.data;
  useEffect(() => {
    if (!marked || !ready) return;
    markedRow.current?.scrollIntoView?.({ block: 'center' });
    markedRow.current?.querySelector('button')?.focus();
  }, [marked, ready]);
  const files = (listed ?? []).filter((entry) => !office || entry.type === 'dir' ||
    office.extensions.includes(/\.([^.]+)$/.exec(entry.name)?.[1]?.toLowerCase() ?? ''));
  const backup = useBackupState();
  const showCopies = !!backup && files.some((e) => e.type === 'file' && copiesOf(backup, e.changed_at) !== undefined);
  return <Card title={space.name} aside={<span className="om-hint">{human(space.used_bytes)} used{space.quota_bytes ? ` of ${human(space.quota_bytes)}` : ''}{space.free_bytes !== null ? ` · ${human(space.free_bytes)} free on the box` : ''}</span>}>
    <nav aria-label="Folder path">
      <Button size="sm" variant="ghost" onClick={() => setDir(space.path)}>{space.name}</Button>
      {crumbs.map((c, i) => <span key={i}> / <Button size="sm" variant="ghost" onClick={() => setDir('/' + crumbs.slice(0, i + 1).join('/'))}>{c}</Button></span>)}
    </nav>
    <div role="toolbar" aria-label="Folder actions">
      {dir !== space.path && <Button size="sm" variant="secondary" onClick={() => setDir(parent(dir))}>Up one folder</Button>}
      <Button size="sm" variant="secondary" onClick={() => void entries.reload()}>Refresh files</Button>
      {space.writable ? <>
        <Button size="sm" onClick={() => input.current?.click()} disabled={!!progress}>Upload files</Button>
        <Button size="sm" variant="secondary" onClick={() => { setName(''); setFolderOpen(true); }}>New folder</Button>
      </> : <span className="om-hint">Read-only here.</span>}
      <input ref={input} type="file" multiple hidden aria-label="Choose files to upload" onChange={(e) => void upload(e.target.files)} />
    </div>
    {progress && <div>
      <p role="status">Uploading {progress.name}: {human(progress.done)} of {human(progress.total)}</p>
      <Meter label={`Upload of ${progress.name}`} value={progress.done} max={Math.max(progress.total, 1)} warnAt={2} badAt={2}
        valueText={progress.total ? `${Math.floor((100 * progress.done) / progress.total)}%` : '0%'} />
      <Button size="sm" variant="secondary" onClick={() => uploading.current?.stop.abort()}>Cancel upload</Button>
    </div>}
    {uploadNote && <p role="status">{uploadNote}</p>}
    {uploadError && <p role="alert">{uploadError}</p>}
    {office && <>
      {opening && <p role="status">Opening document…</p>}
      {officeError && <p role="alert">{officeError}</p>}
      {edited && <Button size="sm" variant="secondary" disabled={opening} onClick={() => {
        setEdited(undefined); setFrameVersion((version) => version + 1);
      }}>Close editor</Button>}
      <iframe key={frameVersion} ref={frame} name={frameName} title={edited ? `Office editor: ${edited.name}` : 'Office editor'}
        hidden={!edited} className="om-office-frame" referrerPolicy="no-referrer"
        sandbox="allow-forms allow-scripts allow-same-origin allow-downloads" />
    </>}
    {entries.error && entries.data !== undefined && <p role="status">Could not refresh. Showing the folder as last fetched.</p>}
    <Load res={entries} what="Loading folder">{() => files.length === 0 ? <p>{office ? 'No documents in this folder.' : 'This folder is empty.'}</p> : <table className="om-table">
      <thead><tr><th scope="col">Name</th><th scope="col">Size</th><th scope="col">Modified</th>{showCopies && <th scope="col">Backed up</th>}<th scope="col">Actions</th></tr></thead>
      <tbody>{files.map((e) => <tr key={e.path} {...(e.path === marked?.path ? { ref: markedRow, 'aria-current': 'true' as const, className: 'dash-file-marked' } : {})}>
        <td><Button size="sm" variant="ghost" aria-label={`${e.type === 'dir' ? 'Open folder' : office ? 'Open document' : 'Preview'} ${e.name}`}
          disabled={opening && e.type !== 'dir'} onClick={() => open(e)}>{e.type === 'dir' ? '📁 ' : ''}{e.name}</Button></td>
        <td>{e.type === 'dir' ? '' : human(e.size)}</td><td>{when(e.mtime)}</td>
        {showCopies && <td><CopyCount entry={e} /></td>}
        <td>{e.type !== 'dir' && <Button size="sm" variant="secondary" aria-label={`Download ${e.name}`} onClick={() => download(e)}>Download</Button>}{' '}
          {e.type !== 'dir' && <><SendToButton api={api} space={space} entry={e} />{' '}</>}
          {space.writable && <><Button size="sm" variant="secondary" aria-label={`Rename ${e.name}`} onClick={() => { setNewName(e.name); setRenaming(e); }}>Rename</Button>{' '}</>}
          {e.type === 'file' && <><Button size="sm" variant="secondary" aria-label={`History of ${e.name}`} onClick={() => setHistory(e)}>History</Button>{' '}</>}
          {canShare && e.type === 'file' && <><Button size="sm" variant="secondary" aria-label={`Share link for ${e.name}`} onClick={() => setSharing(e)}>Share link</Button>{' '}</>}
          {space.writable && <Button size="sm" variant="secondary" aria-label={`Move ${e.name} to trash`} onClick={() => setDoomed(e)}>Move to trash</Button>}</td>
      </tr>)}</tbody>
    </table>}</Load>
    {files.length > 0 && <FilesFooter entries={files} />}
    {space.writable && <FilesDropZone busy={!!progress} onFiles={(f) => void upload(f)} />}
    {seen && <Card as="article" title={`Preview: ${seen.entry.name}`} variant="sunken" aside={<Button size="sm" variant="ghost" onClick={closePreview}>Close preview</Button>}>
      {seen.error ? <p role="alert">{seen.error}</p> : !seen.preview ? <p role="status">Loading preview…</p> : <>
        <dl className="om-facts"><div><dt>Type</dt><dd>{seen.preview.mime}</dd></div><div><dt>Size</dt><dd>{human(seen.preview.size)}</dd></div>
          {seen.preview.image && <div><dt>Dimensions</dt><dd>{seen.preview.image.width} × {seen.preview.image.height}</dd></div>}</dl>
        {(seen.preview.kind === 'image' || seen.preview.kind === 'video') && <FileFacts api={api} root={space.root} path={seen.entry.path} />}
        {seen.image && <img src={seen.image} alt={seen.entry.name} style={{ maxWidth: '100%', maxHeight: 360 }} />}
        {seen.preview.text && <><pre tabIndex={0} aria-label="Start of the file">{seen.preview.text.excerpt}</pre>{seen.preview.text.truncated && <p className="om-hint">Only the start of the file is shown.</p>}</>}
        {!seen.image && !seen.preview.text && <p className="om-hint">No preview for this type. Download it to open it.</p>}
      </>}
    </Card>}
    <Dialog open={folderOpen} onClose={() => setFolderOpen(false)} title="New folder" description={`Created in ${dir}.`}
      actions={<Button disabled={!name.trim() || name.includes('/')} onClick={() => void run(async () => { await api.mkdir(space.root, dir === '/' ? `/${name.trim()}` : `${dir}/${name.trim()}`); setFolderOpen(false); await entries.reload(); }, 'Could not create the folder')}>Create folder</Button>}>
      <TextField id="files-new-folder" label="Folder name" value={name} onChange={setName} />
    </Dialog>
    {renameRequest && <p role="status">Rename request {renameRequest} is waiting for owner approval in Sharing.</p>}
    <Dialog open={!!renaming} onClose={() => setRenaming(undefined)} title={`Rename ${renaming?.name ?? ''}`} description="The name changes after the owner approves the request in Sharing."
      actions={<Button disabled={!newName.trim() || newName.includes('/') || newName.trim() === renaming?.name} onClick={() => void run(async () => { const r = await api.rename(space.root, renaming!.path, newName.trim()); setRenameRequest(r.id); setRenaming(undefined); setSeen(undefined); await entries.reload(); }, 'Could not request the rename')}>Request rename</Button>}>
      <TextField id="files-rename" label="New name" value={newName} onChange={setNewName} />
    </Dialog>
    {history && <FileHistory key={history.path} api={api} space={space} entry={history} run={run} onClose={() => setHistory(undefined)} onRestored={() => void entries.reload()} />}
    {sharing && <ShareDialog key={sharing.path} api={api} run={run} space={space} entry={sharing} onClose={() => setSharing(undefined)} />}
    <Dialog role="alertdialog" open={!!doomed} onClose={() => setDoomed(undefined)} title={`Move ${doomed?.name ?? ''} to the trash?`} description="It stays in the trash and can be restored until the trash is emptied or its retention ends."
      actions={<Button onClick={() => void run(async () => { await api.trash(space.root, doomed!.path); setDoomed(undefined); setSeen(undefined); await entries.reload(); onChanged(); }, 'Could not move to the trash')}>Move to trash</Button>}>
      <p>{doomed?.path}</p>
    </Dialog>
  </Card>;
}

const EXPIRIES = [['1 hour', 3_600_000], ['1 day', 86_400_000], ['7 days', 7 * 86_400_000], ['30 days', 30 * 86_400_000 - 60_000]] as const;

function ShareDialog({ api, run, space, entry, onClose }: { api: FilesApi; run: Run; space: FileRoot; entry: Entry; onClose: () => void }) {
  const [ttl, setTtl] = useState<number>(7 * 86_400_000);
  const [password, setPassword] = useState('');
  const [made, setMade] = useState<CreatedShare>();
  const [copied, setCopied] = useState('');
  const copy = async () => {
    try { await navigator.clipboard.writeText(made!.one_time.url); setCopied('Link copied.'); } catch { setCopied('Could not copy. Select the link and copy it by hand.'); }
  };
  const inFlight = useRef(false);
  const [busy, setBusy] = useState(false);
  const chars = [...password].length; // the gateway counts characters: 8 to 200
  const close = () => { if (!inFlight.current) onClose(); };
  // One click, one POST so the user receives the only copy of the secret for this request.
  const create = () => {
    if (inFlight.current) return;
    inFlight.current = true; setBusy(true);
    void run(async () => {
      setMade(await api.createShare({
        ...([...entry.name].length <= 120 ? { name: entry.name } : {}),
        items: [{ root: space.root, path: entry.path }],
        expires_at: new Date(Date.now() + ttl).toISOString(),
        ...(password ? { password } : {}),
      }));
    }, 'Could not request the share link').finally(() => { inFlight.current = false; setBusy(false); });
  };
  return <Dialog open onClose={close} title={`Share link for ${entry.name}`}
    description="After owner approval, anyone with the link and any required password can download this file until the link expires or is ended."
    actions={made ? <Button onClick={onClose}>Done</Button> : <Button disabled={busy || (chars > 0 && (chars < 8 || chars > 200))} onClick={create}>Request link</Button>}>
    {made ? <>
      <p role="status">Request {made.id} is waiting for owner approval in Sharing. Copy the link before closing. It is shown only once.</p>
      <p>Recipients use an API client. The link returns a JSON list, and password-protected links require the OneMind-Share-Password header.</p>
      <label htmlFor="share-url">Share link</label>
      <input id="share-url" readOnly value={made.one_time.url} onFocus={(e) => e.currentTarget.select()} />
      <Button variant="secondary" onClick={() => void copy()}>Copy link</Button>
      {copied && <p role="status">{copied}</p>}
    </> : <>
      {busy && <p role="status">Filing the request…</p>}
      <label htmlFor="share-ttl">Expires after</label>
      <select id="share-ttl" value={ttl} onChange={(e) => setTtl(Number(e.target.value))}>{EXPIRIES.map(([l, ms]) => <option key={l} value={ms}>{l}</option>)}</select>
      <TextField id="share-password" label="Password (optional, 8 to 200 characters)" type="password" value={password} onChange={setPassword} />
    </>}
  </Dialog>;
}

function TrashTab({ api, run, canUseSharedTrash, owner }: { api: FilesApi; run: Run; canUseSharedTrash: boolean; owner: boolean }) {
  const [selected, setWhich] = useState<'home' | 'shared'>('home');
  const which = canUseSharedTrash ? selected : 'home';
  const items = usePoll(() => api.trashList(which), 30_000);
  const key = useRef<{ which: string; key: string } | undefined>(undefined);
  const [filed, setFiled] = useState('');
  const [confirm, setConfirm] = useState(false);
  useEffect(() => { void items.reload(); }, [which]); // eslint-disable-line react-hooks/exhaustive-deps
  const ask = () => void run(async () => {
    if (key.current?.which !== which) key.current = { which, key: uuid4() };
    const r = (await api.requestTrashEmpty(which, key.current.key)) as { id?: string };
    key.current = undefined; setConfirm(false); setFiled(String(r.id ?? ''));
  }, 'Could not file the request');
  return <Card title="Trash">
    <div role="group" aria-label="Which trash">
      {(canUseSharedTrash ? (['home', 'shared'] as const) : (['home'] as const)).map((w) => <Button key={w} size="sm" variant={which === w ? 'primary' : 'secondary'} aria-pressed={which === w} onClick={() => setWhich(w)}>{w === 'home' ? 'My trash' : 'Shared trash'}</Button>)}
      {owner && <Button size="sm" variant="secondary" onClick={() => setConfirm(true)}>Ask to empty this trash</Button>}
    </div>
    {filed && <p role="status">Request {filed} filed. Nothing is deleted until a person approves it in the Sharing tab.</p>}
    <Load res={items} what="Loading the trash">{(rows: TrashItem[]) => rows.length === 0 ? <p>The trash is empty.</p> : <ul>
      {rows.map((t) => <li key={t.id}><strong>{t.name}</strong> from {t.path} · {human(t.size)} · trashed {when(t.trashed_at)} · deleted for good {when(t.purge_at)}{' '}
        <Button size="sm" variant="secondary" aria-label={`Restore ${t.name}`} onClick={() => void run(async () => { await api.restore(t.id); await items.reload(); }, `Could not restore ${t.name}`)}>Restore</Button></li>)}
    </ul>}</Load>
    <Dialog role="alertdialog" open={owner && confirm} onClose={() => setConfirm(false)} title="Ask to empty the trash for good" description="This files a request. Nothing is deleted until it is approved, and what it deletes is shown to the approver first."
      actions={<Button onClick={ask}>File the request</Button>}><p>Trash: {which === 'home' ? 'mine' : 'shared'}.</p></Dialog>
  </Card>;
}

function ShareLinks({ api, run, onRequested }: { api: FilesApi; run: Run; onRequested: () => void }) {
  const links = usePoll(() => api.shares(), 30_000);
  const [ending, setEnding] = useState<ShareLink>();
  const [endRequest, setEndRequest] = useState('');
  return <Card title="Share links" aside={<span className="om-hint">Create one from a file in Files, with Share link.</span>}>
    <Load res={links} what="Loading share links">{(rows) => rows.length === 0 ? <p>No share links.</p> : <ul>
      {rows.map((l) => <li key={l.id}><strong>{l.name}</strong> · <StatusPill tone={l.state === 'active' ? 'ok' : 'neutral'} label={l.state} /> · {l.items.length} item{l.items.length === 1 ? '' : 's'}{l.password ? ' · password' : ''} · opened {l.opened_count} time{l.opened_count === 1 ? '' : 's'} · expires {when(l.expires_at)}{' '}
        {l.state === 'active' && <Button size="sm" variant="secondary" aria-label={`End share link ${l.name}`} onClick={() => setEnding(l)}>End link</Button>}</li>)}
    </ul>}</Load>
    {endRequest && <p role="status">Request {endRequest} filed. The link works until the owner approves or it expires.</p>}
    <Dialog role="alertdialog" open={!!ending} onClose={() => setEnding(undefined)} title={`End the link ${ending?.name ?? ''}?`} description="The link stops working after the owner approves the request."
      actions={<Button onClick={() => void run(async () => { const r = await api.revokeShare(ending!.id); setEndRequest(r.id); setEnding(undefined); onRequested(); await links.reload(); }, 'Could not request to end the link')}>Request to end link</Button>}><p>Created {ending ? when(ending.created_at) : ''}.</p></Dialog>
  </Card>;
}

function Sharing({ api, run, person, roots, canShare, owner }: { api: FilesApi; run: Run; person?: string; roots: FileRoot[]; canShare: boolean; owner: boolean }) {
  const grants = usePoll(() => api.grants(), 30_000);
  const reqs = usePoll(() => api.requests(), 15_000);
  const [form, setForm] = useState(false);
  const [subject, setSubject] = useState<'app' | 'agent'>('app');
  const [subjectId, setSubjectId] = useState('');
  const [rootId, setRootId] = useState(roots[0]?.root ?? 'shared');
  const [path, setPath] = useState('/');
  const [access, setAccess] = useState<'r' | 'rw'>('r');
  const [reason, setReason] = useState('');
  const [deciding, setDeciding] = useState<FileRequest>();
  const [shareRevision, setShareRevision] = useState(0);
  const pending = useRef<string | undefined>(undefined);
  const reload = () => { void grants.reload(); void reqs.reload(); };
  const send = () => void run(async () => {
    pending.current ??= uuid4();
    await api.requestGrant({ subject: { kind: subject, id: subjectId.trim() }, root: rootId, path, access, ...(reason.trim() ? { reason: reason.trim() } : {}) }, pending.current);
    pending.current = undefined; setForm(false); reload();
  }, 'Could not file the request');
  const decide = (r: FileRequest, how: 'approve' | 'deny' | 'cancel') => void run(async () => {
    await (how === 'approve' ? api.approve(r) : how === 'deny' ? api.deny(r.id) : api.cancel(r.id));
    if (how === 'approve' && r.type.startsWith('files.shares.')) setShareRevision((n) => n + 1);
    setDeciding(undefined); reload();
  }, `Could not ${how} the request`);
  return <>
    <Card title="Who can reach these files" aside={owner && <Button size="sm" onClick={() => { pending.current = undefined; setForm(true); }}>Request folder access</Button>}>
      <Load res={grants} what="Loading grants">{(rows) => rows.length === 0 ? <p>No app or agent has folder access.</p> : <ul>
        {rows.map((g) => <li key={g.id}><strong>{g.subject.kind} {g.subject.id}</strong> · {g.access === 'rw' ? 'read and write' : 'read only'} · {g.root}:{g.path}{' '}
          <Button size="sm" variant="secondary" aria-label={`Revoke access for ${g.subject.id}`} onClick={() => void run(async () => { await api.revoke(g.id); reload(); }, 'Could not revoke')}>Revoke</Button></li>)}
      </ul>}</Load>
    </Card>
    {canShare && <ShareLinks key={shareRevision} api={api} run={run} onRequested={() => void reqs.reload()} />}
    <Card title="Requests">
      <Load res={reqs} what="Loading requests">{(rows) => rows.length === 0 ? <p>No file requests.</p> : <ul>
        {rows.map((r) => <li key={r.id}><StatusPill tone={r.state === 'awaiting_approval' ? 'warn' : 'neutral'} label={stateWords(r.state)} /> {r.plan.summary ?? r.type}
          {r.reason ? ` · "${r.reason}"` : ''} · risk {r.risk} · asked by {r.requested_by.id} · expires {when(r.expires_at)}{' '}
          {(!owner || r.state !== 'awaiting_approval') && <><Button size="sm" variant="secondary" aria-label={`Details of request ${r.id}`} onClick={() => setDeciding(r)}>Details</Button>{' '}</>}
          {r.state === 'awaiting_approval' && <>
            {owner && <Button size="sm" aria-label={`Review request ${r.id}`} onClick={() => setDeciding(r)}>Review</Button>}{' '}
            {r.requested_by.id === person && <Button size="sm" variant="secondary" aria-label={`Cancel request ${r.id}`} onClick={() => decide(r, 'cancel')}>Cancel request</Button>}</>}</li>)}
      </ul>}</Load>
    </Card>
    <Dialog open={owner && form} onClose={() => setForm(false)} title="Request folder access" description="This files a request. The app or agent gets nothing until a person approves it."
      actions={<Button disabled={!subjectId.trim()} onClick={send}>File the request</Button>}>
      <label htmlFor="grant-kind">Gives access to</label>
      <select id="grant-kind" value={subject} onChange={(e) => setSubject(e.target.value as 'app' | 'agent')}><option value="app">An app</option><option value="agent">An agent</option></select>
      <TextField id="grant-subject" label={subject === 'app' ? 'App id' : 'Agent id'} value={subjectId} onChange={setSubjectId} />
      <label htmlFor="grant-root">Space</label>
      <select id="grant-root" value={rootId} onChange={(e) => setRootId(e.target.value)}>{roots.filter((r) => r.kind !== 'grant').map((r) => <option key={r.root} value={r.root}>{r.name}</option>)}</select>
      <TextField id="grant-path" label="Folder" value={path} onChange={setPath} />
      <label htmlFor="grant-access">Access</label>
      <select id="grant-access" value={access} onChange={(e) => setAccess(e.target.value as 'r' | 'rw')}><option value="r">Read only</option><option value="rw">Read and write</option></select>
      <TextField id="grant-reason" label="Reason (optional)" value={reason} onChange={setReason} />
    </Dialog>
    {deciding && <RequestDialog key={deciding.id} api={api} listed={deciding} owner={owner} person={person} decide={decide} onClose={() => setDeciding(undefined)} />}
  </>;
}

const STATE_WORDS: Record<string, string> = {
  awaiting_approval: 'Waiting for a decision', accepted: 'Approved, being carried out', approved: 'Approved', executed: 'Done', succeeded: 'Done',
  denied: 'Turned down', cancelled: 'Withdrawn', expired: 'Expired before anyone decided', failed: 'Approved, but it could not be carried out',
};
const stateWords = (state: string) => STATE_WORDS[state] ?? state.replace(/_/g, ' ');

/** One request in full. It opens on the copy from the list and re-reads it from the box (GET /v1/files/requests/{id}),
 *  so an owner decides on the plan as it is now; approving still sends the fingerprint shown, and the box refuses a moved plan. */
function RequestDialog({ api, listed, owner, person, decide, onClose }: {
  api: FilesApi; listed: FileRequest; owner: boolean; person?: string;
  decide: (r: FileRequest, how: 'approve' | 'deny' | 'cancel') => void; onClose: () => void;
}) {
  const fresh = usePoll(() => api.request(listed.id), 0);
  const r = fresh.data ?? listed;
  const moved = fresh.data !== undefined && fresh.data.plan_sha256 !== listed.plan_sha256;
  const waiting = r.state === 'awaiting_approval';
  const canDecide = owner && waiting;
  const canCancel = waiting && r.requested_by.id === person;
  return <Dialog role="alertdialog" open onClose={onClose} title={canDecide ? 'Review this request' : 'Request details'}
    description={canDecide ? 'Approving applies exactly this plan. If it changed since you opened it, the hub refuses.' : 'What was asked, by whom, and where it stands.'}
    actions={canDecide ? <><Button variant="secondary" onClick={() => decide(r, 'deny')}>Deny</Button><Button onClick={() => decide(r, 'approve')}>Approve this plan</Button></>
      : canCancel ? <Button variant="secondary" onClick={() => decide(r, 'cancel')}>Withdraw request</Button> : undefined}>
    {fresh.data === undefined && !fresh.error && <p role="status" className="om-hint">Checking the box for the latest version…</p>}
    {fresh.error && <p role="status" className="om-hint">Could not re-read this request from the box. Showing it as listed.</p>}
    {moved && <p role="alert">This request changed since the list loaded. You are seeing the current plan.</p>}
    <p>{r.plan.summary ?? r.type}</p>
    {r.plan.items && <>
      <ul>{r.plan.items.map((item, i) => <li key={i}>{item.path ? `${item.root ?? 'shared'}:${item.path}` : item.hash ?? (item.kind === 'photo' ? 'Private photo' : 'Private file')}</li>)}</ul>
      {r.type.startsWith('files.shares.') && <p>{r.plan.password ? 'Password required to open the link.' : 'Anyone with the link can open it.'}</p>}
    </>}
    <dl className="om-facts">
      <div><dt>Status</dt><dd>{stateWords(r.state)}</dd></div>
      <div><dt>Asked by</dt><dd>{r.requested_by.kind === 'person' ? '' : `${r.requested_by.kind} `}{r.requested_by.id}</dd></div>
      {r.reason && <div><dt>Reason given</dt><dd>{r.reason}</dd></div>}
      {r.deny_reason && <div><dt>Why it was turned down</dt><dd>{r.deny_reason}</dd></div>}
      <div><dt>Risk</dt><dd>{r.risk}</dd></div>
      {waiting && <div><dt>Expires</dt><dd>{when(r.expires_at)}</dd></div>}
    </dl>
    <p className="om-hint">Plan {r.plan_sha256.slice(0, 19)}…</p>
  </Dialog>;
}

/** What the box read from a photo or video in the preview (GET /v1/files/details); says nothing when it cannot. */
function FileFacts({ api, root, path }: { api: FilesApi; root: string; path: string }) {
  const load = useCallback(() => api.details(root, path), [api, root, path]);
  const { details, failed } = useMediaDetails(load);
  return <MediaFacts details={details} failed={failed} />;
}
