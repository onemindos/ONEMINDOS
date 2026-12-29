// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { Unseen, UNSEEN_MS, usePoll } from './hooks';

vi.mock('../session', () => ({ useSession: () => ({ signOut: signedOut }) }));
const signedOut = vi.hoisted(() => () => undefined);
beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { vi.useRealTimers(); });

const ask = vi.fn(async () => 'answer');
function Page() { usePoll(ask, 5_000); return <input aria-label="Text" />; }
const page = (unseen: boolean) => <Unseen.Provider value={unseen}><Page /></Unseen.Provider>;
const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

it('asks once a minute in a window nobody sees, and at once when it is seen again', async () => {
  const view = render(page(false));
  await pass(10_000);
  expect(ask).toHaveBeenCalledTimes(3); // at the start and every 5 seconds
  const field = view.getByLabelText('Text');
  fireEvent.change(field, { target: { value: 'typed' } });
  view.rerender(page(true));
  await pass(UNSEEN_MS - 1);
  expect(ask).toHaveBeenCalledTimes(3);
  await pass(1);
  expect(ask).toHaveBeenCalledTimes(4);
  await pass(20_000);
  view.rerender(page(false));
  expect(ask).toHaveBeenCalledTimes(5);
  await pass(5_000);
  expect(ask).toHaveBeenCalledTimes(6);
  // Out of view for a moment only: what it knows is still fresh, so it does not ask again.
  view.rerender(page(true));
  await pass(1_000);
  view.rerender(page(false));
  expect(ask).toHaveBeenCalledTimes(6);
  expect(view.getByLabelText('Text')).toBe(field);
  expect(field).toHaveValue('typed');
});
