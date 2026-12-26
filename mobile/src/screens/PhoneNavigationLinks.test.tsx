// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen } from '@testing-library/react-native';
import { Linking } from 'react-native';
import { AppRoot } from '../../App';
import { Features, OP } from '../api/client';
import { mockApi, mockDeps } from '../test/mockHub';

jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);
jest.mock('expo-sharing', () => ({ getSharedPayloads: () => [], getResolvedSharedPayloadsAsync: async () => [], clearSharedPayloads: jest.fn() }));

it.each([
  ['onemind://home?space=tools', 'Tools'],
  ['onemind://home', undefined],
])('opens the right screen for %s', async (url, spaceName) => {
  const initialURL = jest.spyOn(Linking, 'getInitialURL').mockResolvedValue(url);
  const space = { kind: 'panels' as const, place_id: null, split: 0.6, wallpaper: 'default', layout: 'one' as const, slots: [] };
  const spaces = async () => ({
    version: 1, active_space_id: 'overview', classic_desktop: false,
    spaces: [{ ...space, id: 'overview', name: 'Overview' }, { ...space, id: 'tools', name: 'Tools' }],
  });
  try {
    await render(<AppRoot deps={mockDeps('owner-demo', { makeApi: (c) => Object.assign(mockApi(c), { spaces }) })} />);
    if (spaceName) expect(await screen.findByRole('header', { name: spaceName })).toBeTruthy();
    else expect(await screen.findByTestId('home')).toBeTruthy();
    expect(screen.queryByRole('header', { name: 'Overview' })).toBeNull();
  } finally {
    initialURL.mockResolvedValue(null);
  }
});

it('hides Spaces when the client has the method but the reachable hub omits it from OpenAPI', async () => {
  const spaces = jest.fn();
  const features = async () => new Features([OP.me], 'openapi');
  await render(<AppRoot deps={mockDeps('owner-demo', {
    makeApi: (c) => Object.assign(mockApi(c), { features, spaces }),
  })} />);
  await fireEvent.press(await screen.findByTestId('tab-me'));
  expect(await screen.findByTestId('you-Settings')).toBeTruthy();
  expect(screen.queryByTestId('you-Spaces')).toBeNull();
  expect(spaces).not.toHaveBeenCalled();
});
