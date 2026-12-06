// SPDX-License-Identifier: Apache-2.0
import { act, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { components } from '@onemind/sdk';
import { MockApi } from '../api/mock';
import { ApiError } from '../api/types';
import { SessionProvider, type SessionDeps } from '../session';
import { KioskScreenCode, SCREEN_POLL_MS } from './KioskScreenCode';
import { seriousViolations } from '../test/helpers';

type Screen = components['schemas']['KioskScreen'];
const NOTHING: Screen = { box_code: null, phone_pair: null };
const SETUP: Screen = { box_code: { code: '482913', what: 'set up OneMind', expires_at: 2_000_000_000 }, phone_pair: null };
const PAIR = 'onemind-join:v2?code=ABCD-EFGH-JKLM&ca=00&hub=https%3A%2F%2Fbox.local';

function mount(answers: Array<Screen | Error>, kiosk = true) {
  const kioskScreen = vi.fn(async (): Promise<Screen> => {
    const next = (answers.length > 1 ? answers.shift() : answers[0])!;
    if (next instanceof Error) throw next;
    return next;
  });
  const deps: SessionDeps = { mock: true, makeApi: (t) => Object.assign(new MockApi(t), { kioskScreen }) };
  render(<SessionProvider deps={deps}><KioskScreenCode kiosk={kiosk} /></SessionProvider>);
  return kioskScreen;
}

const later = async (ms = SCREEN_POLL_MS) => { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); };

beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { vi.useRealTimers(); });

describe('the box code on the kiosk screen', () => {
  it('shows the code while the gateway says setup is open, and hides it when it is used or expires', async () => {
    const ask = mount([SETUP, NOTHING]);
    await later(0);
    expect(screen.getByRole('status', { name: 'Box code' })).toHaveTextContent('482 913');
    expect(screen.getByText('For: set up OneMind')).toBeInTheDocument();
    await later();
    expect(ask).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole('status', { name: 'Box code' })).toBeNull();
    vi.useRealTimers();
    expect(await seriousViolations()).toEqual([]);
  });

  it('shows the phone pairing QR only while an owner has opened pairing', async () => {
    mount([{ box_code: null, phone_pair: { payload: PAIR, expires_at: 2_000_000_000 } }]);
    await later(0);
    expect(screen.getByRole('status', { name: 'Pair a phone' })).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'Phone pairing code' })).toBeInTheDocument();
  });

  it('shows nothing and stops asking where the gateway says this is not the box screen (404)', async () => {
    const ask = mount([new ApiError(404, 'not_found', 'not found')]);
    await later(0);
    await later(SCREEN_POLL_MS * 3);
    expect(ask).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole('status')).toBeNull();
  });

  it('keeps asking through a passing network error', async () => {
    const ask = mount([new ApiError(0, 'network', 'offline'), SETUP]);
    await later(0);
    expect(screen.queryByRole('status')).toBeNull();
    await later();
    expect(ask).toHaveBeenCalledTimes(2);
    expect(screen.getByRole('status', { name: 'Box code' })).toBeInTheDocument();
  });

  it('never asks off the kiosk (an ordinary browser tab)', async () => {
    const ask = mount([SETUP], false);
    await later(SCREEN_POLL_MS * 2);
    expect(ask).not.toHaveBeenCalled();
    expect(screen.queryByRole('status')).toBeNull();
  });
});
