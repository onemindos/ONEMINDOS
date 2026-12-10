// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen } from '@testing-library/react-native';
import type { OneMind } from '@onemind/sdk';
import { sdkOf } from '../../api/client';
import { NativeLibrary } from './NativeLibrary';

const mockNavigate = jest.fn();
const mockApi = { apps: jest.fn() };
const call = jest.fn();
jest.mock('@react-navigation/native', () => ({
  useFocusEffect: (effect: () => void | (() => void)) => jest.requireActual('react').useEffect(effect, [effect]),
  useNavigation: () => ({ navigate: mockNavigate }),
}));
jest.mock('../../session', () => ({ useSignedIn: () => ({ api: mockApi }) }));
jest.mock('../../api/client', () => ({ ...jest.requireActual('../../api/client'), sdkOf: jest.fn() }));

beforeEach(() => {
  jest.clearAllMocks();
  jest.mocked(sdkOf).mockReturnValue({ call } as unknown as OneMind);
});

it.each([
  ['media', 'jellyfin', 'Jellyfin', 'not_installed', 'not_installed', 'Jellyfin is not installed'],
  ['news', 'freshrss', 'FreshRSS', 'blocked', 'not_installed', 'FreshRSS is blocked in Market'],
  ['library', 'calibre-web', 'Calibre-Web', 'not_installed', 'stopped', 'Calibre-Web is stopped'],
] as const)('opens the %s dependency in Market', async (kind, engine, name, state, status, title) => {
  call.mockResolvedValue({ engine, state, items: [] });
  mockApi.apps.mockResolvedValue([{ id: engine, name, status }]);
  await render(<NativeLibrary kind={kind} />);

  expect(await screen.findByText(title)).toBeTruthy();
  await fireEvent.press(screen.getByRole('button', { name: `View ${name} in Market` }));
  expect(mockNavigate).toHaveBeenCalledWith('AppDetail', { id: engine });
  expect(call).toHaveBeenCalledWith({ method: 'GET', path: `/v1/native-library/${kind}` });
});

it('explains when the dependency is absent without offering a broken link', async () => {
  call.mockResolvedValue({ engine: 'jellyfin', state: 'not_installed', items: [] });
  mockApi.apps.mockResolvedValue([]);
  await render(<NativeLibrary kind="media" />);

  expect(await screen.findByText('Jellyfin is not offered in Market on this box')).toBeTruthy();
  expect(screen.queryByRole('button', { name: /in Market/ })).toBeNull();
});

it('shows ready items without a Market lookup', async () => {
  call.mockResolvedValue({ engine: 'jellyfin', state: 'ready', items: [{ id: 'a', title: 'A recording' }] });
  await render(<NativeLibrary kind="media" />);

  expect(await screen.findByText('A recording')).toBeTruthy();
  expect(mockApi.apps).not.toHaveBeenCalled();
});
