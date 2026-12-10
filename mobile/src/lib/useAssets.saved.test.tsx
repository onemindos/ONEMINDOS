// SPDX-License-Identifier: Apache-2.0
// G3b: the map opens with the copy saved on the phone until the box's own snapshot arrives; a live snapshot replaces it.
import { act, render, screen } from '@testing-library/react-native';
import { Text } from 'react-native';
import { Features, OP } from '../api/client';
import { MAP_SAVE_EVERY_MS, useAssets } from './useAssets';

type Opts = { onEvent: (e: unknown) => void; onState?: (s: string) => void };
const streams: Opts[] = [];
jest.mock('./events', () => ({
  ...jest.requireActual('./events'),
  EventStream: class { constructor(o: Opts) { streams.push(o); } start() {} stop() {} },
}));
const mockSession = { api: { eventsEndpoint: () => ({ url: 'https://hub/v1/events', bearer: () => 't' }) }, features: new Features(new Set([OP.events]), 'openapi') };
jest.mock('../session', () => ({ useSignedIn: () => mockSession }));
const copy = { 'sensor.air': { key: 'sensor.air', id: 'air', cls: 'sensor', fields: { temperature: { value: 20, time: '2026-12-01T00:00:00Z', quality: 'live', revision: 1, position: { lat: 40, lon: -74 } } } } };
let mockCopy: { value: unknown; savedAt: number } | undefined;
let mockReady = true;
const mockSave = jest.fn(async (_kind: string, value: unknown) => {
  mockCopy = { value, savedAt: Date.now() };
});
jest.mock('../sync/SyncProvider', () => ({ useSyncOptional: () => ({ ready: mockReady, snapshot: async () => mockCopy, saveSnapshot: mockSave }) }));

function Probe() {
  const f = useAssets();
  return <Text testID="p">{`${Object.keys(f.assets).join(',')}|${f.savedAt ?? 'live'}|${f.state}`}</Text>;
}
const text = () => screen.getByTestId('p').props.children as string;
const snapshot = { schema: 'onemind.event/v1', id: 's', type: 'stream.snapshot', ts: '', data: { count: 0, state: 'ready' } };
const value = { schema: 'onemind.event/v1', id: 'v', type: 'asset.value', ts: '', subject: { asset_id: 'door', asset_class: 'lock', field: 'state' }, data: { revision: 1, snapshot: true, datapoint: { schema: 'onemind.datapoint/v1', nats_subject: 'x', time: new Date().toISOString(), quality: 'live', source: { kind: 'node', id: 'n' }, value: 'locked' } } };

beforeEach(() => {
  streams.length = 0;
  mockSave.mockClear();
  mockCopy = { value: copy, savedAt: 1234 };
  mockReady = true;
});

it('shows the saved map first, then replaces it when the box sends its own snapshot', async () => {
  await render(<Probe />);
  await act(async () => { streams[0]!.onState?.('retrying'); });
  expect(text()).toBe('sensor.air|1234|retrying');
  await act(async () => { streams[0]!.onState?.('open'); streams[0]!.onEvent(value); streams[0]!.onEvent({ ...snapshot, data: { count: 1, state: 'ready' } }); });
  expect(text()).toBe('lock.door|live|open');
});

it('an empty live snapshot clears the saved map: nothing the box does not have is shown', async () => {
  await render(<Probe />);
  await act(async () => { streams[0]!.onState?.('open'); streams[0]!.onEvent(snapshot); });
  expect(text()).toBe('|live|open');
  await act(async () => {
    streams[0]!.onState?.('retrying');
    streams[0]!.onState?.('open');
    streams[0]!.onEvent({ ...snapshot, data: { count: 0, state: 'error' } });
  });
  expect(text()).toBe('|live|open');
});

it('keeps the saved map and does not overwrite it with an unavailable snapshot', async () => {
  jest.useFakeTimers();
  try {
    await render(<Probe />);
    await act(async () => {
      streams[0]!.onState?.('open');
      streams[0]!.onEvent({ ...snapshot, data: { count: 0, state: 'error' } });
    });
    await act(async () => { jest.advanceTimersByTime(1); });
    expect(text()).toBe('sensor.air|1234|open');
    expect(mockSave).not.toHaveBeenCalled();
  } finally {
    jest.useRealTimers();
  }
});

it('persists a confirmed empty map before a disconnect and offline reopen', async () => {
  jest.useFakeTimers();
  try {
    const first = await render(<Probe />);
    await act(async () => {
      streams[0]!.onState?.('open');
      streams[0]!.onEvent(value);
      streams[0]!.onEvent({ ...snapshot, data: { count: 1, state: 'ready' } });
    });
    await act(async () => { jest.advanceTimersByTime(1); });
    expect(mockCopy?.value).toHaveProperty(['lock.door']);

    await act(async () => {
      streams[0]!.onEvent(snapshot);
      streams[0]!.onState?.('retrying');
    });
    await first.unmount();
    expect(mockCopy?.value).toEqual({});

    await render(<Probe />);
    await act(async () => { streams[1]!.onState?.('retrying'); });
    expect(text()).toMatch(/^\|\d+\|retrying$/);
  } finally {
    jest.useRealTimers();
  }
});

it('persists a confirmed empty map when storage becomes ready after disconnect', async () => {
  mockReady = false;
  const first = await render(<Probe />);
  await act(async () => {
    streams[0]!.onState?.('open');
    streams[0]!.onEvent(snapshot);
    streams[0]!.onState?.('retrying');
  });
  expect(text()).toBe('|live|retrying');
  expect(mockSave).not.toHaveBeenCalled();

  mockReady = true;
  await first.rerender(<Probe />);
  await first.unmount();
  await render(<Probe />);
  await act(async () => { streams[1]!.onState?.('retrying'); });
  expect(text()).toMatch(/^\|\d+\|retrying$/);
  expect(mockSave).toHaveBeenCalledTimes(1);
  expect(mockSave).toHaveBeenCalledWith('map', {});
});

it('saves the newer confirmed map if it replaces a pending empty map before storage opens', async () => {
  mockReady = false;
  const first = await render(<Probe />);
  await act(async () => {
    streams[0]!.onState?.('open');
    streams[0]!.onEvent(snapshot);
    streams[0]!.onState?.('retrying');
    streams[0]!.onState?.('open');
    streams[0]!.onEvent(value);
    streams[0]!.onEvent({ ...snapshot, data: { count: 1, state: 'ready' } });
    streams[0]!.onState?.('retrying');
  });
  expect(text()).toBe('lock.door|live|retrying');
  expect(mockSave).not.toHaveBeenCalled();

  mockReady = true;
  await first.rerender(<Probe />);
  await first.unmount();
  await render(<Probe />);
  await act(async () => { streams[1]!.onState?.('retrying'); });
  expect(text()).toMatch(/^lock\.door\|\d+\|retrying$/);
  expect(mockSave).toHaveBeenCalledTimes(1);
  expect(mockSave).toHaveBeenCalledWith('map', expect.objectContaining({ 'lock.door': expect.anything() }));
});

it('shows nothing when no copy was saved', async () => {
  mockCopy = undefined;
  await render(<Probe />);
  expect(text()).toBe('|live|off');
});

it('saves the live map once it is complete, and the newest values after the quiet period', async () => {
  jest.useFakeTimers();
  try {
    await render(<Probe />);
    await act(async () => { streams[0]!.onState?.('open'); streams[0]!.onEvent(value); streams[0]!.onEvent({ ...snapshot, data: { count: 1, state: 'ready' } }); });
    await act(async () => { jest.advanceTimersByTime(1); });
    expect(mockSave).toHaveBeenCalledTimes(1);
    expect(mockSave).toHaveBeenLastCalledWith('map', expect.objectContaining({ 'lock.door': expect.anything() }));
    await act(async () => { streams[0]!.onEvent({ ...value, id: 'v2', data: { ...value.data, snapshot: false, revision: 2, datapoint: { ...value.data.datapoint, value: 'unlocked' } } }); });
    await act(async () => { jest.advanceTimersByTime(300); }); // the burst of values becomes one render
    await act(async () => { jest.advanceTimersByTime(MAP_SAVE_EVERY_MS); });
    expect(mockSave).toHaveBeenCalledTimes(2);
  } finally {
    jest.useRealTimers();
  }
});
