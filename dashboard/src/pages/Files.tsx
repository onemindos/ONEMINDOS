// SPDX-License-Identifier: Apache-2.0
// The Files window (FILES-01, D-016): browse, upload over tus, download, preview, trash, and ask for
// folder access. The owner reviews rename, share link, folder grant and permanent trash requests in
// Sharing. Approvals are bound to the reviewed plan.
import { useCallback, useEffect, useId, useMemo, useRef, useState, type DragEvent, type KeyboardEvent, type MouseEvent, type PointerEvent, type RefObject } from 'react';
import { Download, Images, FolderOpen, UsersRound } from 'lucide-react';
import { createPortal } from 'react-dom';
import { useLocation, useNavigate } from 'react-router';
import { uuid4, type components } from '@onemind/sdk';
import { Button, Card, ContextMenu, Dialog, Icon, Meter, PageHeader, StatusPill, TableScroll, type ContextAction } from '@onemind/ui';
import { FilesApi, human, UploadCancelled, type CreatedShare, type Entry, type FileRequest, type FileRoot, type ShareLink, type TrashItem } from '../files/api';
import { fileLocation, fileLocationPath, fileLocationRoot, type FileLocation } from '../files/location';
import { SendToFile } from './FilesSendTo';
import { postDocument } from '../files/office';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { useShell } from '../shell/Shell';
import { inKiosk } from '../shell/lock/state';
import { FilesQuotas } from './FilesQuotas';
import { NoLongerThere } from './FileDownload';
import { FilesDownloads } from './FilesDownloads';
import { FilesBackup, primaryFact, useBackupState } from './files/FilesAtlas';
import { FilesFrame, FilesMenu, type FileView, type Place } from './files/FilesFrame';
import { FilesSearch, RecentResults } from './files/FilesResults';
import { FileViewer } from './files/FileViewer';
import { showEntry } from './files/visibility';
import { EntryArt, EntryName, entryKind, fileWhen, spaceLabel } from './files/FileRow';
import { changeFiles, fileDragType, mayMoveTo, undoFiles, type FileActionResult, type FileBatch, type FileDestination } from './files/fileActions';
import { MoveFiles } from './files/MoveFiles';
import { SmallerCopies, availableSmallerCopies } from './files/SmallerCopies';
import { useHub } from '../data/hub';
import { copiesOf } from './files/backupFacts';
import { FileHistory } from './files/FileHistory';
import { useAddToHome } from '../screens/home/AddToHome';
import { Load, TextField, useRun } from './parts';

type Tab = 'files' | 'documents' | 'trash' | 'sharing' | 'downloads' | 'held' | 'quotas' | 'recent';
type Office = components['schemas']['OfficeEngineView'];
const parent = (p: string) => p.replace(/\/[^/]+$/, '') || '/';
const when = (iso: string) => (Number.isNaN(Date.parse(iso)) ? iso : new Date(iso).toLocaleString());
const hasDownloads = (entries: Entry[]) => entries.some(entry => entry.path === '/Downloads' && entry.type === 'dir');
const kioskTransfer = "Not at the box's own screen.";
const arrows: Partial<Record<string, number>> = { ArrowUp: -1, ArrowDown: 1, ArrowLeft: -1, ArrowRight: 1 };

export function Files() {
  const { token, person, mock, account, principal } = useSignedIn();
  const { role } = useShell();
  const location = useLocation();
  const [hiddenChoice, setHiddenChoice] = useState<{ person: string; token: string; shown: boolean }>();
  const showHidden = hiddenChoice?.person === person && hiddenChoice.token === token && hiddenChoice.shown;
  const toggleHidden = () => setHiddenChoice({ person, token, shown: !showHidden });
  const nativeViewer = location.state?.filesViewer;
  const viewer = nativeViewer && typeof nativeViewer.base === 'string' ? fileLocation(new URLSearchParams(location.search)) : undefined;
  const search: string = viewer ? nativeViewer.base : location.search;
  const pathname = viewer && nativeViewer.basePath === '/files/trash' ? '/files/trash' : location.pathname;
  if (mock) return <><PageHeader title={pathname === '/files/trash' ? 'Trash' : 'Files'} /><p role="status">Connect to a real hub to browse files. Demo mode has no file storage.</p></>;
  const query = new URLSearchParams(search);
  const linked = query.has('root') || query.has('path');
  const target = linked ? fileLocation(query) ?? null : undefined;
  const download = query.get('download') ?? undefined;
  const reveal = query.get('select') === '1' || query.get('show') === '1';
  // A search can pick the same address again after the user moves elsewhere in its folder.
  const selectionKey = reveal ? (viewer && typeof nativeViewer.baseKey === 'string' ? nativeViewer.baseKey : location.key) : '';
  return <LiveFiles key={JSON.stringify([person, token, pathname, search, selectionKey])} token={token} person={account?.id ?? principal?.id} role={role} target={target} download={download} viewer={viewer} base={search} basePath={pathname} reveal={reveal} showHidden={showHidden} toggleHidden={toggleHidden} initialTab={pathname === '/files/trash' ? 'trash' : 'files'} />;
}

// #1232: every person role uses Files for their own data. A guest has no Home (so no trash of their own) and
// only an owner stores limits or decides a request; the hub enforces all of it, this only decides what is offered.
function LiveFiles({ token, person, role, target, download, viewer, base, basePath, reveal, showHidden, toggleHidden, initialTab }: {
  token: string; person?: string; role: string | null | undefined; target?: FileLocation | null; download?: string; viewer?: FileLocation; base: string; basePath: string; reveal: boolean; showHidden: boolean; toggleHidden: () => void; initialTab: Tab;
}) {
  const owner = role === 'owner';
  const canUseSharedTrash = owner || role === 'adult';
  const canUseTrash = canUseSharedTrash || role === 'teen' || role === 'child';
  const canDownload = owner || role === 'adult' || role === 'teen' || role === 'child';
  const canSeeHeld = role !== 'guest' || !!download; // a guest comes here only from the message about their own held file
  const canShare = owner || role === 'adult'; // share links (#1310): the owner and adults ask, the owner approves
  const api = useMemo(() => new FilesApi(token), [token]);
  const run = useRun();
  const cookie = usePoll(() => person && role !== 'agent' ? api.cookieFor(person) : Promise.resolve(false), 0);
  const reloadCookie = cookie.reload;
  useEffect(() => { if (person && role !== 'agent') void reloadCookie(); }, [person, role, reloadCookie]);
  const roots = usePoll(() => api.roots(), 60_000);
  const engine = usePoll(() => owner ? api.officeEditor() : Promise.resolve(undefined), owner ? 60_000 : 0);
  const office = owner && engine.data?.origin ? engine.data : undefined;
  type Visit = { tab: Tab; place?: string };
  const [visits, setVisits] = useState<{ list: Visit[]; at: number }>({ list: [{ tab: download ? 'held' as const : initialTab }], at: 0 });
  const here = visits.list[visits.at] ?? { tab: initialTab };
  const { tab, place: selectedPlace } = here;
  const visit = (tab: Tab, place = selectedPlace) => setVisits(state => {
    const current = state.list[state.at];
    if (current?.tab === tab && current.place === place) return state;
    return { list: [...state.list.slice(0, state.at + 1), { tab, place }], at: state.at + 1 };
  });
  const previousPlace = visits.at > 0 ? () => setVisits(state => ({ ...state, at: state.at - 1 })) : undefined;
  const nextPlace = visits.at < visits.list.length - 1 ? () => setVisits(state => ({ ...state, at: state.at + 1 })) : undefined;

  const [search, setSearch] = useState('');
  const [useRecent, setUseRecent] = useState(false);
  const [moving, setMoving] = useState<FileBatch>();
  const [dropTrash, setDropTrash] = useState<FileBatch>();
  const [result, setResult] = useState<FileActionResult>();
  const [operation, setOperation] = useState('Moved');
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const dragged = useRef<FileBatch | undefined>(undefined);
  const apply = async (batch: FileBatch, destination: FileDestination) => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    try {
      const changed = await changeFiles(api, batch, destination);
      setOperation(destination === 'trash' ? 'Moved to Trash' : 'Moved');
      setResult(changed);
      setRevision(value => value + 1);
      void roots.reload();
    } finally { busyRef.current = false; setBusy(false); }
  };
  const undo = async () => {
    if (busyRef.current || !result?.undo.length) return;
    busyRef.current = true;
    setBusy(true);
    try {
      const reversed = await undoFiles(api, result.undo);
      setOperation('Undid changes to');
      setResult(reversed);
      setRevision(value => value + 1);
      void roots.reload();
    } finally { busyRef.current = false; setBusy(false); }
  };
  const dragOptions = (destination: FileDestination) => ({
    dragOver: (event: DragEvent) => {
      if (!dragged.current || !Array.from(event.dataTransfer.types).includes(fileDragType) || !mayMoveTo(dragged.current, destination)) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = 'move';
    },
    drop: (event: DragEvent) => {
      const batch = dragged.current;
      if (!batch || !Array.from(event.dataTransfer.types).includes(fileDragType) || !mayMoveTo(batch, destination)) return;
      event.preventDefault();
      event.stopPropagation();
      dragged.current = undefined;
      if (destination === 'trash') setDropTrash(batch);
      else void apply(batch, destination);
    },
  });
  const actions = { dragged, dragOptions, apply, setMoving, revision, busy };
  const requests = usePoll(() => canShare ? api.requests() : Promise.resolve([]), canShare ? 30_000 : 0);
  const changed = () => { void roots.reload(); if (canShare) void requests.reload(); };
  const rs = roots.error?.status === 403 ? [] : roots.data ?? [];
  const home = rs.find(r => r.kind === 'home' && r.path === '/');
  const homeRoot = canDownload ? home?.root : undefined;
  const [homeListing, setHomeListing] = useState<{ root: string; downloads: boolean }>();
  const [checkingDownloads, setCheckingDownloads] = useState(false);
  const noteFolder = useCallback((root: string, path: string, entries: Entry[]) => {
    if (!homeRoot || root !== homeRoot || path !== '/') return;
    const downloads = hasDownloads(entries);
    setHomeListing(previous => previous?.root === root && previous.downloads === downloads ? previous : { root, downloads });
  }, [homeRoot]);
  const knownDownloads = homeListing?.root === homeRoot ? homeListing?.downloads : undefined;
  const wantsDownloads = checkingDownloads || tab === 'downloads';
  const downloadsLookup = useRef(new Map<string, Promise<boolean>>());
  const downloadsCheck = usePoll(async () => {
    if (!homeRoot) return false;
    if (!wantsDownloads || knownDownloads !== undefined) return undefined;
    let lookup = downloadsLookup.current.get(homeRoot);
    if (!lookup) {
      // Use the parent when entering from elsewhere, without probing a missing child.
      lookup = api.folder(homeRoot, '/').then(hasDownloads);
      downloadsLookup.current.set(homeRoot, lookup);
      void lookup.catch(() => downloadsLookup.current.delete(homeRoot));
    }
    return lookup;
  }, 0);
  const lookForDownloads = downloadsCheck.reload;
  useEffect(() => { if (homeRoot && wantsDownloads && knownDownloads === undefined) void lookForDownloads(); },
    [homeRoot, wantsDownloads, knownDownloads, lookForDownloads]);
  const downloadsReady = knownDownloads === undefined ? downloadsCheck : { ...downloadsCheck, data: knownDownloads, loading: false, error: undefined };
  const downloadsSupport = { noteFolder, noteDrag: () => setCheckingDownloads(true) };
  const rootKey = (r: FileRoot) => JSON.stringify([r.root, r.path]);
  const directoryHistory = useRef(new Map<string, FolderTrail>());
  const browserHistory = (space: FileRoot) => {
    const id = JSON.stringify([active, space.root, space.path]);
    return { get: () => directoryHistory.current.get(id), save: (trail: FolderTrail) => directoryHistory.current.set(id, trail) };
  };
  const root = rs.find(r => rootKey(r) === selectedPlace);
  const current = root ?? (target ? fileLocationRoot(target, rs) : target === null ? undefined : home ?? rs[0]);
  const showTarget = !selectedPlace && target !== undefined;
  const active = tab === 'documents' && !office ? 'files' : tab;
  const destinations = rs.filter(r => r.path === '/' && (r.kind === 'home' || r.kind === 'shared'));
  const to = (id: Tab, label: string, icon: Place['icon'], count?: number): Place => ({
    id, label, icon, count,
    pick: () => { visit(id); if (id === 'recent') setUseRecent(true); },
    ...(id === 'trash' ? dragOptions('trash') : id === 'downloads' && home?.writable && downloadsReady.data
      ? dragOptions({ root: home.root, path: '/Downloads' }) : {}),
  });
  const rootPlace = (r: FileRoot): Place => ({
    id: rootKey(r), label: spaceLabel(r), icon: r.kind === 'home' ? 'home' : r.kind === 'shared' ? UsersRound : 'link',
    pick: () => visit('files', rootKey(r)),
    ...(r.writable ? dragOptions({ root: r.root, path: r.path }) : {}),
  });
  const groups = [
    { label: 'Mine', places: [
      ...(home ? [rootPlace(home)] : []),
      ...(destinations.length ? [to('recent', 'Recent', 'clock')] : []),
      ...(canDownload ? [to('downloads', 'Downloads', Download)] : []),
      ...(canSeeHeld ? [to('held', 'Held downloads', Download)] : []),
      ...(canUseTrash ? [to('trash', 'Trash', 'trash')] : []),
    ] },
    { label: 'Family', places: [
      ...rs.filter(r => r.kind !== 'home').map(rootPlace),
      to('sharing', 'Sharing', 'people', requests.error ? undefined : requests.data?.filter(r => r.state === 'awaiting_approval').length),
    ] },
    { label: 'Apps', places: [
      { id: 'photos', label: 'Photos', icon: Images, href: '/photos' },
      { id: 'notes', label: 'Notes', icon: 'notes', href: '/apps/notes' },
    ] satisfies Place[] },
  ];
  const menu = [
    { label: showHidden ? 'Hide hidden files' : 'Show hidden files', run: toggleHidden },
    ...(office ? [{ label: 'Documents', run: () => { setSearch(''); visit('documents'); } }] : []),
    ...(owner ? [{ label: 'Storage limits', run: () => { setSearch(''); visit('quotas'); } }] : []),
  ];
  const folderMenu = (active === 'files' || active === 'documents') && (roots.loading || !!current)
    || active === 'downloads' && downloadsReady.data === true;
  return <FilesBackup><FilesFrame groups={groups} active={active === 'files' && current ? rootKey(current) : active}
    search={search} onSearch={setSearch} previous={previousPlace} next={nextPlace} actions={menu} folderMenu={folderMenu} showMaintenance={canUseSharedTrash}>{slots => <>
    {owner && engine.error?.reason === 'office_engine_unavailable' && <p role="status">The configured office engine is unavailable.</p>}
    {result && <section className="files-operation" aria-label="File changes">
      <span role="status">{result.completed > 0 ? `${operation} ${result.completed} ${result.completed === 1 ? 'item' : 'items'}.` : 'No change was confirmed.'}</span>{' '}
      {result.undo.length > 0 && <Button size="sm" disabled={busy} onClick={() => void undo()}>{operation === 'Undid changes to' ? 'Retry undo' : 'Undo'}</Button>}
      {result.failed.length > 0 && <details><summary>{result.failed.length} could not be completed</summary><ul>
        {result.failed.map((error, index) => <li key={index}>{error}</li>)}
      </ul></details>}
    </section>}
    {moving && <MoveFiles api={api} spaces={rs.filter(r => r.writable)} batch={moving} close={() => setMoving(undefined)} move={dest => {
      const batch = moving; setMoving(undefined); void apply(batch, dest);
    }} />}
    {dropTrash && <Dialog role="alertdialog" open onClose={() => setDropTrash(undefined)}
      title={`Move ${dropTrash.entries.length} ${dropTrash.entries.length === 1 ? 'item' : 'items'} to the trash?`}
      actions={<Button disabled={busy} onClick={() => {
        const batch = dropTrash; setDropTrash(undefined); void apply(batch, 'trash');
      }}>Move to trash</Button>}>They can be restored until the trash is emptied or their retention ends.</Dialog>}
    {search && <FilesSearch key={search} token={token} query={search} roots={rs} showHidden={showHidden} />}
    {useRecent && <RecentResults key={JSON.stringify(rs.map(r => [r.root, r.path]))} api={api} spaces={rs} showHidden={showHidden} active={!search && active === 'recent'} />}
    <div hidden={!!search}>
      {(active === 'files' || active === 'documents') && <Load res={roots} what="Loading your spaces">{() => <>
        {roots.error && <p role="status">Could not refresh your spaces. <Button size="sm" onClick={() => void roots.reload()}>Retry</Button></p>}
        {current
          ? (showTarget && target && active === 'files'
            ? <FileLinkBrowser key={JSON.stringify([current.root, current.path])} api={api} space={current} run={run} canShare={canShare} onChanged={changed}
              path={target.path} person={person} reveal={reveal} office={office} native={cookie.data === true} viewer={viewer} base={base} basePath={basePath} routeHistory={browserHistory(current)} actions={actions}
              pageMenu={menu} previousPlace={previousPlace} nextPlace={nextPlace} searching={!!search} showHidden={showHidden} {...downloadsSupport} {...slots} />
            : <Browser key={JSON.stringify([active, current.root, current.path])} api={api} space={current} run={run} canShare={canShare}
              office={office} documents={active === 'documents'} onChanged={changed} native={cookie.data === true} viewer={viewer} base={base}
              basePath={basePath} routeHistory={browserHistory(current)} actions={actions} pageMenu={menu} previousPlace={previousPlace} nextPlace={nextPlace} searching={!!search} showHidden={showHidden} {...downloadsSupport} {...slots} />)
          : <p role="status">{showTarget ? (target === null ? 'This file link is invalid.' : 'That file location is unavailable to this account.') : 'No space is available to this account.'}</p>}
      </>}</Load>}
      {active === 'trash' && (canUseTrash ? <TrashTab api={api} run={run} canUseSharedTrash={canUseSharedTrash} owner={owner} />
        : role !== undefined && <p>This account has no personal trash.</p>)}
      {active === 'downloads' && canDownload && <>
        <FilesDownloads api={api} run={run} owner={owner} me={person} />
        <Load res={downloadsReady} what="Checking the Downloads folder">{exists => home && exists
          ? <Browser initialDir="/Downloads" api={api} space={home} run={run} canShare={canShare} office={office} onChanged={changed}
            native={cookie.data === true} viewer={viewer} base={base} basePath={basePath} routeHistory={browserHistory(home)} actions={actions} pageMenu={menu}
            previousPlace={previousPlace} nextPlace={nextPlace} searching={!!search} showHidden={showHidden} {...downloadsSupport} {...slots} />
          : <p>Nothing downloaded yet.</p>}</Load>
      </>}
      {active === 'held' && canSeeHeld && <FilesDownloads api={api} run={run} owner={owner} me={person} focus={download} />}
      {active === 'quotas' && owner && <FilesQuotas api={api} run={run} />}
      {active === 'sharing' && <Sharing api={api} run={run} person={person} roots={rs} canShare={canShare} owner={owner} />}
    </div>
  </>}</FilesFrame></FilesBackup>;
}

type Run = ReturnType<typeof useRun>;
type FolderTrail = { paths: string[]; at: number };
type BrowserActions = {
  dragged: { current: FileBatch | undefined };
  dragOptions: (destination: FileDestination) => { dragOver: (event: DragEvent) => void; drop: (event: DragEvent) => void };
  apply: (batch: FileBatch, destination: FileDestination) => Promise<void>;
  setMoving: (batch: FileBatch) => void;
  revision: number;
  busy: boolean;
};

interface BrowserProps {
  api: FilesApi;
  space: FileRoot;
  run: Run;
  canShare: boolean;
  onChanged: () => void;
  office?: Office;
  documents?: boolean;
  nav: HTMLElement | null;
  footer: HTMLElement | null;
  menu: HTMLElement | null;
  pageMenu: ContextAction[];
  previousPlace?: () => void;
  nextPlace?: () => void;
  searching: boolean;
  searchOpen: boolean;
  clearSelection: RefObject<(() => void) | undefined>;
  showHidden: boolean;
  noteFolder: (root: string, path: string, entries: Entry[]) => void;
  noteDrag: () => void;
  setBrowser: (mounted: boolean) => void;
  overlay: HTMLElement | null;
  selection: HTMLElement | null;
  view: FileView;
  actions: BrowserActions;
  native: boolean;
  viewer?: FileLocation;
  base: string;
  basePath: string;
  routeHistory: { get: () => FolderTrail | undefined; save: (trail: FolderTrail) => void };
}

function FileLinkBrowser({ path, person, reveal, ...props }: BrowserProps & { path: string; person?: string; reveal: boolean }) {
  const entry = usePoll(() => props.api.stat(props.space.root, path), 0);
  if (!entry.data && entry.error?.status === 404) return <NoLongerThere person={person} />;
  return <Load res={entry} what="Opening the file location">{(item) => item.type === 'dir'
    ? <Browser {...props} initialDir={item.path} />
    : item.type === 'file'
      ? <Browser {...props} initialDir={parent(item.path)} initialPreview={reveal ? undefined : item} initialSelection={item.path} />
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

function Browser({ api, space, run, canShare, onChanged, office, documents, nav, footer, menu, pageMenu, previousPlace, nextPlace, searching, searchOpen, clearSelection, showHidden, noteFolder, noteDrag, setBrowser, overlay, selection, view, actions, native, viewer, base, basePath, routeHistory, initialDir = space.path, initialPreview, initialSelection }: BrowserProps & {
  initialDir?: string; initialPreview?: Entry; initialSelection?: string;
}) {
  const { role } = useShell();
  const kiosk = inKiosk();
  useEffect(() => { setBrowser(true); return () => setBrowser(false); }, [setBrowser]);
  const mayWrite = space.writable || role === 'owner' || role === 'adult' || role === 'child' || role === 'teen';
  const readOnly = space.writable ? undefined : 'Read-only here.';
  const { account, principal } = useSignedIn();
  const actor = account ?? principal;
  const homeEligible = space.writable && (space.root === 'shared' || (actor?.kind === 'person' && space.root === `home:${actor.id}`));
  const { action: homeAction, dialog: homeDialog } = useAddToHome();
  const [trail, setTrail] = useState<FolderTrail>(() => routeHistory.get() ?? { paths: [initialDir], at: 0 });
  useEffect(() => { routeHistory.save(trail); }, [routeHistory, trail]);
  const dir = trail.paths[trail.at] ?? initialDir;
  const setDir = (path: string) => {
    setTrail(t => t.paths[t.at] === path ? t : { paths: [...t.paths.slice(0, t.at + 1), path], at: t.at + 1 });
    setSelected([]);
  };
  const [selected, setSelected] = useState<string[]>(initialSelection ? [initialSelection] : []);
  const [copySelection, setCopySelection] = useState<{ folder: string; entries: Entry[] }>();
  const anchor = useRef<string | undefined>(initialSelection);
  const touchPath = useRef<string | undefined>(undefined);
  useEffect(() => {
    const clear = () => { anchor.current = undefined; setSelected([]); };
    clearSelection.current = clear;
    return () => { if (clearSelection.current === clear) clearSelection.current = undefined; };
  }, [clearSelection]);
  const menuPress = useRef<Element | null>(null);
  const prefix = useRef({ time: 0, text: '' });
  const [focusPath, setFocusPath] = useState(initialSelection);
  const [sort, setSort] = useState<{ by: 'name' | 'mtime' | 'size' | 'kind'; desc: boolean }>({ by: 'name', desc: false });
  const listState = usePoll(async () => {
    const path = dir;
    return { path, files: await api.folder(space.root, path) };
  }, 30_000);
  const entries = { ...listState, data: listState.error?.status !== 403 && listState.data?.path === dir ? listState.data.files : undefined };
  useEffect(() => { if (entries.data) noteFolder(space.root, dir, entries.data); }, [dir, entries.data, noteFolder, space.root]);
  const contents = useRef<HTMLDivElement>(null);
  const revealed = useRef(false);
  const browser = useRef<HTMLDivElement>(null);
  const { now } = useHub();
  const navigate = useNavigate();
  const location = useLocation();
  const [quick, setQuick] = useState<Entry>();
  const [linkClosed, closeLink] = useState(false);
  const opener = useRef<HTMLElement | null>(null);
  const previewFocus = useRef<{ opener: HTMLElement | null } | undefined>(undefined);
  const [folderOpen, setFolderOpen] = useState(false);
  const [name, setName] = useState('');
  const [doomed, setDoomed] = useState<Entry[]>();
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
  const crumbs = dir.slice(space.path === '/' ? 0 : space.path.length).split('/').filter(Boolean);
  const frame = useRef<HTMLIFrameElement>(null);
  const frameName = useId();
  const [frameVersion, setFrameVersion] = useState(0);
  const [edited, setEdited] = useState<Entry>();
  const [opening, setOpening] = useState(false);
  const [officeError, setOfficeError] = useState('');
  useEffect(() => { void entries.reload(); }, [dir, actions.revision]); // eslint-disable-line react-hooks/exhaustive-deps
  const navigateViewer = (entry: Entry, replace = false) => {
    const baseKey = viewer && typeof location.state?.filesViewer?.baseKey === 'string' ? location.state.filesViewer.baseKey : location.key;
    void navigate(fileLocationPath({ root: space.root, path: entry.path }), {
      replace, state: { filesViewer: { base, basePath, baseKey } }, preventScrollReset: true,
    });
  };
  const closePreview = () => {
    previewFocus.current = { opener: opener.current };
    setQuick(undefined);
    if (viewer) void navigate(-1);
    else if (initialPreview && !linkClosed) {
      closeLink(true);
      void navigate(fileLocationPath({ root: space.root, path: initialPreview.path }, true), { replace: true, preventScrollReset: true });
    }
  };

  useEffect(() => () => uploading.current?.stop.abort(), []);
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
  const editorFor = (entry: Entry) => entry.type === 'file'
    && office?.extensions.includes(/\.([^.]+)$/.exec(entry.name)?.[1]?.toLowerCase() ?? '') ? office.origin : undefined;
  const open = (entry: Entry) => {
    const origin = editorFor(entry);
    if (entry.type === 'dir') { setDir(entry.path); setQuick(undefined); }
    else if (entry.type !== 'file') return;
    else if (documents && origin) void edit(entry, origin);
    else {
      opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      setQuick(undefined);
      navigateViewer(entry);
    }
  };
  const download = (e: Entry) => {
    if (native) {
      const a = document.createElement('a');
      a.href = api.downloadUrl(space.root, e.path); a.download = e.name; a.click();
      return;
    }
    // The current dashboard signs in with a bearer by default. Keep authenticated downloads
    // available until that session can travel with a native link as it does for cookie sign-in.
    void run(async () => {
      const url = URL.createObjectURL(await api.fetchBlob(space.root, e.path));
      const a = document.createElement('a');
      a.href = url; a.download = e.name; a.click();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    }, `Could not download ${e.name}`);
  };
  const upload = async (files: FileList | null) => {
    if (kiosk || !space.writable || uploading.current) return;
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
  const uploadLatest = useRef(upload);
  useEffect(() => { uploadLatest.current = upload; });
  useEffect(() => {
    const windowFrame = browser.current?.closest<HTMLElement>('.files-frame');
    if (!windowFrame || kiosk || !space.writable) return;
    const external = (event: globalThis.DragEvent) => event.dataTransfer && Array.from(event.dataTransfer.types).includes('Files');
    const over = (event: globalThis.DragEvent) => { if (external(event)) event.preventDefault(); };
    const drop = (event: globalThis.DragEvent) => {
      if (!external(event) || !event.dataTransfer?.files.length) return;
      event.preventDefault();
      void uploadLatest.current(event.dataTransfer.files);
    };
    windowFrame.addEventListener('dragover', over);
    windowFrame.addEventListener('drop', drop);
    return () => {
      windowFrame.removeEventListener('dragover', over);
      windowFrame.removeEventListener('drop', drop);
    };
  }, [kiosk, space.writable]);
  const files = (entries.data ?? []).filter(entry => showEntry(entry, showHidden) && (!documents || entry.type === 'dir' || editorFor(entry))).sort((a, b) => {
    if ((a.type === 'dir') !== (b.type === 'dir')) return a.type === 'dir' ? -1 : 1;
    const diff = sort.by === 'size' ? (a.size ?? 0) - (b.size ?? 0)
      : sort.by === 'kind' ? entryKind(a).localeCompare(entryKind(b))
      : a[sort.by].localeCompare(b[sort.by], undefined, { numeric: true });
    return (sort.desc ? -diff : diff) || a.name.localeCompare(b.name, undefined, { numeric: true });
  });
  const tabStop = files.find(entry => entry.path === focusPath) ?? files[0];
  const regular = files.filter(entry => entry.type === 'file');
  const activeFile = viewer?.root === space.root ? regular.find(entry => entry.path === viewer.path)
    : quick ?? (!linkClosed ? initialPreview : undefined);
  const fileAt = activeFile ? regular.findIndex(entry => entry.path === activeFile.path) : -1;
  const full = !quick;
  const editorOrigin = activeFile ? editorFor(activeFile) : undefined;
  const showNext = (entry: Entry) => {
    if (full) {
      if (viewer) navigateViewer(entry, true);
      else {
        closeLink(true);
        void navigate(fileLocationPath({ root: space.root, path: entry.path }), { replace: true, preventScrollReset: true });
      }
    } else setQuick(entry);
  };
  const picked = files.filter(file => selected.includes(file.path));
  const smallerCopies = space.writable && actor?.kind === 'person' && availableSmallerCopies(picked);
  const batch = (files: Entry[]): FileBatch => ({ root: space.root, entries: files });
  const renameEntry = (entry: Entry) => { setNewName(entry.name); setRenaming(entry); };
  const fileFocus = (entry: Entry) => {
    setFocusPath(entry.path);
    const row = Array.from(contents.current?.querySelectorAll<HTMLElement>('[data-file-path]') ?? [])
      .find(node => node.dataset.filePath === entry.path);
    row?.querySelector<HTMLButtonElement>('[data-file-open]')?.focus();
  };
  const quickLook = (entry: Entry) => {
    if (entry.type !== 'file') return;
    opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setQuick(entry);
  };
  const keyboard = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.defaultPrevented) return;
    if (!(event.target instanceof HTMLElement) || !event.currentTarget.contains(event.target)
      || event.target.closest('[data-context-trigger], input, textarea, a, th, [role=dialog]')) return;
    const path = event.target.closest<HTMLElement>('[data-file-path]')?.dataset.filePath;
    const at = files.findIndex(file => file.path === path);
    const file = files[at] ?? picked[0] ?? files[0];
    const delta = arrows[event.key];
    if (delta && files.length) {
      const grid = view === 'icons' && (event.key === 'ArrowUp' || event.key === 'ArrowDown')
        ? contents.current?.querySelector('.files-grid') : undefined;
      const columns = grid ? getComputedStyle(grid).gridTemplateColumns.trim().split(/\s+/).length : 1;
      const target = files[Math.max(0, Math.min(files.length - 1, at + delta * columns))];
      if (target) {
        fileFocus(target);
        if (event.shiftKey) {
          const first = Math.max(0, files.findIndex(entry => entry.path === (anchor.current ?? path)));
          const last = files.indexOf(target);
          setSelected(files.slice(Math.min(first, last), Math.max(first, last) + 1).map(entry => entry.path));
        } else { setSelected([target.path]); anchor.current = target.path; }
      }
    } else if (event.key === 'Escape') back();
    else if (!file) return;
    else if (event.key === 'Enter') open(file);
    else if (event.key === ' ') quickLook(file);
    else if (event.key === 'Delete' && space.writable && !actions.busy) setDoomed(picked.length ? picked : [file]);
    else if (event.key === 'F2' && space.writable && picked.length <= 1) renameEntry(file);
    else if (event.key.length === 1) {
      const now = Date.now();
      const previous = prefix.current;
      const char = event.key.toLocaleLowerCase();
      const text = now - previous.time > 650 || previous.text === char ? char : previous.text + char;
      prefix.current = { time: now, text };
      const match = [...files.slice(at + 1), ...files.slice(0, at + 1)].find(entry => entry.name.toLocaleLowerCase().startsWith(text));
      if (match) { fileFocus(match); setSelected([match.path]); anchor.current = match.path; }
    } else return;
    event.preventDefault(); event.stopPropagation();
  };
  const bytes = files.reduce((total, file) => total + (file.type === 'file' ? file.size ?? 0 : 0), 0);
  const backup = useBackupState();
  useEffect(() => {
    if (!initialSelection || !entries.data || revealed.current || activeFile) return;
    const selectedRow = Array.from(contents.current?.querySelectorAll<HTMLElement>('[data-file-path]') ?? [])
      .find(row => row.dataset.filePath === initialSelection);
    if (selectedRow) {
      revealed.current = true;
      selectedRow.scrollIntoView?.({ block: 'nearest' });
      selectedRow.querySelector<HTMLButtonElement>('[data-file-open]')?.focus({ preventScroll: true });
    }
  }, [initialSelection, entries.data, activeFile, showHidden]);
  useEffect(() => {
    if (activeFile || !previewFocus.current) return;
    const { opener } = previewFocus.current;
    previewFocus.current = undefined;
    // Back can commit after the next frame. Wait until the viewer has released inert.
    if (document.activeElement !== document.body) return;
    (opener?.isConnected ? opener : contents.current)?.focus({ preventScroll: true });
  }, [activeFile]);
  const newFolder = { label: 'New folder', unavailable: readOnly, run: () => { setName(''); setFolderOpen(true); } };
  const uploadFiles = { label: 'Upload files', unavailable: readOnly ?? (kiosk ? kioskTransfer : progress ? 'An upload is in progress.' : undefined),
    run: () => input.current?.click() };
  const refresh = { label: 'Refresh files', run: () => void entries.reload() };
  const up = { label: 'Up one folder', unavailable: dir === space.path ? 'Already at the top of this space.' : undefined,
    run: () => setDir(parent(dir)) };
  const folderActions = [...(mayWrite ? [newFolder, ...(!kiosk ? [uploadFiles] : [])] : []), refresh, up];
  const fileRow = (e: Entry, send?: () => void) => {
    const isFolder = e.type === 'dir';
    const openEntry = { label: 'Open', unavailable: opening && !isFolder ? 'A document is opening.' : undefined, run: () => open(e) };
    const fetchEntry = { label: 'Download', unavailable: kiosk ? kioskTransfer : undefined, run: () => download(e) };
    const sendEntry = send && { label: 'Send to…', run: send };
    const share = canShare && e.type === 'file' && { label: 'Share link', run: () => setSharing(e) };
    const rename = mayWrite && { label: 'Rename', unavailable: readOnly, run: () => renameEntry(e) };
    const versions = e.type === 'file' && { label: 'History', run: () => setHistory(e) };
    const trash = mayWrite && { label: 'Move to trash', unavailable: readOnly, run: () => setDoomed([e]) };
    const move = space.writable && { label: 'Move to…', run: () => actions.setMoving(batch([e])) };
    const addToHome = homeEligible && !entries.error && !kiosk && e.type === 'file' && homeAction({ kind: 'file', location: { root: space.root, path: e.path } });
    const candidates: (ContextAction | false | undefined)[] = [(isFolder || e.type === 'file') && openEntry, !kiosk && e.type === 'file' && fetchEntry, sendEntry, share, rename, versions, move, trash, addToHome];
    const toggle = () => setSelected(paths => paths.includes(e.path) ? paths.filter(path => path !== e.path) : [...paths, e.path]);
    const rowActions = [...candidates.filter((action): action is ContextAction => !!action), { label: 'Select', run: toggle }];
    return <ContextMenu key={e.path} label={e.name} kiosk={kiosk} actions={rowActions}>{(trigger, hint) => {
      const name = <button type="button" className={view === 'icons' ? 'om-btn files-tile-name' : 'files-list-name'}
        aria-label={`${e.type === 'file' || isFolder ? 'Open' : 'Select'} ${e.name}`} aria-pressed={selected.includes(e.path)}
        data-file-open="" tabIndex={tabStop?.path === e.path ? 0 : -1}
        onFocus={() => setFocusPath(e.path)}>
        <EntryArt entry={e} thumbnail={{ api, root: space.root, entry: e, native }} />
        <EntryName name={e.name} />
      </button>;
      const menu = <div className="files-row-menu"><button type="button" className="files-icon-button" {...hint}
        aria-label={`Actions for ${e.name}`} tabIndex={tabStop?.path === e.path ? 0 : -1} onClick={event => event.currentTarget.dispatchEvent(
          new KeyboardEvent('keydown', { key: 'ContextMenu', bubbles: true, cancelable: true }),
        )}>⋯</button></div>;
      const drop = isFolder && space.writable ? actions.dragOptions({ root: space.root, path: e.path }) : undefined;
      const rowTarget = (event: MouseEvent<HTMLElement>) => event.target instanceof Element && event.currentTarget.contains(event.target)
        && !event.target.closest('.files-row-menu') ? event.target : undefined;
      const attributes = {
        ...trigger, 'data-file-path': e.path, 'data-selected': selected.includes(e.path), draggable: space.writable && !actions.busy,
        onPointerDown: (event: PointerEvent<HTMLElement>) => {
          if (event.target instanceof Node && event.currentTarget.contains(event.target)) {
            touchPath.current = event.pointerType === 'touch' ? e.path : undefined;
          }
          trigger.onPointerDown?.(event);
        },
        onClick: (event: MouseEvent<HTMLElement>) => {
          const target = rowTarget(event);
          if (!target || event.button !== 0) return;
          const nameButton = target.closest('[data-file-open]');
          if (!nameButton) event.currentTarget.querySelector<HTMLButtonElement>('[data-file-open]')?.focus({ preventScroll: true });
          if ((isFolder || e.type === 'file') && ((event.detail === 0 && nameButton) || touchPath.current === e.path)) { open(e); return; }
          if (event.ctrlKey || event.metaKey) toggle();
          else if (event.shiftKey && anchor.current) {
            const first = Math.max(0, files.findIndex(file => file.path === anchor.current));
            const last = files.indexOf(e);
            setSelected(files.slice(Math.min(first, last), Math.max(first, last) + 1).map(file => file.path));
          } else { setSelected([e.path]); anchor.current = e.path; }
        },
        onDoubleClick: (event: MouseEvent<HTMLElement>) => {
          if (rowTarget(event) && touchPath.current !== e.path && !event.ctrlKey && !event.metaKey && !event.shiftKey) open(e);
        },
        onDragOver: drop?.dragOver, onDrop: drop?.drop,
        onDragStart: (event: DragEvent) => {
          if (!space.writable || actions.busy) { event.preventDefault(); return; }
          noteDrag();
          const entries = selected.includes(e.path) ? picked : [e];
          actions.dragged.current = batch(entries);
          setSelected(entries.map(file => file.path));
          event.dataTransfer.effectAllowed = 'move';
          event.dataTransfer.setData(fileDragType, 'selection');
        },
        onDragEnd: () => { actions.dragged.current = undefined; },
      };
      return view === 'icons' ? <div {...attributes} className="files-entry files-tile">{name}{menu}</div>
        : <tr {...attributes} className="files-entry"><td>{name}</td><td><time dateTime={e.mtime} title={when(e.mtime)}>{fileWhen(e.mtime, now)}</time></td>
          <td>{isFolder ? '' : human(e.size)}</td><td>{entryKind(e)}</td><td>{menu}</td></tr>;
    }}</ContextMenu>;
  };
  const back = () => {
    if (activeFile) { closePreview(); return; }
    if (trail.at > 0) setTrail(t => ({ ...t, at: t.at - 1 }));
    else if (initialSelection) void navigate('/files');
    else previousPlace?.();
    setSelected([]);
  };
  return <div className="files-browser" ref={browser}
    onPointerDownCapture={event => {
      menuPress.current = event.target instanceof Element ? event.target.closest('.om-context-menu [role="menuitem"]') : null;
    }}
    onClickCapture={event => {
      if (event.detail === 0 || !(event.target instanceof Element)) return;
      const item = event.target.closest('.om-context-menu [role="menuitem"]');
      // A touch menu can be moved under the finger to fit the viewport. Its first item needs a separate press.
      if (item && menuPress.current !== item && contents.current?.querySelector('[data-file-path][data-context-held]')) {
        event.preventDefault();
        event.stopPropagation();
      }
    }}>
    {nav && !searching && createPortal(<>
      <button type="button" className="files-icon-button" aria-label="Back" title="Back" disabled={trail.at === 0 && !initialSelection && !activeFile && !previousPlace} onClick={back}>‹</button>
      <button type="button" className="files-icon-button" aria-label="Forward" title="Forward" disabled={trail.at >= trail.paths.length - 1 && !nextPlace} onClick={() => {
        setQuick(undefined); setSelected([]);
        if (trail.at < trail.paths.length - 1) setTrail(t => ({ ...t, at: t.at + 1 }));
        else nextPlace?.();
      }}>›</button>
      <nav className="files-crumbs" aria-label="Folder path">
        <Button size="sm" variant="ghost" onClick={() => setDir(space.path)}>{space.kind === 'home' ? 'My files' : space.name}</Button>
        {crumbs.map((c, i) => <span key={i}> › <Button size="sm" variant="ghost" onClick={() =>
          setDir(`${space.path === '/' ? '' : space.path}/${crumbs.slice(0, i + 1).join('/')}`)
        }>{c}</Button></span>)}
      </nav>
    </>, nav)}
    {menu && !searching && createPortal(<FilesMenu label="Files menu" kiosk={kiosk} actions={[...folderActions, ...pageMenu]} />, menu)}
    {footer && !searching && createPortal(<>{entries.data && <span>{files.length} {files.length === 1 ? 'item' : 'items'}{bytes > 0 && ` · ${human(bytes)}`}</span>}
      {space.free_bytes != null && <span> · {human(space.free_bytes)} free</span>}
      {backup && <span> · {primaryFact(backup, now)}</span>}</>, footer)}
    <div className="files-browser-tools">
      {readOnly && <span className="om-hint">{readOnly}</span>}
      <input ref={input} type="file" multiple hidden aria-label="Choose files to upload" onChange={(e) => void upload(e.target.files)} />
    </div>
    {selection && !searchOpen && !searching && createPortal(<div className="files-selection" role="group" aria-label="Selection actions">
      <span className="files-selection-count" aria-live="polite">{picked.length ? `${picked.length} selected` : 'No selection'}</span>
      {smallerCopies && <Button size="sm" variant="secondary" onClick={() => setCopySelection({ folder: dir, entries: picked })}>
        Make smaller copies
      </Button>}
      {picked.length === 1 ? <SendToFile key={picked[0]!.path} api={api} space={space} entry={picked[0]!}>{send => {
        const entry = picked[0]!;
        const regularFile = entry.type === 'file';
        const more: (ContextAction | false | undefined)[] = [
          regularFile && send && { label: 'Send to…', run: send },
          regularFile && { label: 'History', run: () => setHistory(entry) },
          mayWrite && { label: 'Rename', unavailable: readOnly, run: () => renameEntry(entry) },
          space.writable && { label: 'Move to…', unavailable: actions.busy ? 'A file change is in progress.' : undefined, run: () => actions.setMoving(batch(picked)) },
          { label: 'Clear selection', run: () => setSelected([]) },
        ];
        return <>
          {(regularFile || entry.type === 'dir') && <button type="button" className="files-action-button" onClick={() => open(entry)}
            aria-label="Open" title="Open"><FolderOpen aria-hidden="true" size={17} /><span>Open</span></button>}
          {regularFile && !kiosk && <button type="button" className="files-action-button" onClick={() => download(entry)}
            aria-label={`Download ${entry.name}`} title="Download"><Download aria-hidden="true" size={17} /><span>Download</span></button>}
          {regularFile && canShare && <button type="button" className="files-action-button" onClick={() => setSharing(entry)}
            aria-label={`Share link for ${entry.name}`} title="Share"><Icon name="link" size={17} /><span>Share</span></button>}
          {space.writable && <button type="button" className="files-action-button" disabled={actions.busy}
            onClick={() => setDoomed(picked)} aria-label={`Move ${entry.name} to trash`} title="Move to trash">
            <Icon name="trash" size={17} /><span>Move to trash</span></button>}
          <FilesMenu label="More selection actions" kiosk={kiosk} actions={more.filter((action): action is ContextAction => !!action)} />
          <span className="files-selection-facts"><CopyCount entry={entry} /></span>
        </>;
      }}</SendToFile> : picked.length > 1 ? <>
        {space.writable && <button type="button" className="files-action-button" disabled={actions.busy}
          onClick={() => setDoomed(picked)} aria-label="Move to trash" title="Move to trash"><Icon name="trash" size={17} /><span>Move to trash</span></button>}
        <FilesMenu label="More selection actions" kiosk={kiosk} actions={[
          ...(space.writable ? [{ label: 'Move to…', unavailable: actions.busy ? 'A file change is in progress.' : undefined, run: () => actions.setMoving(batch(picked)) }] : []),
          { label: 'Clear selection', run: () => setSelected([]) },
        ]} />
      </> : null}
    </div>, selection)}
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
    <ContextMenu key={dir} label="Folder actions" kiosk={kiosk} actions={folderActions}>{trigger =>
      <div {...trigger} ref={contents} role="region" aria-label="Folder contents" aria-keyshortcuts="Shift+F10" tabIndex={0} onKeyDown={event => { keyboard(event); trigger.onKeyDown?.(event); }}>
        <Load res={entries} what="Loading folder">{() => {
          const rows = files.map(e => e.type === 'dir' ? fileRow(e)
            : <SendToFile key={e.path} api={api} space={space} entry={e}>{send => fileRow(e, send)}</SendToFile>);
          if (!rows.length) return <p>{documents ? 'No documents in this folder.' : 'This folder is empty.'}</p>;
          return view === 'icons' ? <div className="files-grid">{rows}</div>
            : <TableScroll label="Files in this folder"><table className="files-list-table">
              <thead><tr>{([['name', 'Name'], ['mtime', 'Changed'], ['size', 'Size'], ['kind', 'Kind']] as const).map(([by, label]) =>
                <th scope="col" key={by} aria-sort={sort.by === by ? (sort.desc ? 'descending' : 'ascending') : 'none'}>
                  <Button size="sm" variant="ghost" onClick={() => setSort({ by, desc: sort.by === by && !sort.desc })}>{label}</Button>
                </th>)}<th scope="col"><span className="om-visually-hidden">Actions</span></th></tr></thead><tbody>{rows}</tbody>
            </table></TableScroll>;
        }}</Load>
      </div>}</ContextMenu>
    {overlay && activeFile && createPortal(<FileViewer key={`${space.root}:${activeFile.path}`} api={api} root={space.root}
      entry={activeFile} full={full} native={native} position={fileAt + 1} total={fileAt < 0 ? 0 : regular.length}
      previous={fileAt > 0 ? () => showNext(regular[fileAt - 1]!) : undefined}
      next={fileAt >= 0 && fileAt < regular.length - 1 ? () => showNext(regular[fileAt + 1]!) : undefined}
      close={closePreview} download={kiosk ? undefined : native
        ? <a href={api.downloadUrl(space.root, activeFile.path)} download={activeFile.name} className="om-btn om-btn-sm om-btn-secondary">Download</a>
        : <Button size="sm" onClick={() => download(activeFile)}>Download</Button>}
      openWith={editorOrigin ? <Button size="sm" onClick={() => {
        if (viewer || quick) closePreview();
        else closeLink(true);
        void edit(activeFile, editorOrigin);
      }}>Open with editor</Button> : undefined} />, overlay)}
    <Dialog open={folderOpen} onClose={() => setFolderOpen(false)} title="New folder" description={`Created in ${dir}.`}
      actions={<Button disabled={!name.trim() || name.includes('/')} onClick={() => void run(async () => { await api.mkdir(space.root, dir === '/' ? `/${name.trim()}` : `${dir}/${name.trim()}`); setFolderOpen(false); await entries.reload(); }, 'Could not create the folder')}>Create folder</Button>}>
      <TextField id="files-new-folder" label="Folder name" value={name} onChange={setName} />
    </Dialog>
    {renameRequest && <p role="status">Asked. An owner decides. Find request {renameRequest} in Sharing.</p>}
    <Dialog open={!!renaming} onClose={() => setRenaming(undefined)} title={`Rename ${renaming?.name ?? ''}`} description="The name changes after the owner approves the request in Sharing."
      actions={<Button disabled={!newName.trim() || newName.includes('/') || newName.trim() === renaming?.name} onClick={() => void run(async () => { const r = await api.rename(space.root, renaming!.path, newName.trim()); setRenameRequest(r.id); setRenaming(undefined); setQuick(undefined); await entries.reload(); onChanged(); }, 'Could not request the rename')}>Request rename</Button>}>
      <TextField id="files-rename" label="New name" value={newName} onChange={setNewName} />
    </Dialog>
    {history && <FileHistory key={history.path} api={api} space={space} entry={history} run={run} onClose={() => setHistory(undefined)} onRestored={() => void entries.reload()} />}
    {sharing && <ShareDialog key={sharing.path} api={api} run={run} space={space} entry={sharing} onClose={() => setSharing(undefined)} />}
    {copySelection && <SmallerCopies api={api} space={space} folder={copySelection.folder} entries={copySelection.entries}
      close={() => setCopySelection(undefined)} refresh={() => void entries.reload()} />}
    <Dialog role="alertdialog" open={!!doomed} onClose={() => setDoomed(undefined)} title={`Move ${doomed?.length === 1 ? doomed[0]?.name : `${doomed?.length ?? 0} items`} to the trash?`} description="It stays in the trash and can be restored until the trash is emptied or its retention ends."
      actions={<Button disabled={actions.busy} onClick={() => {
        if (!doomed) return;
        setDoomed(undefined); setQuick(undefined); setSelected([]);
        void actions.apply(batch(doomed), 'trash');
      }}>Move to trash</Button>}>
      <ul>{doomed?.map(entry => <li key={entry.path}>{entry.path}</li>)}</ul>
    </Dialog>
    {homeDialog}
  </div>;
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
  const trashState = usePoll(async () => {
    const selectedTrash = which;
    return { which: selectedTrash, rows: await api.trashList(selectedTrash) };
  }, 30_000);
  const items = { ...trashState, data: trashState.data?.which === which ? trashState.data.rows : undefined };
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
    <div className="dash-actions files-trash-controls" role="group" aria-label="Which trash">
      {(canUseSharedTrash ? (['home', 'shared'] as const) : (['home'] as const)).map((w) => <Button key={w} size="sm" variant={which === w ? 'primary' : 'secondary'} aria-pressed={which === w} onClick={() => setWhich(w)}>{w === 'home' ? 'My trash' : 'Shared trash'}</Button>)}
      {owner && <Button size="sm" variant="secondary" onClick={() => setConfirm(true)}>Ask to empty this trash</Button>}
    </div>
    {filed && <p role="status">Request {filed} filed. Nothing is deleted until a person approves it in Sharing.</p>}
    <Load res={items} what="Loading the trash">{(rows: TrashItem[]) => rows.length === 0 ? <p>The trash is empty.</p> : <ul>
      {rows.map(t => {
        const restore = () => void run(async () => { await api.restore(t.id); await items.reload(); }, `Could not restore ${t.name}`);
        return <ContextMenu key={t.id} label={t.name} kiosk={inKiosk()} actions={[{ label: 'Restore', run: restore }]}>{(trigger, hint) =>
          <li {...trigger}><strong>{t.name}</strong> from {t.path} · {human(t.size)} · trashed {when(t.trashed_at)} · deleted for good {when(t.purge_at)}{' '}
            <Button {...hint} size="sm" variant="secondary" aria-label={`Restore ${t.name}`} onClick={restore}>Restore</Button>
          </li>}</ContextMenu>;
      })}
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
  return <div className="dash-stack files-sharing">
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
  </div>;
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
