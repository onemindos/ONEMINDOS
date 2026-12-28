// SPDX-License-Identifier: Apache-2.0
import type { Entry, FilesApi } from '../../files/api';
import type { FileLocation } from '../../files/location';

export type FileBatch = { root: string; entries: Entry[] };
export type FileDestination = FileLocation | 'trash';
type Reversal = { trashId: string } | { from: FileLocation; to: FileLocation; moved: Entry };
export type FileActionResult = { completed: number; failed: string[]; undo: Reversal[] };

export const fileDragType = 'application/x-onemind-file-selection';
export const joinFilePath = (dir: string, name: string) => `${dir === '/' ? '' : dir}/${name}`;

export function mayMoveTo(batch: FileBatch, dest: FileDestination) {
  if (dest === 'trash' || batch.root !== dest.root) return batch.entries.length > 0;
  return batch.entries.some(entry => {
    const target = joinFilePath(dest.path, entry.name);
    return target !== entry.path && dest.path !== entry.path && !dest.path.startsWith(`${entry.path}/`);
  });
}

export async function changeFiles(api: FilesApi, batch: FileBatch, dest: FileDestination): Promise<FileActionResult> {
  const result: FileActionResult = { completed: 0, failed: [], undo: [] };
  for (const entry of batch.entries) {
    const from = { root: batch.root, path: entry.path };
    try {
      if (dest === 'trash') {
        const trashId = await api.trash(from.root, from.path);
        if (trashId) result.undo.push({ trashId });
      } else {
        if (!mayMoveTo({ root: batch.root, entries: [entry] }, dest)) {
          throw new Error('That file is already there, or the destination is inside it.');
        }
        const target = { root: dest.root, path: joinFilePath(dest.path, entry.name) };
        const moved = await api.move(from, target);
        result.undo.push({ from: target, to: from, moved });
      }
      result.completed++;
    } catch (error) {
      result.failed.push(`${entry.name}: ${error instanceof Error ? error.message : 'The hub did not confirm the change.'}`);
    }
  }
  return result;
}

export async function undoFiles(api: FilesApi, actions: Reversal[]): Promise<FileActionResult> {
  const result: FileActionResult = { completed: 0, failed: [], undo: [] };
  for (const action of [...actions].reverse()) {
    try {
      if ('trashId' in action) await api.restore(action.trashId);
      else {
        const live = await api.stat(action.from.root, action.from.path);
        const moved = action.moved;
        if (live.type !== moved.type || live.size !== moved.size || live.mtime !== moved.mtime
          || (moved.changed_at && live.changed_at !== moved.changed_at)) {
          throw new Error('The moved file has changed. It was left where it is.');
        }
        await api.move(action.from, action.to);
      }
      result.completed++;
    } catch (error) {
      result.failed.push(error instanceof Error ? error.message : 'The hub did not confirm the undo.');
      result.undo.push(action);
    }
  }
  return result;
}
