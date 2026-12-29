// SPDX-License-Identifier: Apache-2.0
import { Fragment, useRef } from 'react';
import { Link } from 'react-router';
import { TableScroll } from '@onemind/ui';
import { useHub } from '../../data/hub';
import { human, type FilesApi, type FileRoot } from '../../files/api';
import { fileLocation, fileLocationPath, fileLocationRoot, type FileLocation } from '../../files/location';
import { usePoll } from '../../lib/hooks';
import { useGateway } from '../../lib/gateway';
import { searchHits } from '../../shell/ask/hubSearch';
import { href } from '../../shell/routes';
import { Load } from '../parts';
import { EntryArt, EntryName, fileDay, fileWhen, spaceLabel } from './FileRow';
import { showDiscovery } from './visibility';

interface ResultRow {
  id: string;
  location: FileLocation;
  name: string;
  type: 'file' | 'dir';
  folder: string;
  size?: number | null;
  mtime?: string;
}

function folderLabel(location: FileLocation, roots: FileRoot[]) {
  const space = fileLocationRoot(location, roots);
  const name = space ? spaceLabel(space) : location.root === 'shared' ? 'Shared' : 'My files';
  const folder = location.path.slice(0, location.path.lastIndexOf('/')) || '/';
  const relative = space && space.path !== '/' ? folder.slice(space.path.length) : folder;
  return relative && relative !== '/' ? name + relative.split('/').join(' › ') : name;
}

function ResultRows({ groups, label, now }: { groups: { heading?: string; items: ResultRow[] }[]; label: string; now: number }) {
  return <TableScroll label={label}><table className="files-list-table files-result-table">
    <thead><tr><th scope="col">Name</th><th scope="col">Folder</th><th scope="col">Size</th><th scope="col">Changed</th></tr></thead>
    <tbody>{groups.map(({ heading, items }) => <Fragment key={heading ?? label}>
      {heading && <tr className="files-result-heading"><th colSpan={4} scope="rowgroup">{heading}</th></tr>}
      {items.map(row => <tr key={row.id} className="files-entry">
        <td><Link className="files-list-name" aria-label={row.name} to={fileLocationPath(row.location, true)}>
          <EntryArt entry={row} /><EntryName name={row.name} />
        </Link></td>
        <td><span className="files-result-folder" title={row.folder}>{row.folder}</span></td>
        <td>{human(row.size) || '—'}</td>
        <td>{row.mtime ? <time dateTime={row.mtime}>{fileWhen(row.mtime, now)}</time> : '—'}</td>
      </tr>)}
    </Fragment>)}</tbody>
  </table></TableScroll>;
}

const fileLink = 'onemind://app/files/open?';
export function FilesSearch({ token, query, roots, showHidden }: { token: string; query: string; roots: FileRoot[]; showHidden: boolean }) {
  const sdk = useGateway(token);
  const { now } = useHub();
  const results = usePoll(() => searchHits(sdk, query), 0);
  return <Load res={results} what="Searching files">{hits => {
    const files = hits.flatMap(hit => {
      if (!hit.link.startsWith(fileLink) || (hit.type !== 'file' && hit.type !== 'folder')) return [];
      const location = fileLocation(new URLSearchParams(hit.link.slice(fileLink.length)));
      return location && showDiscovery(location.path, showHidden) && showDiscovery(hit.title, showHidden) ? [{
        id: `${hit.provider}:${hit.id}`, location, name: hit.title,
        type: hit.type === 'folder' ? 'dir' as const : 'file' as const,
        folder: folderLabel(location, roots),
      }] : [];
    });
    const notes = hits.filter(hit => hit.app_id === 'notes').length;
    const photos = hits.filter(hit => hit.app_id === 'photos').length;
    return <>
      {files.length === 0 ? <p>No files or folders found.</p>
        : <ResultRows label="File search results" groups={[{ items: files }]} now={now} />}
      {(notes > 0 || photos > 0) && <p className="files-also">Also in{' '}
        {notes > 0 && <Link to="/apps/notes">Notes {notes}</Link>}
        {notes > 0 && photos > 0 && ' · '}
        {photos > 0 && <Link to={href.photos}>Photos {photos}</Link>}
      </p>}
    </>;
  }}</Load>;
}

export function RecentResults({ api, spaces, active, showHidden }: { api: FilesApi; spaces: FileRoot[]; active: boolean; showHidden: boolean }) {
  const { now } = useHub();
  const unavailable = useRef(false);
  const reading = useRef<ReturnType<FilesApi['recent']> | undefined>(undefined);
  const recent = usePoll(() => {
    if (!active) return Promise.resolve(undefined);
    if (unavailable.current) return Promise.resolve(null);
    reading.current ??= api.recent().then(entries => {
      if (entries === null) unavailable.current = true;
      return entries;
    }).finally(() => { reading.current = undefined; });
    return reading.current;
  }, active ? 15_000 : 0);
  if (!active) return null;
  if (recent.error) {
    const message = recent.error.message.replace(/^HTTP \d+ [a-z_]+: /, '');
    return <p role="status">Could not read recent files. {message}</p>;
  }
  if (recent.data === undefined) return <p role="status">Reading recent files…</p>;
  if (recent.data === null) return null;
  const days = new Map<string, ResultRow[]>();
  for (const file of recent.data) {
    if (!showDiscovery(file.path, showHidden) || !showDiscovery(file.name, showHidden)) continue;
    const location = fileLocation(new URLSearchParams({ root: file.root, path: file.path }));
    if (!location || !fileLocationRoot(location, spaces)) continue;
    const heading = fileDay(file.changed_at, now);
    const item: ResultRow = { id: JSON.stringify([file.root, file.id]), location, name: file.name, type: 'file',
      folder: folderLabel(location, spaces), size: file.size, mtime: file.changed_at };
    const group = days.get(heading);
    if (group) group.push(item);
    else days.set(heading, [item]);
  }
  return days.size > 0
    ? <ResultRows label="Recent files" now={now} groups={[...days].map(([heading, items]) => ({ heading, items }))} />
    : <p>No recent files.</p>;
}
