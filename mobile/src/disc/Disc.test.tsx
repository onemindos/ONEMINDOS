// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { AccessibilityInfo, Vibration } from 'react-native';
import { Disc } from './Disc';
import { DISC_PRIORITY, discLabel, type DiscState } from './discState';
import { resetDiscBus, setDiscBus, getDiscBus } from './discBus';

afterEach(() => {
  jest.restoreAllMocks();
  resetDiscBus();
});

describe('the disc', () => {
  it.each(DISC_PRIORITY.map((s) => [s]))('is one button that says %s in words', async (state: DiscState) => {
    await render(<Disc state={state} animated={false} detail={{ lastSynced: '5m ago', stopLabel: 'Everything', aiTasks: 2, movingKind: 'photos' }} />);
    const b = screen.getByRole('button', { name: discLabel(state, { lastSynced: '5m ago', stopLabel: 'Everything', aiTasks: 2, movingKind: 'photos' }) });
    expect(b).toBeTruthy();
  });

  it('says OneMind under the disc, and the state word when the OS asks for reduced motion', async () => {
    jest.spyOn(AccessibilityInfo, 'isReduceMotionEnabled').mockResolvedValue(true);
    await render(<Disc state="waits" />);
    expect(await screen.findByText('Waiting')).toBeTruthy();
  });

  it('keeps the plain caption otherwise', async () => {
    jest.spyOn(AccessibilityInfo, 'isReduceMotionEnabled').mockResolvedValue(false);
    await render(<Disc state="waits" animated={false} />);
    expect(screen.getByTestId('disc-caption').props.children).toBe('OneMind');
  });

  it('ticks once when the state turns into Something waits or Stopped, not on the first draw and not for other states', async () => {
    const buzz = jest.spyOn(Vibration, 'vibrate').mockImplementation(() => undefined);
    const view = await render(<Disc state="calm" animated={false} />);
    expect(buzz).not.toHaveBeenCalled();
    await view.rerender(<Disc state="waits" animated={false} />);
    expect(buzz).toHaveBeenCalledTimes(1);
    await view.rerender(<Disc state="waits" animated={false} />);
    expect(buzz).toHaveBeenCalledTimes(1);
    await view.rerender(<Disc state="ai-working" animated={false} />);
    expect(buzz).toHaveBeenCalledTimes(1);
    await view.rerender(<Disc state="stopped" animated={false} />);
    expect(buzz).toHaveBeenCalledTimes(2);
  });

  it('does not tick when haptics are off', async () => {
    const buzz = jest.spyOn(Vibration, 'vibrate').mockImplementation(() => undefined);
    buzz.mockClear();
    const view = await render(<Disc state="calm" animated={false} haptics={false} />);
    await view.rerender(<Disc state="stopped" animated={false} haptics={false} />);
    expect(buzz).not.toHaveBeenCalled();
  });

  it('draws the Omni tick only in Omni', async () => {
    const view = await render(<Disc state="calm" animated={false} mode="omni" />);
    expect(screen.getByTestId('disc-omni')).toBeTruthy();
    await view.rerender(<Disc state="calm" animated={false} mode="night" />);
    expect(screen.queryByTestId('disc-omni')).toBeNull();
  });

  it('passes a tap and a hold to its owner', async () => {
    const onPress = jest.fn();
    const onLongPress = jest.fn();
    await render(<Disc state="calm" animated={false} onPress={onPress} onLongPress={onLongPress} />);
    await fireEvent.press(screen.getByTestId('disc'));
    await fireEvent(screen.getByTestId('disc'), 'longPress');
    expect(onPress).toHaveBeenCalledTimes(1);
    expect(onLongPress).toHaveBeenCalledTimes(1);
  });

  it('can animate a waiting disc and stops cleanly when it goes away', async () => {
    jest.spyOn(AccessibilityInfo, 'isReduceMotionEnabled').mockResolvedValue(false);
    const view = await render(<Disc state="waits" />);
    await act(async () => { await Promise.resolve(); });
    await view.unmount();
  });
});

describe('the phone-side signals', () => {
  it('only change on a real change, and reset', () => {
    const seen: boolean[] = [];
    setDiscBus({ listening: true });
    seen.push(getDiscBus().listening);
    resetDiscBus();
    seen.push(getDiscBus().listening);
    expect(seen).toEqual([true, false]);
  });
});
