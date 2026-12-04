// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen } from '@testing-library/react-native';
import { StatusSurfaceSection } from './StatusSurfaceSection';
import * as native from '../../modules/onemind-home';
import * as notifications from '../device/notifications';

const fake = { setStatusNotification: jest.fn(), statusNotificationEnabled: jest.fn(() => false), setStatus: jest.fn(), setNeedsYou: jest.fn(), setSpacePanel: jest.fn(), clear: jest.fn(), canPin: jest.fn(), pinShortcut: jest.fn() };

beforeEach(() => {
  jest.clearAllMocks();
  fake.statusNotificationEnabled.mockReturnValue(false);
  Object.defineProperty(native, 'homeNative', { value: fake, configurable: true });
});
afterEach(() => { Object.defineProperty(native, 'homeNative', { value: undefined, configurable: true }); jest.restoreAllMocks(); });

it('is not shown where the native module is missing (iPhone, Expo Go)', async () => {
  Object.defineProperty(native, 'homeNative', { value: undefined, configurable: true });
  await render(<StatusSurfaceSection />);
  expect(screen.queryByTestId('status-surface')).toBeNull();
});

it('turns the status line on only after notifications are allowed', async () => {
  jest.spyOn(notifications, 'allowNotifications').mockResolvedValue(false);
  await render(<StatusSurfaceSection />);
  await fireEvent.press(screen.getByTestId('status-surface-toggle'));
  expect(fake.setStatusNotification).not.toHaveBeenCalled();
  expect(await screen.findByText(/Nothing was turned on/)).toBeTruthy();
  jest.spyOn(notifications, 'allowNotifications').mockResolvedValue(true);
  await fireEvent.press(screen.getByTestId('status-surface-toggle'));
  await screen.findByText('Turn off the status line');
  expect(fake.setStatusNotification).toHaveBeenCalledWith(true);
  await fireEvent.press(screen.getByTestId('status-surface-toggle'));
  expect(fake.setStatusNotification).toHaveBeenLastCalledWith(false);
});
