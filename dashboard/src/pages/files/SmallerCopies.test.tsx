// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { FilesApi, type SmallerCopyPlan } from '../../files/api';
import { SmallerCopies } from './SmallerCopies';

const root = 'home:owner';
const entries = ['first.png', 'second.jpg'].map(name => ({ name, path: `/${name}`, type: 'file', size: 100,
  mtime: '2026-12-29T00:00:00Z', changed_at: '2026-12-29T00:00:00Z' }));
const plan: SmallerCopyPlan = { id: 'scp_proof', root, folder: '/', max_edge: 1280, cancelled: false,
  items: entries.map(entry => ({ source: entry.path, destination: `${entry.path}.small.jpg`, state: 'pending' })) };
const receipt = (states: SmallerCopyPlan['items'][number]['state'][]) => Response.json({ ...plan,
  items: plan.items.map((item, index) => ({ ...item, state: states[index],
    message: states[index] === 'failed' ? 'Use an intact image.' : states[index] === 'uncertain' ? 'Could not verify the copy.' : undefined })) });

function mount(run: (body: { op: string; index?: number; plan_id?: string }, signal?: AbortSignal | null) => Response | Promise<Response>) {
  const calls = vi.fn(run);
  const api = new FilesApi('', async (_url, init) => {
    const body = JSON.parse(String(init?.body));
    return body.op === 'prepare_smaller_copies' ? Response.json(plan) : calls(body, init?.signal);
  });
  render(<SmallerCopies api={api} entries={entries} folder="/" close={vi.fn()} refresh={vi.fn()}
    space={{ root, kind: 'home', name: 'My files', path: '/', access: 'rw', writable: true,
      used_bytes: null, quota_bytes: null, free_bytes: null }} />);
  fireEvent.click(screen.getByRole('button', { name: 'Review copies' }));
  return calls;
}

it('keeps the completed receipt when cancellation expires and stops submitting other items', async () => {
  let finish!: (response: Response) => void;
  const running = new Promise<Response>(resolve => { finish = resolve; });
  const calls = mount(body => body.op === 'cancel_smaller_copies'
    ? Response.json({ error: 'expired', message: 'The copy plan expired.' }, { status: 409 }) : running);
  fireEvent.click(await screen.findByRole('button', { name: 'Make copies' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Cancel copies' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Cancellation was not confirmed');
  await act(async () => { finish(receipt(['copied', 'pending'])); });
  expect(screen.getByRole('status')).toHaveTextContent('1 of 2 saved.');
  expect(screen.getByText('· Saved')).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Retry copies' })).not.toBeInTheDocument();
  expect(calls.mock.calls.map(([body]) => [body.op, body.index])).toEqual([
    ['run_smaller_copy', 0], ['cancel_smaller_copies', undefined],
  ]);
});

it('continues after refusal and reports an uncertain destination without adding it to the saved count', async () => {
  const calls = mount(body => body.index === 0 ? receipt(['failed', 'pending']) : receipt(['failed', 'uncertain']));
  fireEvent.click(await screen.findByRole('button', { name: 'Make copies' }));
  expect(await screen.findByText('· Could not verify the copy.')).toBeVisible();
  expect(screen.getByRole('status')).toHaveTextContent('0 of 2 saved. 1 could not be verified.');
  expect(calls.mock.calls.map(([body]) => body.index)).toEqual([0, 1]);
  expect(screen.queryByRole('button', { name: 'Retry copies' })).not.toBeInTheDocument();
});

it('waits for an explicit retry after the worker is busy', async () => {
  let attempts = 0;
  const calls = mount(body => {
    if (++attempts === 1) return Response.json({ error: 'unavailable', message: 'The image worker is busy.' }, { status: 503 });
    return body.index === 0 ? receipt(['copied', 'pending']) : receipt(['copied', 'copied']);
  });
  fireEvent.click(await screen.findByRole('button', { name: 'Make copies' }));
  const retry = await screen.findByRole('button', { name: 'Retry copies' });
  expect(calls).toHaveBeenCalledTimes(1);
  fireEvent.click(retry);
  expect(await screen.findByText('2 of 2 saved.')).toBeVisible();
  expect(calls.mock.calls.map(([body]) => body.index)).toEqual([0, 0, 1]);
});

it('maps a rejected resize fetch to status zero through the Files API', async () => {
  const fetch = vi.fn().mockRejectedValue(new TypeError('response lost'));
  const api = new FilesApi('', fetch);
  await expect(api.smallerCopies({ op: 'run_smaller_copy', plan_id: plan.id, index: 0 }))
    .rejects.toMatchObject({ status: 0, code: 'unknown' });
  expect(fetch).toHaveBeenCalledTimes(1);
});

it('rechecks the same published receipt once and then processes the next authorized image', async () => {
  const outputs = new Set<number>();
  let lost = false;
  const calls = mount(async body => {
    outputs.add(body.index!);
    if (!lost) {
      lost = true;
      throw new TypeError('reply dropped after publication');
    }
    return receipt(plan.items.map((_, index) => outputs.has(index) ? 'copied' : 'pending'));
  });
  fireEvent.click(await screen.findByRole('button', { name: 'Make copies' }));
  const recheck = await screen.findByRole('button', { name: 'Recheck copy' });
  expect(screen.getByRole('status')).toHaveTextContent('0 of 2 confirmed saved.');
  expect(calls).toHaveBeenCalledTimes(1);
  fireEvent.click(recheck);
  expect(await screen.findByText('2 of 2 saved.')).toBeVisible();
  expect(outputs.size).toBe(2);
  expect(calls.mock.calls.map(([body]) => [body.plan_id, body.index])).toEqual([[plan.id, 0], [plan.id, 0], [plan.id, 1]]);
});

it('allows a slow resize reply beyond the default SDK timeout', async () => {
  vi.useFakeTimers();
  try {
    const calls = mount((body, signal) => body.index === 0 ? new Promise((resolve, reject) => {
      signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')), { once: true });
      setTimeout(() => resolve(receipt(['copied', 'pending'])), 30_000);
    }) : receipt(['copied', 'copied']));
    await act(async () => {});
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Make copies' })); });
    await act(async () => { await vi.advanceTimersByTimeAsync(11_000); });
    expect(screen.getByRole('status')).toHaveTextContent('Making copies.');
    expect(calls).toHaveBeenCalledTimes(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(19_000); });
    expect(screen.getByRole('status')).toHaveTextContent('2 of 2 saved.');
  } finally {
    vi.useRealTimers();
  }
});

it.each(['second loss', 'denial', 'cancel'] as const)('does not offer another recheck after %s', async ending => {
  let attempts = 0;
  const calls = mount(async body => {
    if (body.op === 'cancel_smaller_copies') return Response.json({ ...plan, cancelled: true });
    if (++attempts === 2 && ending === 'denial') {
      return Response.json({ error: 'permission_denied', message: 'Access denied.' }, { status: 403 });
    }
    throw new TypeError('response lost');
  });
  fireEvent.click(await screen.findByRole('button', { name: 'Make copies' }));
  const recheck = await screen.findByRole('button', { name: 'Recheck copy' });
  await act(async () => { fireEvent.click(ending === 'cancel' ? screen.getByRole('button', { name: 'Cancel copies' }) : recheck); });
  expect(screen.queryByRole('button', { name: 'Recheck copy' })).not.toBeInTheDocument();
  expect(screen.getByRole('status')).toHaveTextContent(ending === 'cancel' ? 'Cancelled.' : '0 of 2 confirmed saved.');
  if (ending === 'denial') expect(screen.getByRole('alert')).toHaveTextContent('Access denied.');
  expect(calls.mock.calls.map(([body]) => body.index)).toEqual([0, ending === 'cancel' ? undefined : 0]);
});
