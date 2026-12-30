// SPDX-License-Identifier: Apache-2.0
import { act, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { components } from '@onemind/sdk';
import { MockApi } from '../api/mock';
import { SessionProvider, type SessionDeps } from '../session';
import { DevLayerBanner, DEV_LAYER_POLL_MS, devLayerText, unlockedText } from './DevLayerBanner';
import { seriousViolations } from '../test/helpers';

type DevLayer = components['schemas']['DevLayer'];
const OFF: DevLayer = { active: false, parts: [], unlocked_until: null };
const ON: DevLayer = { active: true, parts: ['gateway', 'dashboard'], unlocked_until: null };
const UNLOCKED: DevLayer = { active: false, parts: [], unlocked_until: '2099-01-01T06:00:00Z' };

function mount(answers: Array<DevLayer | Error>) {
  const devLayer = vi.fn(async (): Promise<DevLayer> => {
    const next = (answers.length > 1 ? answers.shift() : answers[0])!;
    if (next instanceof Error) throw next;
    return next;
  });
  const deps: SessionDeps = { mock: true, makeApi: (t) => Object.assign(new MockApi(t), { devLayer }) };
  const view = render(<SessionProvider deps={deps}><DevLayerBanner /></SessionProvider>);
  return { devLayer, view };
}

const later = async (ms = DEV_LAYER_POLL_MS) => { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); };

beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { vi.useRealTimers(); });

describe('the DEV banner', () => {
  it('shows while the gateway says lab dev code runs, naming the parts, and goes when it stops', async () => {
    const { devLayer } = mount([ON, OFF]);
    await later(0);
    expect(screen.getByRole('status', { name: 'Dev code running' })).toHaveTextContent('DEV CODE: gateway, dashboard');
    await later();
    expect(devLayer).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole('status', { name: 'Dev code running' })).toBeNull();
  });

  it('shows nothing on a release box', async () => {
    mount([OFF]);
    await later(0);
    expect(screen.queryByRole('status', { name: 'Dev code running' })).toBeNull();
  });

  it('shows nothing on an error, and comes back when the gateway answers again', async () => {
    mount([new Error('offline'), ON]);
    await later(0);
    expect(screen.queryByRole('status', { name: 'Dev code running' })).toBeNull();
    await later();
    expect(screen.getByRole('status', { name: 'Dev code running' })).toBeInTheDocument();
  });

  it('shows nothing on a test double without the call', async () => {
    const deps: SessionDeps = { mock: true, makeApi: (t) => new MockApi(t) };
    render(<SessionProvider deps={deps}><DevLayerBanner /></SessionProvider>);
    await later(0);
    expect(screen.queryByRole('status', { name: 'Dev code running' })).toBeNull();
  });

  it('says DEV CODE even when no known part is named', () => {
    expect(devLayerText([])).toBe('DEV CODE');
    expect(devLayerText(['daemon'])).toBe('DEV CODE: daemon');
  });

  it('shows the lab unlock and until when, with or without dev code, and goes when it ends', async () => {
    mount([UNLOCKED, { ...ON, unlocked_until: UNLOCKED.unlocked_until }, OFF]);
    await later(0);
    const until = unlockedText(UNLOCKED.unlocked_until);
    expect(until).toMatch(/^LAB UNLOCKED until /);
    expect(screen.getByRole('status', { name: 'Lab box unlocked' })).toHaveTextContent(until);
    expect(screen.getByRole('status', { name: 'Lab box unlocked' })).toHaveTextContent('lab-dev.sh lock ends it');
    await later();
    expect(screen.getByRole('status', { name: 'Dev code running' })).toHaveTextContent(`DEV CODE: gateway, dashboard · ${until}`);
    await later();
    expect(screen.queryByRole('status')).toBeNull();
  });

  it('says nothing about an unlock it cannot read', () => {
    expect(unlockedText(null)).toBe('');
    expect(unlockedText('not a time')).toBe('');
  });

  it('has no serious accessibility violations', async () => {
    vi.useRealTimers();
    const { view } = mount([ON]);
    await screen.findByRole('status', { name: 'Dev code running' });
    expect(await seriousViolations(view.container)).toEqual([]);
  });
});
