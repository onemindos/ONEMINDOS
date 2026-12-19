// SPDX-License-Identifier: Apache-2.0
// The phone-pairing check must not poll once a second for hours (the lab box logged ~2000 calls in 2.5 h).
import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { FeaturesStep } from './FeaturesStep';

function setHidden(hidden: boolean) {
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden });
  document.dispatchEvent(new Event('visibilitychange'));
}

async function open(expiresInMs: number, check: ReturnType<typeof vi.fn>) {
  const pairing = { payload: 'onemind://pair', code: 'ABCD-1234', expiresAt: new Date(Date.now() + expiresInMs).toISOString(), ticketId: 't1' };
  render(<FeaturesStep theme="system" brief canSaveBrief={false} onPairPhone={async () => pairing} onCheckPhone={check} onTheme={vi.fn()} onBrief={vi.fn()} />);
  fireEvent.click(screen.getByRole('button', { name: /Show the pairing code/ }));
  await run(0);
  expect(screen.getByText('ABCD-1234')).toBeInTheDocument();
}
function run(ms: number) { return act(async () => { await vi.advanceTimersByTimeAsync(ms); }); }

beforeEach(() => { vi.useFakeTimers({ shouldAdvanceTime: false }); });
afterEach(() => { setHidden(false); vi.useRealTimers(); });

it('shows the full pairing text in the QR disclosure when a camera cannot be used', async () => {
  await open(30_000, vi.fn().mockResolvedValue(false));
  const disclosure = screen.getByText('Pairing text', { selector: 'summary' });
  expect(disclosure.parentElement).not.toHaveAttribute('open');
  expect(disclosure.parentElement).toHaveTextContent('onemind://pair');
});

it('asks every second for the first minute, then slows down', async () => {
  const check = vi.fn().mockResolvedValue(false);
  await open(3_600_000, check);
  await run(60_000);
  const first = check.mock.calls.length;
  expect(first).toBeGreaterThanOrEqual(55);
  expect(first).toBeLessThanOrEqual(61);
  await run(60_000);
  expect(check.mock.calls.length - first).toBeLessThanOrEqual(15);
  const second = check.mock.calls.length;
  await run(600_000);
  expect(check.mock.calls.length - second).toBeLessThanOrEqual(70);
});

it('stops asking once the code has expired', async () => {
  const check = vi.fn().mockResolvedValue(false);
  await open(30_000, check);
  await run(40_000);
  const after = check.mock.calls.length;
  await run(600_000);
  expect(check.mock.calls.length).toBe(after);
});

it('does not ask while the tab is hidden, and asks again when it comes back', async () => {
  const check = vi.fn().mockResolvedValue(false);
  await open(3_600_000, check);
  await run(5_000);
  setHidden(true);
  await run(1_000);
  const frozen = check.mock.calls.length;
  await run(300_000);
  expect(check.mock.calls.length).toBe(frozen);
  setHidden(false);
  await run(2_000);
  expect(check.mock.calls.length).toBeGreaterThan(frozen);
});
