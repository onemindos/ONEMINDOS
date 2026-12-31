// SPDX-License-Identifier: Apache-2.0
import { MediaLibrary } from '../device/files';
import { ExpoMedia } from './native';

jest.mock('expo-media-library/legacy', () => ({
  getPermissionsAsync: jest.fn(),
  requestPermissionsAsync: jest.fn(),
}));

it('checks and requests only the declared photo and video permissions', async () => {
  const granted = { granted: true, canAskAgain: true, expires: 'never', status: 'granted' } as MediaLibrary.PermissionResponse;
  const undetermined = { ...granted, granted: false, status: 'undetermined' } as MediaLibrary.PermissionResponse;
  jest.mocked(MediaLibrary.getPermissionsAsync).mockResolvedValue(undetermined);
  jest.mocked(MediaLibrary.requestPermissionsAsync).mockResolvedValue(granted);

  expect(await new ExpoMedia().permission(true)).toBe('granted');
  expect(MediaLibrary.getPermissionsAsync).toHaveBeenCalledWith(false, ['photo', 'video']);
  expect(MediaLibrary.requestPermissionsAsync).toHaveBeenCalledWith(false, ['photo', 'video']);
});
