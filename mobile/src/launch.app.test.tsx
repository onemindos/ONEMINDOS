// SPDX-License-Identifier: Apache-2.0
import { act, render, screen, waitFor } from '@testing-library/react-native';
import * as SplashScreen from 'expo-splash-screen';
import { AppRoot } from '../App';
import { INSTANCE } from './api/fixtures';
import type { Instance } from './api/types';
import { v0Api } from './test/fakes';

jest.mock('expo-splash-screen', () => ({
  preventAutoHideAsync: jest.fn(async () => true),
  hideAsync: jest.fn(async () => undefined),
}));
jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);
jest.mock('expo-sharing', () => ({ getSharedPayloads: () => [], getResolvedSharedPayloadsAsync: async () => [], clearSharedPayloads: jest.fn() }));

it('dismisses the native splash when the paired box answers the first refresh', async () => {
  // React's async act uses setImmediate to drain queued renders on Node 22.
  jest.useFakeTimers({ doNotFake: ['setImmediate', 'clearImmediate', 'performance'] });
  try {
    let reply!: (value: Instance) => void;
    const pending = new Promise<Instance>((resolve) => { reply = resolve; });
    const instance = jest.fn(() => pending);
    const api = v0Api({ instance });
    await render(<AppRoot deps={{
      load: async () => ({ mode: 'live', hubUrl: 'https://hub.example', token: 'test' }),
      save: async () => undefined,
      clear: async () => undefined,
      makeApi: () => api,
    }} />);
    await waitFor(() => expect(instance).toHaveBeenCalled());
    expect(SplashScreen.hideAsync).not.toHaveBeenCalled();
    expect(screen.getByTestId('launch-mark')).toBeTruthy();
    await act(async () => { reply(INSTANCE); });
    expect(await screen.findByTestId('home')).toBeTruthy();
    expect(SplashScreen.hideAsync).toHaveBeenCalledTimes(1);
    expect(screen.queryByTestId('launch-loader')).toBeNull();
  } finally {
    jest.useRealTimers();
  }
});
