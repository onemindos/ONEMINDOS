// SPDX-License-Identifier: Apache-2.0
// G2: the Map tab with offline areas. MapLibre and the file layer are stand-ins; the box is a fake gateway.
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
const mockDownload = jest.fn();
const mockRemove = jest.fn();
jest.mock('../lib/mapPacks', () => ({
  ...jest.requireActual('../lib/mapPacks'),
  localPacks: () => mockKept(),
  downloadPack: (...a: unknown[]) => mockDownload(...a),
  removePack: (...a: unknown[]) => mockRemove(...a),
}));
const mockPosition = jest.fn();
jest.mock('../device/location', () => ({ requestLocationPermission: async () => 'Allowed', currentPosition: () => mockPosition() }));

const PACK = { id: 'ny', region: 'New York', bytes: 96_000_000, sha256: 'a'.repeat(64), installed_at: '2026-12-01T00:00:00Z' };
const mockSession = {
  api: {
    eventsEndpoint: () => ({ url: 'https://hub/v1/events', bearer: () => 't' }),
    sites: async () => [],
    mapPacks: async () => ({ packs: [PACK], free_bytes: 1e9 }),
  },
  features: undefined as unknown,
};
jest.mock('../session', () => ({ useSignedIn: () => mockSession }));
jest.mock('../data', () => ({ useHubData: () => ({ refreshing: false, reload: async () => undefined, hubOffsetMs: 0 }), useNow: () => Date.now() }));

const air = {
  schema: 'onemind.event/v1', id: 'a', type: 'asset.value', ts: new Date().toISOString(),
  subject: { asset_id: 'air', asset_class: 'sensor', field: 'temperature' },
  data: { revision: 1, snapshot: true, datapoint: { schema: 'onemind.datapoint/v1', nats_subject: 'x', time: new Date().toISOString(), quality: 'live', source: { kind: 'node', id: 'n' }, value: 20, unit: 'Cel', position: { lat: 40, lon: -74 } } },
};
const snap = { schema: 'onemind.event/v1', id: 's', type: 'stream.snapshot', ts: '', data: { count: 1, state: 'ready' } };
const feed = async () => {
  await act(async () => {
    streams[0]!.onState?.('open');
    streams[0]!.onEvent(air);
    streams[0]!.onEvent(snap);
  });
};

beforeAll(() => {
  mockSession.features = new Features(new Set([OP.events, OP.sites, OP.mapPacks]), 'openapi');
});
beforeEach(() => {
  streams.length = 0;
  mockKept.mockReset().mockReturnValue({});
  mockDownload.mockReset().mockResolvedValue(undefined);
  mockRemove.mockReset();
  mockPosition.mockReset();
});

it('keeps the plan and offers the box areas when nothing is kept on the phone', async () => {
  await render(<MapScreen />);
  await feed();
  expect(screen.getByTestId('map-plan')).toBeTruthy();
  expect(screen.queryByTestId('map-native')).toBeNull();
  expect(await screen.findByText('New York')).toBeTruthy();
  expect(screen.getByText('96 MB · on the box only')).toBeTruthy();
});

it('downloads an area from the box, then draws the map from it with the asset as a live point', async () => {
  await render(<MapScreen />);
  await feed();
  await fireEvent.press(await screen.findByTestId('get-ny'));
  expect(mockDownload).toHaveBeenCalledWith(mockSession.api, PACK);
  mockKept.mockReturnValue({ ny: PACK.bytes });
  expect(await screen.findByTestId('map-native')).toBeTruthy();
  const src = screen.getByTestId('ml-source-assets');
  expect(src.props.data.features).toHaveLength(1);
  expect(src.props.data.features[0].properties).toMatchObject({ key: 'sensor.air', fresh: 'fresh' });
});

it('says why a download failed and draws nothing', async () => {
  mockDownload.mockRejectedValue(new Error('The download stopped early (10 MB of 96 MB). Try again on a steady connection.'));
  await render(<MapScreen />);
  await feed();
  await fireEvent.press(await screen.findByTestId('get-ny'));
  expect(await screen.findByText(/stopped early/)).toBeTruthy();
  expect(screen.queryByTestId('map-native')).toBeNull();
});

it('removing the shown area falls back to the plan', async () => {
  mockKept.mockReturnValue({ ny: PACK.bytes });
  await render(<MapScreen />);
  await feed();
  expect(screen.getByTestId('map-native')).toBeTruthy();
  mockKept.mockReturnValue({});
  await fireEvent.press(await screen.findByTestId('drop-ny'));
  expect(mockRemove).toHaveBeenCalledWith('ny');
  expect(screen.queryByTestId('map-native')).toBeNull();
  expect(screen.getByTestId('map-plan')).toBeTruthy();
});

it('shows the phone position on the map only after the person asks, and explains a refusal', async () => {
  mockKept.mockReturnValue({ ny: PACK.bytes });
  mockPosition.mockResolvedValueOnce({ latitude: 40.1, longitude: -74.1, accuracyMeters: 5, timestamp: 1 });
  await render(<MapScreen />);
  await feed();
  expect(screen.getByTestId('ml-source-me').props.data.features).toHaveLength(0);
  await fireEvent.press(screen.getByTestId('map-locate'));
  expect(screen.getByTestId('ml-source-me').props.data.features[0].geometry.coordinates).toEqual([-74.1, 40.1]);
  mockPosition.mockRejectedValueOnce(new Error('Location access is off.'));
  await fireEvent.press(screen.getByTestId('map-locate'));
  expect(await screen.findByText('Location access is off.')).toBeTruthy();
});
