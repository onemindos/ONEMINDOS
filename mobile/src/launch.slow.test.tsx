// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import * as SplashScreen from 'expo-splash-screen';
import { AppRoot } from '../App';
import { INSTANCE } from './api/fixtures';
import type { Instance } from './api/types';
import { POLL_MS } from './data';
import { v0Api } from './test/fakes';
import { APP_LAUNCH_LIMIT_MS } from './ui/LaunchHandoff';

jest.mock('expo-splash-screen', () => ({
  preventAutoHideAsync: jest.fn(async () => true),
  hideAsync: jest.fn(async () => undefined),
}));
jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);
jest.mock('expo-sharing', () => ({ getSharedPayloads: () => [], getResolvedSharedPayloadsAsync: async () => [], clearSharedPayloads: jest.fn() }));

it('allows navigation when the next poll begins before the first box refresh finishes', async () => {
  // Advance the app timers while React can still drain queued renders.
  jest.useFakeTimers({ doNotFake: ['setImmediate', 'clearImmediate', 'performance'] });
  try {
    let reply!: (value: Instance) => void;
    const first = new Promise<Instance>((resolve) => { reply = resolve; });
    const instance = jest.fn(() => new Promise<Instance>(() => undefined)).mockReturnValueOnce(first);
    const api = v0Api({ instance });
    await render(<AppRoot deps={{
      load: async () => ({ mode: 'live', hubUrl: 'https://hub.example', token: 'test' }),
      save: async () => undefined,
      clear: async () => undefined,
      makeApi: () => api,
    }} />);
    await waitFor(() => expect(instance).toHaveBeenCalledTimes(1));
    await act(async () => { jest.advanceTimersByTime(Math.max(APP_LAUNCH_LIMIT_MS, POLL_MS) + 1); });
    expect(instance.mock.calls.length).toBeGreaterThanOrEqual(2);
    await act(async () => { reply(INSTANCE); });
    expect(screen.queryByTestId('launch-loader')).toBeNull();
    expect(SplashScreen.hideAsync).toHaveBeenCalledTimes(1);
    await fireEvent.press(await screen.findByTestId('avatar'));
    expect(await screen.findByTestId('you-Settings')).toBeTruthy();
  } finally {
    jest.useRealTimers();
  }
});
