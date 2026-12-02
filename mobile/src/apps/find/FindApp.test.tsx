// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { components, OneMind } from '@onemind/sdk';
import { useAudioPlayer } from 'expo-audio';
import { AppState, type AppStateStatus } from 'react-native';
import { sdkOf } from '../../api/client';
import { currentPosition, requestLocationPermission } from '../../device/location';
import { FindApp } from './FindApp';

jest.mock('@react-navigation/native', () => ({ useIsFocused: () => true }));
jest.mock('../../api/client', () => ({ ...jest.requireActual('../../api/client'), sdkOf: jest.fn() }));
jest.mock('../../session', () => ({ useSignedIn: () => ({ api: {} }) }));
jest.mock('../../lock/LockProvider', () => ({ useIsLocked: () => false }));
jest.mock('../../device/location', () => ({ currentPosition: jest.fn(), requestLocationPermission: jest.fn() }));

type FindView = components['schemas']['FindView'];
type FindUpdate = components['schemas']['FindUpdate'];
const disabled = { location_enabled: false, ring_enabled: false, ring_pending: false, ring_id: null };
const ringId = 'e4d00000-0000-4000-8000-000000000048';
const fix = { latitude: 1, longitude: 2, accuracyMeters: 10, timestamp: 10 };
const play = jest.fn();
const seekTo = jest.fn(async () => undefined);
let appStateChanged: (state: AppStateStatus) => void;
let state: FindView['current'];
let devices: FindView['devices'];
const originalAppState = AppState.currentState;

const list = jest.fn(async (): Promise<FindView> => ({ current: state, devices }));
const updateDevice = jest.fn(async (change: FindUpdate) => {
  state = {
    ...state!,
    location_enabled: change.location_enabled ?? state!.location_enabled,
    ring_pending: change.acknowledge_ring ? false : state!.ring_pending,
    ring_id: change.acknowledge_ring ? null : state!.ring_id,
  };
  return state;
});
const call = jest.fn(async ({ method, path, body }: Parameters<OneMind['call']>[0]) => {
  if (method === 'GET' && path === '/v1/find') return list();
  if (method === 'POST' && path === '/v1/find/devices/other/ring') return { id: 'request' };
  if (method === 'PUT' && path === '/v1/find/device') return updateDevice(body as FindUpdate);
  throw new Error('Unexpected SDK call');
});

beforeEach(() => {
  jest.clearAllMocks();
  state = { ...disabled };
  devices = [];
  AppState.currentState = 'active';
  jest.spyOn(AppState, 'addEventListener').mockImplementation((_, handler) => {
    appStateChanged = handler as (state: AppStateStatus) => void;
    return { remove: jest.fn() };
  });
  jest.mocked(sdkOf).mockReturnValue({ call } as unknown as OneMind);
  jest.mocked(useAudioPlayer).mockReturnValue({ play, seekTo, isLoaded: true } as unknown as ReturnType<typeof useAudioPlayer>);
  jest.mocked(requestLocationPermission).mockResolvedValue('Allowed');
  jest.mocked(currentPosition).mockResolvedValue(fix);
});

afterEach(() => {
  AppState.currentState = originalAppState;
  jest.restoreAllMocks();
});

it('opts in before requesting a separate, explicit location fix', async () => {
  await render(<FindApp />);
  const allow = await screen.findByRole('button', { name: 'Allow location sharing' });
  expect(screen.queryByRole('button', { name: 'Share current location' })).toBeNull();
  expect(requestLocationPermission).not.toHaveBeenCalled();
  expect(updateDevice).not.toHaveBeenCalled();
  await fireEvent.press(allow);
  const share = await screen.findByRole('button', { name: 'Share current location' });
  expect(updateDevice).toHaveBeenLastCalledWith({ location_enabled: true });
  expect(currentPosition).not.toHaveBeenCalled();
  await fireEvent.press(share);
  expect(await screen.findByText('This phone shared its location with the box.')).toBeOnTheScreen();
  expect(updateDevice).toHaveBeenLastCalledWith({ latitude: 1, longitude: 2 });
  await fireEvent.press(screen.getByRole('button', { name: 'Turn off location sharing' }));
  expect(await screen.findByText('Shared location cleared.')).toBeOnTheScreen();
  expect(updateDevice).toHaveBeenLastCalledWith({ location_enabled: false });
  const keys = call.mock.calls.filter(([request]) => request.method === 'PUT')
    .map(([request]) => request.headers?.['Idempotency-Key']);
  expect(keys).toHaveLength(3);
  expect(new Set(keys).size).toBe(3);
  expect(keys.every(key => key?.length === 36)).toBe(true);
});

it('does not read or send a position if the OS denies access', async () => {
  state = { ...disabled, location_enabled: true };
  jest.mocked(requestLocationPermission).mockResolvedValue('Denied');
  await render(<FindApp />);
  await fireEvent.press(await screen.findByRole('button', { name: 'Share current location' }));
  expect(await screen.findByText(/allow location in phone settings/i)).toBeOnTheScreen();
  expect(currentPosition).not.toHaveBeenCalled();
  expect(updateDevice).not.toHaveBeenCalled();
});

it('discards a fix that resolves after the phone moves to the background', async () => {
  state = { ...disabled, location_enabled: true };
  let resolveFix!: (position: typeof fix) => void;
  jest.mocked(currentPosition).mockImplementationOnce(() => new Promise((resolve) => { resolveFix = resolve; }));
  await render(<FindApp />);
  await fireEvent.press(await screen.findByRole('button', { name: 'Share current location' }));
  await waitFor(() => expect(currentPosition).toHaveBeenCalledTimes(1));
  await act(async () => {
    AppState.currentState = 'background';
    appStateChanged('background');
    resolveFix(fix);
  });
  expect(updateDevice).not.toHaveBeenCalled();
});

it('plays the bundled sound only after the phone user accepts the exact pending ring', async () => {
  state = { ...disabled, ring_enabled: true, ring_pending: true, ring_id: ringId };
  await render(<FindApp />);
  expect(await screen.findByText('This phone received a ring request.')).toBeOnTheScreen();
  expect(play).not.toHaveBeenCalled();
  expect(updateDevice).not.toHaveBeenCalled();
  await fireEvent.press(screen.getByRole('button', { name: 'Play requested sound' }));
  expect(await screen.findByText('Ring request acknowledged.')).toBeOnTheScreen();
  expect(updateDevice).toHaveBeenCalledWith({ acknowledge_ring: ringId });
  expect(play).toHaveBeenCalledTimes(1);
  expect(updateDevice.mock.invocationCallOrder[0]).toBeLessThan(play.mock.invocationCallOrder[0]!);
});

it('does not play a sound if the pending request has expired', async () => {
  state = { ...disabled, ring_enabled: true, ring_pending: true, ring_id: ringId };
  updateDevice.mockRejectedValueOnce(new Error('request expired'));
  await render(<FindApp />);
  await fireEvent.press(await screen.findByRole('button', { name: 'Play requested sound' }));
  expect(await screen.findByText(/could not play this request/i)).toBeOnTheScreen();
  expect(play).not.toHaveBeenCalled();
});

it('requests a sound on a different opted-in phone through Approvals', async () => {
  devices = [{ id: 'other', label: 'Other phone', kind: 'phone', current: false, last_seen_at: null,
    location: null, location_enabled: false, ring_available: true }];
  await render(<FindApp />);
  await fireEvent.press(await screen.findByRole('button', { name: 'Request sound on Other phone' }));
  expect(await screen.findByText('Sound request submitted. Review it in Approvals.')).toBeOnTheScreen();
  expect(call).toHaveBeenCalledWith({
    method: 'POST', path: '/v1/find/devices/other/ring', headers: { 'Idempotency-Key': expect.any(String) },
  });
});
