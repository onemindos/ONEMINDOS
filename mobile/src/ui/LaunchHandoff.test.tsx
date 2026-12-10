// SPDX-License-Identifier: Apache-2.0
import { act, render, screen, waitFor } from '@testing-library/react-native';
import * as SplashScreen from 'expo-splash-screen';
import { AccessibilityInfo, Text } from 'react-native';
import { LaunchHandoff, LaunchLoader, NATIVE_SPLASH_LIMIT_MS } from './LaunchHandoff';

jest.mock('expo-splash-screen', () => ({
  preventAutoHideAsync: jest.fn(async () => true),
  hideAsync: jest.fn(async () => undefined),
}));

afterEach(() => {
  jest.useRealTimers();
  jest.restoreAllMocks();
});

it('holds the native splash, reveals the loader if startup is slow, and hides only once', async () => {
  jest.useFakeTimers({ doNotFake: ['performance'] });
  const view = await render(<LaunchHandoff waiting><Text>Home</Text></LaunchHandoff>);
  expect(SplashScreen.preventAutoHideAsync).toHaveBeenCalledTimes(1);
  expect(SplashScreen.hideAsync).not.toHaveBeenCalled();
  expect(screen.queryByText('Home')).toBeNull();
  expect(screen.getByTestId('launch-mark')).toHaveStyle({ width: 88, height: 88 });

  await act(async () => { jest.advanceTimersByTime(NATIVE_SPLASH_LIMIT_MS); });
  expect(SplashScreen.hideAsync).toHaveBeenCalledTimes(1);
  expect(screen.getByTestId('launch-loader')).toBeTruthy();
  expect(screen.queryByText('Home')).toBeNull();

  await view.rerender(<LaunchHandoff><Text>Home</Text></LaunchHandoff>);
  expect(await screen.findByText('Home')).toBeTruthy();
  expect(screen.queryByTestId('launch-loader')).toBeNull();
  await view.rerender(<LaunchHandoff waiting><Text>Home</Text></LaunchHandoff>);
  expect(screen.getByText('Home')).toBeTruthy();
  expect(SplashScreen.hideAsync).toHaveBeenCalledTimes(1);
});

it.each([true, false])('uses the system Reduce Motion preference (%s)', async (reduced) => {
  const preference = jest.spyOn(AccessibilityInfo, 'isReduceMotionEnabled').mockResolvedValue(reduced);
  await render(<LaunchLoader />);
  expect(preference).toHaveBeenCalled();
  await waitFor(() => expect(screen.getByTestId(reduced ? 'launch-still' : 'launch-spinner')).toBeTruthy());
  expect(screen.queryByTestId(reduced ? 'launch-spinner' : 'launch-still')).toBeNull();
  expect(screen.getByRole('progressbar', { name: 'Opening OneMind' })).toBeTruthy();
});
