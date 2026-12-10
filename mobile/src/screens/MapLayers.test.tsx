// SPDX-License-Identifier: Apache-2.0
// G2b: Find and TAK layers on the map, from the Find API and the events stream. The box is a fake gateway.
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { Features, OP } from '../api/client';
import { MapScreen } from './MapScreen';

type Opts = { onEvent: (e: unknown) => void; onState?: (s: string) => void };
const streams: Opts[] = [];
jest.mock('../lib/events', () => ({
  ...jest.requireActual('../lib/events'),
  EventStream: class {
    constructor(o: Opts) {
      streams.push(o);
    }
    start() {}
    stop() {}
  },
}));
const mockKept = jest.fn();
jest.mock('../lib/mapPacks', () => ({ ...jest.requireActual('../lib/mapPacks'), localPacks: () => mockKept() }));
jest.mock('../device/location', () => ({ requestLocationPermission: async () => 'Allowed', currentPosition: jest.fn() }));
const mockCall = jest.fn();
const mockSdk = { call: (...a: unknown[]) => mockCall(...a) }; // one object, as the real client's `sdk` is
jest.mock('../api/client', () => ({ ...jest.requireActual('../api/client'), sdkOf: () => mockSdk }));

const mockSession = {
  api: { eventsEndpoint: () => ({ url: 'https://hub/v1/events', bearer: () => 't' }), sites: async () => [], mapPacks: async () => ({ packs: [], free_bytes: 1e9 }) },
  features: undefined as unknown,
};
jest.mock('../session', () => ({ useSignedIn: () => mockSession }));
jest.mock('../data', () => ({ useHubData: () => ({ refreshing: false, reload: async () => undefined, hubOffsetMs: 0 }), useNow: () => Date.now() }));

const stamp = () => new Date().toISOString();
const asset = (cls: string, id: string, lat: number, lon: number) => ({
  schema: 'onemind.event/v1', id: `${cls}${id}`, type: 'asset.value', ts: stamp(),
  subject: { asset_id: id, asset_class: cls, field: 'position' },
  data: { revision: 1, snapshot: true, datapoint: { schema: 'onemind.datapoint/v1', nats_subject: 'x', time: stamp(), quality: 'live', source: { kind: 'node', id: 'n' }, value: 1, position: { lat, lon } } },
});
const snapshot = (count: number) => ({ schema: 'onemind.event/v1', id: 's', type: 'stream.snapshot', ts: '', data: { count, state: 'ready' } });
const open = async (...events: unknown[]) => {
  await act(async () => {
    streams[0]!.onState?.('open');
    events.forEach((e) => streams[0]!.onEvent(e));
  });
};
const FIND = {
  devices: [
    { id: 'p1', label: 'Pixel', kind: 'phone', last_seen_at: stamp(), current: true, location_enabled: true, ring_available: false, location: { latitude: 40.5, longitude: -74.5, recorded_at: stamp() } },
    { id: 't1', label: 'Tablet', kind: 'app', last_seen_at: null, current: false, location_enabled: false, ring_available: false, location: null },
  ],
  current: null,
};

beforeEach(() => {
  streams.length = 0;
  mockKept.mockReset().mockReturnValue({ ny: 1 });
  mockCall.mockReset().mockResolvedValue(FIND);
  mockSession.features = new Features(new Set([OP.events, OP.sites, OP.mapPacks, OP.find]), 'openapi');
});

it('draws Find pins and TAK positions as their own map layers', async () => {
  await render(<MapScreen />);
  await open(asset('sensor', 'air', 40, -74), asset('tak.unit', 'alpha', 41, -73), snapshot(2));
  expect(mockCall).toHaveBeenCalledWith({ method: 'GET', path: '/v1/find' });
  expect((await screen.findByTestId('ml-source-find')).props.data.features).toHaveLength(1);
  expect(screen.getByTestId('ml-source-find').props.data.features[0].properties).toMatchObject({ key: 'find.p1', name: 'Pixel', fresh: 'fresh' });
  expect(screen.getByTestId('ml-source-tak').props.data.features[0].properties).toMatchObject({ key: 'tak.unit.alpha' });
  expect(screen.getByTestId('ml-source-assets').props.data.features.map((f: { properties: { key: string } }) => f.properties.key)).toEqual(['sensor.air']);
  expect(screen.getByText('Devices 1')).toBeTruthy();
  expect(screen.getByText('Find 1')).toBeTruthy();
  expect(screen.getByText('TAK 1')).toBeTruthy();
});

it('lists the device that does not share, with the reason, and opens a card for a pin', async () => {
  await render(<MapScreen />);
  await open(snapshot(0));
  expect(await screen.findByText('Location sharing is off on this device.')).toBeTruthy();
  await fireEvent.press(await screen.findByTestId('find-p1'));
  expect(screen.getByTestId('find-card')).toBeTruthy();
  expect(screen.getByText(/shared by the device with your consent/)).toBeTruthy();
});

it('turns a layer off and back on', async () => {
  await render(<MapScreen />);
  await open(asset('tak', 'alpha', 41, -73), snapshot(1));
  await screen.findByTestId('ml-source-find');
  await fireEvent.press(screen.getByTestId('layer-tak'));
  expect(screen.getByTestId('ml-source-tak').props.data.features).toHaveLength(0);
  await fireEvent.press(screen.getByTestId('layer-find'));
  expect(screen.getByTestId('ml-source-find').props.data.features).toHaveLength(0);
  expect(screen.queryByTestId('find-list')).toBeNull();
  await fireEvent.press(screen.getByTestId('layer-tak'));
  expect(screen.getByTestId('ml-source-tak').props.data.features).toHaveLength(1);
});

it('says honestly that TAK is silent and that nobody shares a location', async () => {
  mockCall.mockResolvedValue({ devices: [], current: null });
  await render(<MapScreen />);
  await open(snapshot(0));
  expect(await screen.findByText(/TAK is not sending positions/)).toBeTruthy();
  expect(await screen.findByText(/No device is sharing its location/)).toBeTruthy();
  expect(screen.getByTestId('ml-source-tak').props.data.features).toHaveLength(0);
});

it('keeps the last Find positions and says the refresh failed', async () => {
  jest.useFakeTimers({ advanceTimers: true });
  try {
    await render(<MapScreen />);
    await open(snapshot(0));
    await screen.findByTestId('find-p1');
    expect(screen.getByText('Find 1')).toBeTruthy();
    mockCall.mockRejectedValue(new Error('down'));
    await act(async () => { jest.advanceTimersByTime(31_000); });
    expect(await screen.findByText(/Find could not be refreshed/)).toBeTruthy();
    expect(screen.getByTestId('find-p1')).toBeTruthy();
    expect(screen.queryByText('Find 1')).toBeNull();
  } finally {
    jest.useRealTimers();
  }
});

it('hides the Find layer on a box without Find', async () => {
  mockSession.features = new Features(new Set([OP.events, OP.sites, OP.mapPacks]), 'openapi');
  await render(<MapScreen />);
  await open(snapshot(0));
  expect(screen.queryByTestId('layer-find')).toBeNull();
  expect(mockCall).not.toHaveBeenCalled();
});
