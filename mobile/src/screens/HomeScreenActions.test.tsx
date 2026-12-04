// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen } from '@testing-library/react-native';

const mockNative = { canPin: jest.fn(() => true), pinShortcut: jest.fn(() => true), setSpacePanel: jest.fn(), setNeedsYou: jest.fn(), clear: jest.fn() };
let mockOn = true;
jest.mock('../../modules/onemind-home', () => ({ get homeNative() { return mockOn ? mockNative : undefined; } }));
jest.mock('../data', () => ({ useHubData: () => ({ pendingCount: 2, actions: [] }) }));

import { HomeScreenActions } from './HomeScreenActions';

beforeEach(() => { mockOn = true; jest.clearAllMocks(); });

it('is not on screen where the launcher cannot pin', async () => {
  mockOn = false;
  await render(<HomeScreenActions kind="space" id="s1" name="Home" />);
  expect(screen.queryByTestId('pin-home')).toBeNull();
});

it('pins a Space with a link that opens that Space', async () => {
  await render(<HomeScreenActions kind="space" id="s1" name="Hermes" />);
  fireEvent.press(screen.getByTestId('pin-home'));
  expect(mockNative.pinShortcut).toHaveBeenCalledWith('space:s1', 'Hermes', 'onemind://spaces?space=s1');
  expect(await screen.findByText('Your launcher will ask where to put the icon.')).toBeTruthy();
});

it('pins an app to its page and offers no widget button for it', async () => {
  await render(<HomeScreenActions kind="app" id="hermes" name="Hermes" />);
  expect(screen.queryByTestId('pin-widget')).toBeNull();
  fireEvent.press(screen.getByTestId('pin-home'));
  expect(mockNative.pinShortcut).toHaveBeenCalledWith('app:hermes', 'Hermes', 'onemind://apps/hermes');
});

it('says so when the launcher refuses', async () => {
  mockNative.pinShortcut.mockReturnValueOnce(false);
  await render(<HomeScreenActions kind="app" id="x" name="X" />);
  fireEvent.press(screen.getByTestId('pin-home'));
  expect(await screen.findByText('This launcher would not add the icon.')).toBeTruthy();
});

it('puts only on-screen words in the Space widget', async () => {
  await render(<HomeScreenActions kind="space" id="s1" name="Home" panelLine="Approvals" />);
  fireEvent.press(screen.getByTestId('pin-widget'));
  expect(mockNative.setSpacePanel).toHaveBeenCalledWith('Home', ['Approvals', '2 awaiting a decision'], expect.any(Number));
});
