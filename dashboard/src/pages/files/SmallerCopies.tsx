// SPDX-License-Identifier: Apache-2.0
import { useRef, useState } from 'react';
import { Button, Dialog } from '@onemind/ui';
import type { Entry, FileRoot, FilesApi, SmallerCopyPlan } from '../../files/api';

export function availableSmallerCopies(entries: Entry[]) {
  return entries.length >= 1 && entries.length <= 4 && entries.every(entry =>
    entry.type === 'file' && !!entry.changed_at && /\.(jpe?g|png)$/i.test(entry.name));
}

export function SmallerCopies({ api, space, folder, entries, close, refresh }: {
  api: FilesApi; space: FileRoot; folder: string; entries: Entry[]; close: () => void; refresh: () => void;
}) {
  const [plan, setPlan] = useState<SmallerCopyPlan>();
  const [busy, setBusy] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [error, setError] = useState('');
  const stop = useRef(false);
  const active = useRef(false);
  const reportError = (cause: unknown) => setError(cause instanceof Error ? cause.message : 'Could not reach the box. Try again.');
  const prepare = async () => {
    if (active.current) return;
    active.current = true;
    setBusy(true);
    setError('');
    try {
      setPlan(await api.smallerCopies({ op: 'prepare_smaller_copies', root: space.root, folder,
        selection: entries.map(entry => ({ path: entry.path, changed_at: entry.changed_at! })) }));
    } catch (cause) { reportError(cause); }
    finally { active.current = false; setBusy(false); }
  };
  const run = async () => {
    if (!plan || active.current) return;
    active.current = true;
    stop.current = false;
    setBusy(true);
    setError('');
    try {
      for (const [index, item] of plan.items.entries()) {
        if (stop.current) break;
        if (item.state === 'copied') continue;
        if (item.state === 'failed' && !item.retryable) break;
        const result = await api.smallerCopies({ op: 'run_smaller_copy', plan_id: plan.id, index });
        if (stop.current) break;
        setPlan(result);
        if (result.cancelled || result.items[index]?.state !== 'copied') break;
      }
    } catch (cause) { if (!stop.current) reportError(cause); }
    finally { active.current = false; setBusy(false); refresh(); }
  };
  const cancel = async () => {
    if (!plan || cancelling) return;
    stop.current = true;
    setCancelling(true);
    setError('');
    try { setPlan(await api.smallerCopies({ op: 'cancel_smaller_copies', plan_id: plan.id })); }
    catch (cause) { reportError(cause); }
    finally { setCancelling(false); refresh(); }
  };
  const copied = plan?.items.filter(item => item.state === 'copied').length ?? 0;
  const failure = plan?.items.find(item => item.state === 'failed');
  const complete = plan && copied === plan.items.length;
  const canRun = plan && !plan.cancelled && !complete && !stop.current && (!failure || failure.retryable);
  return <Dialog open title="Make smaller copies" onClose={() => { if (!busy && !cancelling) close(); }}
    description="Make JPEG copies up to 1280 pixels on their longest edge. The copies go beside the originals."
    actions={<>
      {!busy && !cancelling && <Button variant="secondary" onClick={close}>{plan ? 'Done' : 'Close'}</Button>}
      {!plan && <Button disabled={busy} onClick={() => void prepare()}>Review copies</Button>}
      {canRun && !busy && !cancelling && <Button onClick={() => void run()}>{failure || error ? 'Retry copies' : 'Make copies'}</Button>}
      {plan && !plan.cancelled && !complete && (busy || stop.current) &&
        <Button variant="secondary" disabled={cancelling} onClick={() => void cancel()}>Cancel copies</Button>}
    </>}>
    <p><strong>Destination</strong> {space.name} {plan?.folder ?? folder}</p>
    <ul>{plan ? plan.items.map(item => <li key={item.source}>
      {item.destination} {item.state === 'copied' ? '· Saved' : item.message ? `· ${item.message}` : ''}
    </li>) : entries.map(entry => <li key={entry.path}>{entry.name}</li>)}</ul>
    {plan && <p role="status">{cancelling ? 'Cancelling…' : plan.cancelled ? `Cancelled. ${copied} of ${plan.items.length} saved.` :
      busy ? `Making copies. ${copied} of ${plan.items.length} saved.` : `${copied} of ${plan.items.length} saved.`}</p>}
    {error && <p role="alert">{error}</p>}
  </Dialog>;
}
