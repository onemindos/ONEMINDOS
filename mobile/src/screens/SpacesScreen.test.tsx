// SPDX-License-Identifier: Apache-2.0
import type { SpacesDocument } from '@onemind/sdk';
import { fireEvent, render, screen } from '@testing-library/react-native';
import { useSignedIn } from '../session';
import { SpacesScreen, spacePanels } from './SpacesScreen';

let mockSpace: string | undefined;
jest.mock('@react-navigation/native', () => ({
  useNavigation: () => ({ navigate: jest.fn() }),
  useRoute: () => ({ params: mockSpace ? { space: mockSpace } : undefined }),
  useFocusEffect: (callback: () => void) => jest.requireActual('react').useEffect(callback, [callback]),
}));
jest.mock('../session', () => ({ useSignedIn: jest.fn() }));
jest.mock('../data', () => ({ useHubData: () => ({ loading: false, pendingCount: 2, actions: [] }) }));

const space = {
  kind: 'panels', place_id: null, split: 0.6, wallpaper: 'default',
} as const;
const doc: SpacesDocument = {
  version: 1, active_space_id: 'daily', classic_desktop: false,
  spaces: [
    { ...space, id: 'overview', name: 'Overview', layout: 'one', slots: [] },
    { ...space, id: 'daily', name: 'Daily', layout: 'two', slots: [
      { tabs: ['work', 'approvals'], active_tab: 1 },
      { tabs: ['unsupported-panel'], active_tab: 0 },
    ] },
    { ...space, id: 'tools', name: 'Tools', layout: 'one', slots: [{ tabs: ['backups'], active_tab: 0 }] },
  ],
};

it('keeps ordered panel boundaries including a Space without panels', () => {
  expect(spacePanels(doc).map(p => [p.space.id, p.index])).toEqual([
    ['overview', 0], ['daily', 0], ['daily', 1], ['tools', 0],
  ]);
});

it('loads the active Space as panel cards and swipes between Spaces', async () => {
  const spaces = jest.fn().mockResolvedValue(doc);
  jest.mocked(useSignedIn).mockReturnValue({ api: { spaces } } as unknown as ReturnType<typeof useSignedIn>);
  await render(<SpacesScreen />);
  expect(await screen.findByText('Daily')).toBeTruthy();
  expect(screen.getByText('Space 2 of 3')).toBeTruthy();
  // Both panels of the Space are cards on the one screen.
  expect(screen.getByText('2 awaiting a decision')).toBeTruthy();
  expect(screen.getByText('Open this panel on your box.')).toBeTruthy();
  await fireEvent.press(screen.getByRole('button', { name: 'Next Space' }));
  expect(screen.getByText('Tools')).toBeTruthy();
  expect(screen.queryByText('2 awaiting a decision')).toBeNull();
  expect(screen.getByRole('button', { name: 'Open Backups' })).toBeTruthy();
  await fireEvent.press(screen.getByRole('button', { name: 'Previous Space' }));
  await fireEvent.press(screen.getByRole('button', { name: 'Previous Space' }));
  expect(screen.getByText('Overview')).toBeTruthy();
  expect(screen.getByText('This Space has no panels.')).toBeTruthy();
  expect(spaces).toHaveBeenCalledTimes(1);
});

it('says so when the box has no Spaces, without sample ones', async () => {
  const spaces = jest.fn().mockResolvedValue({ version: 1, active_space_id: '', spaces: [] });
  jest.mocked(useSignedIn).mockReturnValue({ api: { spaces } } as unknown as ReturnType<typeof useSignedIn>);
  await render(<SpacesScreen />);
  expect(await screen.findByText(/no Spaces yet/)).toBeTruthy();
});

it('opens the Space a pinned home-screen icon names, not the active one', async () => {
  mockSpace = 'tools';
  try {
    const spaces = jest.fn().mockResolvedValue(doc);
    jest.mocked(useSignedIn).mockReturnValue({ api: { spaces } } as unknown as ReturnType<typeof useSignedIn>);
    await render(<SpacesScreen />);
    expect(await screen.findByText('Tools')).toBeTruthy();
    expect(screen.queryByText('Daily')).toBeNull();
  } finally {
    mockSpace = undefined;
  }
});

it('shows a connection error and retries the same hub without sample Spaces', async () => {
  const spaces = jest.fn().mockRejectedValueOnce(new Error('offline')).mockResolvedValue(doc);
  jest.mocked(useSignedIn).mockReturnValue({ api: { spaces } } as unknown as ReturnType<typeof useSignedIn>);
  await render(<SpacesScreen />);
  expect(await screen.findByText(/Could not read your Spaces/)).toBeTruthy();
  expect(screen.queryByText('Daily')).toBeNull();
  await fireEvent.press(screen.getByRole('button', { name: 'Try again' }));
  expect(await screen.findByText('Daily')).toBeTruthy();
});
