// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { Button, Dialog } from '@onemind/ui';
import type { FilesApi, FileRoot } from '../../files/api';
import { usePoll } from '../../lib/hooks';
import { Load } from '../parts';
import { mayMoveTo, type FileBatch, type FileDestination } from './fileActions';

const parent = (path: string) => path.slice(0, path.lastIndexOf('/')) || '/';

export function MoveFiles({ api, spaces, batch, close, move }: {
  api: FilesApi; spaces: FileRoot[]; batch: FileBatch; close: () => void; move: (destination: FileDestination) => void;
}) {
  const [picked, setPicked] = useState(0);
  const [nested, setNested] = useState<string>();
  const root = spaces[picked];
  const dir = nested ?? root?.path;
  const dest = root && dir ? { root: root.root, path: dir } : undefined;
  return <Dialog open onClose={close} title={batch.entries.length === 1 ? `Move ${batch.entries[0]?.name} to…` : `Move ${batch.entries.length} items to…`}
    actions={<Button disabled={!dest || !mayMoveTo(batch, dest)} onClick={() => { if (dest) move(dest); }}>Move here</Button>}>
    <label>Space <select value={picked} onChange={event => { setPicked(Number(event.target.value)); setNested(undefined); }}>
      {spaces.map((space, index) => <option key={JSON.stringify([space.root, space.path])} value={index}>{space.name}</option>)}
    </select></label>
    {root && dir && <>
      <p>{dir}</p>
      {dir !== root.path && <Button size="sm" onClick={() => setNested(parent(dir))}>Up one folder</Button>}
      <FolderChoices key={JSON.stringify([root.root, dir])} api={api} root={root.root} dir={dir} pick={setNested} />
    </>}
  </Dialog>;
}
function FolderChoices({ api, root, dir, pick }: { api: FilesApi; root: string; dir: string; pick: (path: string) => void }) {
  const folders = usePoll(async () => (await api.folder(root, dir)).filter(file => file.type === 'dir'), 0);
  return <Load res={folders} what="Reading folders">{entries => entries.length === 0 ? <p>No folders here.</p>
    : <ul className="files-results">{entries.map(entry => <li key={entry.path}>
      <Button size="sm" variant="ghost" onClick={() => pick(entry.path)}>{entry.name}</Button>
    </li>)}</ul>}</Load>;
}
