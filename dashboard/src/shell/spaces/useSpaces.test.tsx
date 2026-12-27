// SPDX-License-Identifier: Apache-2.0
import { NetworkError, OneMindError, UnexpectedResponseError } from '@onemind/sdk';
import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { newSpacesDocument } from '../../test/spacesHub';
import { useSpaces } from './useSpaces';

const snapshot = (etag = '"1"') => ({ spaces: newSpacesDocument(), etag });
const offline = () => new OneMindError(503, 'not_ready', 'The box is starting');
const advance = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
const online = () => act(async () => { window.dispatchEvent(new Event('online')); });

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

const emptyReply = (status: number) => new UnexpectedResponseError(status, 'unexpected_response', `HTTP ${status} without the OneMind error body`);

it.each([
  ['a missing reply', new NetworkError('could not reach the hub')],
  ['a failure without a body', emptyReply(503)],
  ['a failure with an empty sentence', new OneMindError(503, 'not_ready', '')],
  ['an empty success', new UnexpectedResponseError(200, 'unexpected_response', 'the hub did not answer with JSON (a proxy in the way?)')],
])('explains that it retries after %s', async (_label, error) => {
  const api = { get: vi.fn().mockRejectedValue(error), save: vi.fn() };
  const { result } = renderHook(() => useSpaces(api));
  await advance(0);
  expect(result.current.error).toBe('OneMind is not answering yet. It tries again by itself.');
  await advance(2000);
  expect(api.get).toHaveBeenCalledTimes(2);
  expect(api.save).not.toHaveBeenCalled();
});

it('keeps a sentence supplied by the hub', async () => {
  const api = { get: vi.fn().mockRejectedValue(offline()), save: vi.fn() };
  const { result } = renderHook(() => useSpaces(api));
  await advance(0);
  expect(result.current.error).toBe('The box is starting.');
});

it('reports a missing save reply without promising or making another write', async () => {
  const data = snapshot();
  const api = { get: vi.fn().mockResolvedValue(data), save: vi.fn().mockRejectedValue(emptyReply(503)) };
  const { result } = renderHook(() => useSpaces(api));
  await advance(0);
  act(() => result.current.update(doc => ({ ...doc, classic_desktop: true })));
  await advance(350);
  expect(result.current.error).toBe('OneMind is not answering yet.');
  expect(result.current.pending).toBe(true);
  await advance(60_000);
  await online();
  expect(api.save).toHaveBeenCalledTimes(1);
  expect(api.get).toHaveBeenCalledTimes(1);
});

it('makes no retry promise when a 401 has no sentence', async () => {
  const api = { get: vi.fn().mockRejectedValue(emptyReply(401)), save: vi.fn() };
  const { result } = renderHook(() => useSpaces(api));
  await advance(0);
  expect(result.current.error).toBe('OneMind is not answering yet.');
  await advance(60_000);
  await online();
  expect(api.get).toHaveBeenCalledTimes(1);
  expect(api.save).not.toHaveBeenCalled();
});

it('uses 2, 5, 10 and then 15 seconds between failed reads, without saving an unread document', async () => {
  const api = { get: vi.fn().mockRejectedValue(offline()), save: vi.fn() };
  const { result } = renderHook(() => useSpaces(api));
  await advance(0);
  act(() => result.current.update(doc => ({ ...doc, classic_desktop: true })));
  for (const [index, delay] of [2000, 5000, 10000, 15000, 15000].entries()) {
    await advance(delay - 1);
    expect(api.get).toHaveBeenCalledTimes(index + 1);
    await advance(1);
    expect(api.get).toHaveBeenCalledTimes(index + 2);
  }
  expect(result.current.doc).toBeUndefined();
  expect(api.save).not.toHaveBeenCalled();
});

it('reads immediately when back online, then cancels the scheduled read', async () => {
  const data = snapshot();
  const api = { get: vi.fn().mockRejectedValueOnce(offline()).mockResolvedValue(data), save: vi.fn() };
  const { result } = renderHook(() => useSpaces(api));
  await advance(0);
  await online();
  expect(result.current.doc).toEqual(data.spaces);
  await advance(60_000);
  await online();
  expect(api.get).toHaveBeenCalledTimes(2);
  expect(api.save).not.toHaveBeenCalled();
});

it('stops the schedule, online and manual retries when the hub answers 401', async () => {
  const api = { get: vi.fn().mockRejectedValue(new OneMindError(401, 'unauthenticated', 'Sign in')), save: vi.fn() };
  const { result } = renderHook(() => useSpaces(api));
  await advance(0);
  act(() => result.current.reload());
  await online();
  await advance(60_000);
  expect(api.get).toHaveBeenCalledTimes(1);
  expect(result.current.error).toBe('Sign in.');
  expect(api.save).not.toHaveBeenCalled();
});

it('cancels an old session schedule and ignores a late document when the client changes', async () => {
  const earlier = { get: vi.fn().mockRejectedValue(offline()), save: vi.fn() };
  let answerOld!: (data: ReturnType<typeof snapshot>) => void;
  const oldRead = new Promise<ReturnType<typeof snapshot>>(resolve => { answerOld = resolve; });
  const old = { get: vi.fn().mockReturnValue(oldRead), save: vi.fn() };
  const data = snapshot('"current"');
  const current = { get: vi.fn().mockResolvedValue(data), save: vi.fn().mockResolvedValue(data) };
  const { rerender, result, unmount } = renderHook(({ api }) => useSpaces(api), { initialProps: { api: earlier } });
  await advance(0);
  rerender({ api: old });
  rerender({ api: current });
  await advance(0);
  await act(async () => { answerOld(snapshot('"previous"')); });
  act(() => result.current.update(doc => ({ ...doc, classic_desktop: true })));
  await advance(350);
  expect(current.save).toHaveBeenCalledExactlyOnceWith({ ...data.spaces, classic_desktop: true }, '"current"');
  expect(old.save).not.toHaveBeenCalled();
  rerender({ api: earlier });
  await advance(0);
  unmount();
  await online();
  await advance(60_000);
  expect(earlier.get).toHaveBeenCalledTimes(2);
  expect(current.get).toHaveBeenCalledTimes(1);
});
