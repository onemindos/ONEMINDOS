// SPDX-License-Identifier: Apache-2.0
// A file's history: the earlier copies the box's local snapshots hold (GET /v1/files/versions), and a way
// to bring one back as a new file beside the original. Nothing is shown that the hub did not report.
import { useEffect, useState } from 'react';
import { Button, Dialog } from '@onemind/ui';
import { human, type Entry, type FileRoot, type FileVersions, type FilesApi } from '../../files/api';

const when = (iso: string) => (Number.isNaN(Date.parse(iso)) ? iso : new Date(iso).toLocaleString());

export function FileHistory({ api, space, entry, run, onClose, onRestored }: {
  api: FilesApi; space: FileRoot; entry: Entry;
  run: <T>(job: () => Promise<T>, title: string) => Promise<T | undefined>;
  onClose: () => void; onRestored: () => void;
}) {
  const [data, setData] = useState<FileVersions>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const [restored, setRestored] = useState('');
  useEffect(() => {
    let live = true;
    api.versions(space.root, entry.path).then((v) => { if (live) setData(v); }, (e: unknown) => { if (live) setError(e instanceof Error ? e.message : String(e)); });
    return () => { live = false; };
  }, [api, space.root, entry.path]);
  const restore = (version: string) => {
    setBusy(version); setRestored('');
    void run(async () => {
      const made = await api.restoreVersion(space.root, entry.path, version);
      setRestored(`Brought back as ${made.name}.`);
      onRestored();
    }, `Could not restore ${entry.name}`).finally(() => setBusy(''));
  };
  return <Dialog open onClose={onClose} title={`History of ${entry.name}`}
    description="Earlier copies kept by this box. Restoring adds a new file next to this one and never overwrites it."
    actions={<Button onClick={onClose}>Done</Button>}>
    {error ? <p role="alert">Could not read the history: {error}</p>
      : !data ? <p role="status">Loading the history…</p>
      : !data.enabled ? <p>This box does not keep earlier copies of files yet.</p>
      : <>
        {!data.exists && <p role="status">This file is no longer in the folder. Its earlier copies can still be restored.</p>}
        {data.versions.length === 0 ? <p>No earlier copies of this file yet.</p> : <ul>
          {data.versions.map((v) => <li key={v.version}>{when(v.taken_at)} · {human(v.size)}{' '}
            {space.writable && <Button size="sm" variant="secondary" aria-label={`Restore the copy from ${when(v.taken_at)}`} disabled={busy !== ''} onClick={() => restore(v.version)}>Restore</Button>}</li>)}
        </ul>}
        {restored && <p role="status">{restored}</p>}
      </>}
  </Dialog>;
}
