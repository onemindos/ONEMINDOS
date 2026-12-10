// SPDX-License-Identifier: Apache-2.0
import { useCallback, useEffect, useId, useMemo, useState } from 'react';
import { Link } from 'react-router';
import { Button, Dialog } from '@onemind/ui';
import { FilesApi, type Entry, type FileRoot } from '../../files/api';
import { usePoll } from '../../lib/hooks';
import { Load, useBusy, useRun } from '../../pages/parts';
import { isRaster, PhotoPreview, usePhotoPreview } from './PhotoPreview';
import { MediaFacts, thumbnailBlob, useMediaDetails } from './media';

const MAX_PREVIEW_BYTES = 64 * 1024 * 1024;
const folderKey = (space: FileRoot) => JSON.stringify([space.root, space.path]);
const parent = (path: string) => path.replace(/\/[^/]+$/, '') || '/';

export function FilesPhotos({ token, sharedOnly = false }: { token: string; sharedOnly?: boolean }) {
  const api = useMemo(() => new FilesApi(token), [token]);
  const spaces = usePoll(async () => {
    const roots = await api.roots();
    return sharedOnly ? roots.filter(root => root.root === 'shared') : roots;
  }, 0);
  const [picked, setPicked] = useState('');
  const label = useId();
  return <Load res={spaces} what="Files spaces">{(roots) => {
    const space = roots.find((root) => folderKey(root) === picked) ?? roots[0];
    if (!space) return <p>{sharedOnly ? 'This account has no shared photo folders.' : 'This account has no Files spaces.'}</p>;
    return <>
      <div className="dash-row">
        <label htmlFor={label}>File space</label>
        <select id={label} value={folderKey(space)} onChange={(event) => setPicked(event.target.value)}>
          {roots.map((root) => <option key={folderKey(root)} value={folderKey(root)}>{root.name}</option>)}
        </select>
      </div>
      <Folders key={folderKey(space)} api={api} space={space} />
    </>;
  }}</Load>;
}

function Folders({ api, space }: { api: FilesApi; space: FileRoot }) {
  const [path, setPath] = useState(space.path);
  return <>
    <div className="dash-row">
      {path !== space.path && <Button onClick={() => setPath(parent(path))}>Up one folder</Button>}
      <p>Folder · {path === '/' ? space.name : path}</p>
    </div>
    <FolderPages key={path} api={api} space={space} path={path} openFolder={setPath} />
  </>;
}

type FolderProps = { api: FilesApi; space: FileRoot; path: string; openFolder: (path: string) => void };

function FolderPages(props: FolderProps) {
  const [cursors, setCursors] = useState<string[]>([]);
  const cursor = cursors.at(-1);
  return <FolderPage key={cursor ?? ''} {...props} cursor={cursor}
    back={cursor ? () => setCursors(cursors.slice(0, -1)) : undefined}
    forward={(next) => setCursors([...cursors, next])} />;
}

function FolderPage({ api, space, path, openFolder, cursor, back, forward }: FolderProps & {
  cursor?: string; back?: () => void; forward: (cursor: string) => void;
}) {
  const [open, setOpen] = useState<Entry>();
  const [moved, setMoved] = useState<string>();
  const rows = usePoll(() => api.listPage(space.root, path, cursor), 0);
  return <>
    {moved && <p role="status">{moved} moved to Trash. Restore it from the Trash tab in <Link to="/files">Files</Link>.</p>}
    <Load res={rows} what="Photos from Files">{({ entries, next }) => {
      const folders = entries.filter((entry) => entry.type === 'dir');
      const images = entries.filter((entry) => entry.type === 'file' && isRaster(entry.mime));
      return <>
        {folders.length > 0 && <section aria-label="Folder albums">
          <h2>Folder albums</h2>
          <ul>{folders.map((folder) => <li key={folder.path}>
            <Button variant="ghost" onClick={() => openFolder(folder.path)}>{folder.name}</Button>
          </li>)}</ul>
        </section>}
        {images.length > 0
          ? <ul aria-label="Photos in this folder">{images.map((image) => <li key={image.path}>
            <Button variant="ghost" onClick={() => { setMoved(undefined); setOpen(image); }}><FileThumb api={api} root={space.root} path={image.path} />{image.name}</Button>
          </li>)}</ul>
          : <p>{next || back ? 'No photos on this page.' : 'No photos in this folder.'}</p>}
        {(back || next) && <div className="dash-row">
          <Button disabled={!back} onClick={back}>Previous page</Button>
          <Button disabled={!next} onClick={() => { if (next) forward(next); }}>Next page</Button>
        </div>}
      </>;
    }}</Load>
    {open && <FilePhoto key={open.path} api={api} space={space} photo={open} close={() => setOpen(undefined)}
      trashed={() => { setMoved(open.name); setOpen(undefined); void rows.reload(); }} />}
  </>;
}

/** The box's small JPEG of a file (GET /v1/files/thumbnail). No thumbnail (a type libvips cannot read, no media sandbox)
 *  shows nothing: the name beside it is still there and the original opens as before. */
function FileThumb({ api, root, path }: { api: FilesApi; root: string; path: string }) {
  const [url, setUrl] = useState<string>();
  useEffect(() => {
    let live = true;
    let made: string | undefined;
    void thumbnailBlob(() => api.thumbnail(root, path)).then((blob) => {
      if (live && blob) { made = URL.createObjectURL(blob); setUrl(made); }
    });
    return () => { live = false; if (made) URL.revokeObjectURL(made); };
  }, [api, root, path]);
  return url ? <img className="dash-photo-thumb" src={url} alt="" width={48} height={48} /> : null;
}

function FilePhoto({ api, space, photo, close, trashed }: {
  api: FilesApi; space: FileRoot; photo: Entry; close: () => void; trashed: () => void;
}) {
  const read = useCallback(() => api.fetchBlob(space.root, photo.path, true), [api, space.root, photo.path]);
  const fits = photo.size !== null && photo.size <= MAX_PREVIEW_BYTES;
  const { url, failed, metadata } = usePhotoPreview(read, fits, true);
  const loadDetails = useCallback(() => api.details(space.root, photo.path), [api, space.root, photo.path]);
  const facts = useMediaDetails(loadDetails);
  const [confirm, setConfirm] = useState(false);
  const [busy, withBusy] = useBusy();
  const run = useRun();
  return <Dialog open title={photo.name} size="lg" onClose={() => { if (!busy) close(); }} actions={<>
    {space.writable && !confirm && <Button variant="danger" onClick={() => setConfirm(true)}>Move to Trash</Button>}
    {confirm && <Button variant="danger" busy={busy} onClick={() => void withBusy(() => run(async () => {
      await api.trash(space.root, photo.path);
      trashed();
    }, 'Could not move photo to Trash'))}>Confirm move to Trash</Button>}
    <Button disabled={busy} onClick={confirm ? () => setConfirm(false) : close}>{confirm ? 'Cancel' : 'Close'}</Button>
  </>}>
    {confirm && <p>This will move the original file to Files Trash. You can restore it from Files.</p>}
    {fits ? <PhotoPreview url={url} failed={failed} name={photo.name} /> : <p>This file is too large to preview. Open the original in Files.</p>}
    <p>File modified · {new Date(photo.mtime).toLocaleString()}</p>
    <MediaFacts details={facts.details} failed={facts.failed} fallback={metadata} />
  </Dialog>;
}
