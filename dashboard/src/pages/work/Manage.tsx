// SPDX-License-Identifier: Apache-2.0
// Work writes that had a route and no screen: deleting one task. (Editing a task lives in the project
// view, apps/projects.) The delete sends the revision the page last read in If-Match, so a task
// changed meanwhile is refused (409) and reloaded rather than deleted over someone's change.
import { useState } from 'react';
import { OneMind, OneMindError, type operations } from '@onemind/sdk';
import { Button, Dialog } from '@onemind/ui';

type Task = operations['work.task_get']['responses'][200]['content']['application/json'];

function why(e: unknown, fallback: string): string {
  if (e instanceof OneMindError && e.status === 403) return 'Only the person who made it can do that.';
  return fallback;
}

/** Delete one task, after asking. Opening the dialog snapshots the task: its revision is the If-Match. */
export function TaskTools({ client, task, onChanged }: { client: OneMind; task: Task; onChanged: () => Promise<void> | void }) {
  const [deleting, setDeleting] = useState<Task>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const remove = async () => {
    if (!deleting || busy) return;
    setBusy(true); setError('');
    try {
      await client.call<unknown>({
        method: 'DELETE', path: `/v1/work/projects/${encodeURIComponent(deleting.project_id)}/tasks/${encodeURIComponent(deleting.id)}`,
        headers: { 'If-Match': String(deleting.revision) },
      });
      setDeleting(undefined); await onChanged();
    } catch (err) {
      if (err instanceof OneMindError && err.status === 409) {
        setDeleting(undefined);
        setNotice(`"${task.title}" was changed on another device meanwhile. It has been reloaded; delete it again if you still want to.`);
        await onChanged();
      } else setError(why(err, 'The task could not be deleted. You can retry.'));
    } finally { setBusy(false); }
  };
  return <>
    {' '}<Button type="button" size="sm" variant="ghost" onClick={() => { setError(''); setNotice(''); setDeleting(task); }} aria-label={`Delete ${task.title}`}>Delete</Button>
    {notice && <p role="alert" className="om-note">{notice}</p>}
    <Dialog open={!!deleting} role="alertdialog" title={`Delete "${deleting?.title ?? task.title}"?`} onClose={() => { if (!busy) setDeleting(undefined); }} actions={<Button disabled={busy} onClick={() => void remove()}>{busy ? 'Deleting…' : 'Yes, delete it'}</Button>}>
      <p>The task and its notes are removed for everyone in the project. This cannot be undone.</p>
      {error && <p role="alert">{error}</p>}
    </Dialog>
  </>;
}
