// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import ClockScreen from './ClockScreen';

const fixtures = vi.hoisted(() => ({
  items: [] as { id: string; title: string; kind: string; body: string; version: number }[],
  plays: vi.fn(),
}));

vi.mock('../registry', () => ({ useBuiltinClient: () => ({}) }));
vi.mock('../../lib/hooks', () => ({
  usePoll: () => ({ data: fixtures.items, loading: false, reload: vi.fn() }),
}));

class AudioProbe {
  currentTime = 0;
  state = 'suspended';
  destination = {};
  async resume() { this.state = 'running'; }
  async close() { this.state = 'closed'; }
  createGain() {
    return { gain: { setValueAtTime() {}, exponentialRampToValueAtTime() {} }, connect() {} };
  }
  createOscillator() {
    return { frequency: { value: 0 }, connect: (node: unknown) => node, start: fixtures.plays, stop() {} };
  }
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  fixtures.items.length = 0;
  fixtures.plays.mockClear();
});

it('enables local sound by request and rings a new timer only once', async () => {
  vi.useFakeTimers();
  vi.stubGlobal('AudioContext', AudioProbe);
  const start = Date.parse('2026-12-01T18:00:00Z');
  vi.setSystemTime(start);
  fixtures.items.push(
    { id: 'past', title: 'Past timer', kind: 'timer', body: new Date(start - 5000).toISOString(), version: 1 },
    { id: 'next', title: 'Tea', kind: 'timer', body: new Date(start + 2000).toISOString(), version: 1 },
  );
  render(<ClockScreen />);
  expect(fixtures.plays).not.toHaveBeenCalled();
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Enable sound on this box' })); });
  expect(screen.getByRole('button', { name: 'Sound enabled' })).toBeDisabled();
  expect(fixtures.plays).not.toHaveBeenCalled();
  await act(async () => { await vi.advanceTimersByTimeAsync(2000); });
  expect(fixtures.plays).toHaveBeenCalledTimes(1);
  expect(screen.getByRole('status')).toHaveTextContent('Tea finished.');
  await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
  expect(fixtures.plays).toHaveBeenCalledTimes(1);
});
