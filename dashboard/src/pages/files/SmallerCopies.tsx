// SPDX-License-Identifier: Apache-2.0
import { useRef, useState } from 'react';
import { Button, Dialog } from '@onemind/ui';
import { ApiError } from '../../api/types';
import type { Entry, FileRoot, FilesApi, SmallerCopyPlan } from '../../files/api';

export function availableSmallerCopies(entries: Entry[]) {
  return entries.length >= 1 && entries.length <= 4 && entries.every(entry =>
    entry.type === 'file' && !!entry.changed_at && /\.(jpe?g|png)$/i.test(entry.name));
}

const actionable = (item: SmallerCopyPlan['items'][number]) => item.state === 'pending' || item.retryable === true;
const committed = (item: SmallerCopyPlan['items'][number]) => item.state === 'copied' || item.state === 'uncertain';

export function SmallerCopies({ api, space, folder, entries, close, refresh }: {
  api: FilesApi; space: FileRoot; folder: string; entries: Entry[]; close: () => void; refresh: () => void;
}) {
  const [plan, setPlan] = useState<SmallerCopyPlan>();
  const [busy, setBusy] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [error, setError] = useState('');
  const [blocked, setBlocked] = useState(false);
  const [unconfirmed, setUnconfirmed] = useState<number>();
  const stop = useRef(false);
  const active = useRef(false);
  const transportFailures = useRef(new Set<number>());
  const accept = (receipt: SmallerCopyPlan) => setPlan(current => current ? {
    ...receipt, cancelled: current.cancelled || receipt.cancelled,
    items: receipt.items.map((item, index) => {
      const known = current.items[index];
      return known && (committed(known) || item.state === 'pending') ? known : item;
    }),
  } : receipt);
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
    if (!plan || active.current || stop.current || blocked) return;
    active.current = true;
    setBusy(true);
    setError('');
    try {
      for (const [index, item] of plan.items.entries()) {
        if (stop.current) break;
        if (!actionable(item)) continue;
        try {
          const result = await api.smallerCopies({ op: 'run_smaller_copy', plan_id: plan.id, index });
          accept(result);
          setUnconfirmed(undefined);
          if (result.cancelled || result.items[index]?.retryable) break;
        } catch (cause) {
          const lostReply = cause instanceof ApiError && cause.status === 0;
          if (lostReply) setUnconfirmed(index);
          if (!stop.current) {
            if (lostReply) setError('The box did not confirm this copy. It may already be saved.');
            else reportError(cause);
            if (!(cause instanceof ApiError && (lostReply || cause.status === 503 || cause.code === 'network')) || transportFailures.current.has(index)) {
              setBlocked(true);
            }
            transportFailures.current.add(index);
          }
          break;
        }
      }
    } finally { active.current = false; setBusy(false); refresh(); }
  };
  const cancel = async () => {
    if (!plan || cancelling) return;
    stop.current = true;
    setCancelling(true);
    setError('');
    try { accept(await api.smallerCopies({ op: 'cancel_smaller_copies', plan_id: plan.id })); }
    catch { setError('Cancellation was not confirmed. The current copy may finish. Check the destination for its result.'); }
    finally { setCancelling(false); refresh(); }
  };
  const copied = plan?.items.filter(item => item.state === 'copied').length ?? 0;
  const uncertain = plan?.items.filter(item => item.state === 'uncertain').length ?? 0;
  const remaining = plan?.items.some(actionable);
  const canRun = plan && !plan.cancelled && remaining && !stop.current && !blocked;
  const missingReceipt = plan && !plan.cancelled ? unconfirmed : undefined;
  const count = plan && `${copied} of ${plan.items.length} ${missingReceipt === undefined ? 'saved.' : 'confirmed saved.'}${uncertain ? ` ${uncertain} could not be verified.` : ''}`;
  const edge = plan?.max_edge ?? 1280;
  return <Dialog open title="Make smaller copies" onClose={() => { if (!busy && !cancelling) close(); }}
    description={`Save JPEG copies up to ${edge} pixels on their longest edge beside the originals. Each JPEG or PNG source needs an edge longer than ${edge} pixels.`}
    actions={<>
      {!busy && !cancelling && <Button variant="secondary" onClick={close}>{plan ? 'Done' : 'Close'}</Button>}
      {!plan && <Button disabled={busy} onClick={() => void prepare()}>Review copies</Button>}
      {canRun && !busy && !cancelling && <Button onClick={() => void run()}>{missingReceipt !== undefined ? 'Recheck copy' : plan.items.some(item => item.retryable) || error ? 'Retry copies' : 'Make copies'}</Button>}
      {plan && (busy || cancelling || missingReceipt !== undefined) && !plan.cancelled && !stop.current &&
        <Button variant="secondary" onClick={() => void cancel()}>Cancel copies</Button>}
    </>}>
    <p style={{ overflowWrap: 'anywhere' }}><strong>Destination</strong> {space.name} <bdi>{plan?.folder ?? folder}</bdi></p>
    <ul style={{ overflowWrap: 'anywhere' }}>{plan ? plan.items.map((item, index) => <li key={item.source}>
      <bdi>{item.destination}</bdi> {item.state === 'copied' && '· Saved'} {item.message && `· ${item.message}`}
      {index === missingReceipt && ' · Awaiting confirmation. Check the destination if the box cannot confirm.'}
    </li>) : entries.map(entry => <li key={entry.path}><bdi>{entry.name}</bdi></li>)}</ul>
    {plan && <p role="status">{cancelling ? `Cancelling… ${count}` : plan.cancelled ? `Cancelled. ${count}` :
      busy ? `${stop.current ? 'Waiting for the current copy.' : 'Making copies.'} ${count}` : count}</p>}
    {error && <p role="alert">{error}</p>}
  </Dialog>;
}
