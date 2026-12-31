// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { AppState, Linking, type AppStateStatus } from 'react-native';
import { PhotoBackupProvider } from './controller';
import { DEFAULT_SETTINGS as mockDefaultSettings } from './ledger';
import type { MediaAlbum, MediaPermission } from './media';
import { PhotoAlbumsScreen } from './PhotoAlbumsScreen';

const mockPermission = jest.fn<Promise<MediaPermission>, [boolean]>();
const mockAlbums = jest.fn<Promise<MediaAlbum[]>, []>();
jest.mock('./native', () => ({
  ExpoMedia: jest.fn(() => ({ permission: mockPermission, albums: mockAlbums })),
  FileStore: jest.fn(() => ({
    loadSettings: async () => ({ ...mockDefaultSettings, albums: ['camera'] }),
    loadLedger: async () => null,
  })),
  PLATFORM: 'android',
  readConditions: async () => ({ network: 'wifi', power: 'charging' }),
}));
jest.mock('./background', () => ({ setBackgroundBackup: async () => 'unknown' }));
jest.mock('../session', () => ({
  useSignedIn: () => ({ connection: { mode: 'live', hubUrl: 'https://box.example', token: 'test' } }),
}));
jest.mock('../data', () => ({ useHubData: () => ({ apps: undefined, refreshing: false }) }));

beforeEach(() => {
  mockPermission.mockReset().mockResolvedValue('granted');
  mockAlbums.mockReset().mockResolvedValue([]);
});

afterEach(() => jest.restoreAllMocks());

async function open() {
  await render(
    <PhotoBackupProvider>
      <PhotoAlbumsScreen />
    </PhotoBackupProvider>,
  );
}

it('offers access without reading albums first and shows the empty state after a grant', async () => {
  mockPermission.mockImplementation(async (request) => request ? 'granted' : 'undetermined');
  await open();
  const allow = await screen.findByRole('button', { name: 'Allow photo access' });
  expect(mockAlbums).not.toHaveBeenCalled();
  await fireEvent.press(allow);
  expect(mockPermission).toHaveBeenCalledWith(true);
  expect(await screen.findByText(/No albums with photos or videos/)).toBeTruthy();
  expect(mockAlbums).toHaveBeenCalledTimes(1);
});

it('opens phone settings when permission is blocked and reloads on return', async () => {
  let permission: MediaPermission = 'denied';
  mockPermission.mockImplementation(async () => permission);
  mockAlbums.mockResolvedValue([{ id: 'camera', title: 'Camera', count: 3 }]);
  const settings = jest.spyOn(Linking, 'openSettings').mockResolvedValue(undefined);
  let onAppState: ((state: AppStateStatus) => void) | undefined;
  jest.spyOn(AppState, 'addEventListener').mockImplementation((_type, listener) => {
    onAppState = listener;
    return { remove: jest.fn() };
  });
  await open();
  await fireEvent.press(await screen.findByRole('button', { name: 'Open phone settings' }));
  expect(settings).toHaveBeenCalledTimes(1);
  expect(mockAlbums).not.toHaveBeenCalled();
  expect(mockPermission).not.toHaveBeenCalledWith(true);
  permission = 'limited';
  await act(async () => onAppState?.('active'));
  expect(await screen.findByText('Camera')).toBeTruthy();
  expect(screen.getByTestId('album-camera')).toHaveProp('value', true);
  expect(screen.getByText(/only the photos and videos you allowed/)).toBeTruthy();
});

it('shows a retry after the library fails and keeps the saved selection when it loads', async () => {
  mockAlbums
    .mockRejectedValueOnce(new Error('native media read failed'))
    .mockResolvedValueOnce([
      { id: 'camera', title: 'Camera', count: 3 },
      { id: 'downloads', title: 'Downloads', count: 1 },
    ]);
  await open();
  const retry = await screen.findByRole('button', { name: 'Try again' });
  expect(screen.queryByText('Loading albums…')).toBeNull();
  expect(screen.queryByText('native media read failed')).toBeNull();
  await fireEvent.press(retry);
  expect(await screen.findByText('Camera')).toBeTruthy();
  expect(screen.getByTestId('album-camera')).toHaveProp('value', true);
  expect(screen.getByTestId('album-downloads')).toHaveProp('value', false);
});
