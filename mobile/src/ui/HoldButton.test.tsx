// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen } from '@testing-library/react-native';
import { AccessibilityInfo } from 'react-native';
import * as Haptics from 'expo-haptics';
import { HoldButton } from './HoldButton';

beforeEach(() => {
  jest.clearAllMocks();
  jest.spyOn(AccessibilityInfo, 'isReduceMotionEnabled').mockResolvedValue(true);
});
afterEach(() => jest.restoreAllMocks());

const down = (b: unknown) => fireEvent(b as never, 'pressIn', { nativeEvent: { touches: [{}] } });

it('taps on touch, beats once at the end of the two seconds, and completes exactly once', async () => {
  const done = jest.fn();
  const clock = jest.spyOn(performance, 'now').mockReturnValue(0);
  await render(<HoldButton testID="hold" label="Hold to stop" disabled={false} onComplete={done} />);
  const b = screen.getByTestId('hold');
  await down(b);
  expect(Haptics.impactAsync).toHaveBeenCalledWith('light');
  clock.mockReturnValue(2000);
  await fireEvent(b, 'longPress');
  expect(Haptics.impactAsync).toHaveBeenCalledWith('heavy');
  expect(done).toHaveBeenCalledWith(2000);
  expect(Haptics.impactAsync).toHaveBeenCalledTimes(2);
});

it('a released or too-short hold gives no completion beat and does nothing', async () => {
  const done = jest.fn();
  const clock = jest.spyOn(performance, 'now').mockReturnValue(0);
  await render(<HoldButton testID="hold" label="Hold to stop" disabled={false} onComplete={done} />);
  const b = screen.getByTestId('hold');
  await down(b);
  clock.mockReturnValue(1500);
  await fireEvent(b, 'longPress');
  await fireEvent(b, 'pressOut');
  expect(done).not.toHaveBeenCalled();
  expect(Haptics.impactAsync).not.toHaveBeenCalledWith('heavy');
});

it('a disabled button is silent', async () => {
  await render(<HoldButton testID="hold" label="Hold to stop" disabled onComplete={jest.fn()} />);
  await down(screen.getByTestId('hold'));
  expect(Haptics.impactAsync).not.toHaveBeenCalled();
});
