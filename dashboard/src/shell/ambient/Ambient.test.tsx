// SPDX-License-Identifier: Apache-2.0
import { act, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';
import { AMBIENT_IDLE_MS, ambientEnabled, briefAllowed, clockText } from './ambientRules';

beforeEach(() => vi.useFakeTimers({ shouldAdvanceTime: true }));
afterEach(() => vi.useRealTimers());

it('is on for the box screen by default and never elsewhere on its own', () => {
  expect(ambientEnabled(true, null)).toBe(true);
  expect(ambientEnabled(true, 'off')).toBe(false);
  expect(ambientEnabled(false, null)).toBe(false);
});

it('shows no personal brief unless the owner allowed it on this screen', () => {
  expect(briefAllowed(null)).toBe(false);
  expect(briefAllowed('off')).toBe(false);
  expect(briefAllowed('on')).toBe(true);
});

it('reads the clock in the viewer zone', () => {
  const c = clockText(Date.UTC(2026, 11, 2, 18, 5), 'en-US');
  expect(c.time).toMatch(/\d{1,2}:05/);
  expect(c.date).toMatch(/December 2/);
});

it('starts after the quiet spell on the box screen with a plain line, and a touch wakes it', async () => {
  window.sessionStorage.setItem('onemind.kiosk', '1');
  try {
    renderApp({ token: 'owner-demo' });
    await screen.findByRole('navigation', { name: 'Main' });
    expect(screen.queryByRole('status', { name: /ambient/ })).toBeNull();
    await act(async () => { vi.advanceTimersByTime(AMBIENT_IDLE_MS + 1000); });
    const shown = await screen.findByRole('status', { name: /OneMind ambient screen/ });
    expect(shown.textContent).toMatch(/All calm|not reachable|waiting|stopped/i);
    expect(shown.textContent).not.toMatch(/Good (morning|afternoon|evening)/);
    await act(async () => { window.dispatchEvent(new Event('pointerdown')); });
    expect(screen.queryByRole('status', { name: /OneMind ambient screen/ })).toBeNull();
  } finally {
    window.sessionStorage.removeItem('onemind.kiosk');
  }
});

it('never starts on an ordinary browser', async () => {
  renderApp({ token: 'owner-demo' });
  await screen.findByRole('navigation', { name: 'Main' });
  await act(async () => { vi.advanceTimersByTime(AMBIENT_IDLE_MS + 1000); });
  expect(screen.queryByRole('status', { name: /ambient/ })).toBeNull();
});
