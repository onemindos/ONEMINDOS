// SPDX-License-Identifier: Apache-2.0
import type { SpacesDocument } from '@onemind/sdk';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { ApiError } from '../api/types';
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

describe('editing', () => {
  const etagged = (over: Record<string, unknown> = {}) => {
    const saveSpaces = jest.fn(async (d: SpacesDocument, _etag: string) => ({ doc: d, etag: '"2-abc"' }));
    const api = { spaces: jest.fn(), spacesRead: jest.fn().mockResolvedValue({ doc, etag: '"1-abc"' }), saveSpaces, ...over };
    jest.mocked(useSignedIn).mockReturnValue({ api } as unknown as ReturnType<typeof useSignedIn>);
    return saveSpaces;
  };

  it('has no edit button when the box cannot save, so the Spaces stay read only', async () => {
    jest.mocked(useSignedIn).mockReturnValue({ api: { spaces: jest.fn().mockResolvedValue(doc) } } as unknown as ReturnType<typeof useSignedIn>);
    await render(<SpacesScreen />);
    await screen.findByText('Daily');
    expect(screen.queryByRole('button', { name: 'Edit panels' })).toBeNull();
  });

  it('long-presses a panel, resizes and reorders it, and saves with the ETag it read', async () => {
    const save = etagged();
    await render(<SpacesScreen />);
    await screen.findByText('Daily');
    await fireEvent(screen.getByTestId('panel-approvals'), 'longPress');
    expect(screen.getByTestId('space-editor')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
    // The second panel can only be 1x1; the first can widen. Move it up first, then widen it.
    expect(screen.queryByRole('button', { name: 'Size 2×1 for unsupported panel' })).toBeNull();
    await fireEvent.press(screen.getByRole('button', { name: 'Move unsupported panel earlier' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Size 2×1 for unsupported panel' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(1));
    const [sent, etag] = save.mock.calls[0]!;
    expect(etag).toBe('"1-abc"');
    const daily = sent.spaces.find(sp => sp.id === 'daily')!;
    expect(daily.layout).toBe('main-side');
    expect(daily.slots.map(sl => sl.tabs[sl.active_tab])).toEqual(['unsupported-panel', 'approvals']);
    expect(sent.spaces.find(sp => sp.id === 'tools')).toEqual(doc.spaces[2]); // other Spaces untouched
    expect(await screen.findByRole('button', { name: 'Edit panels' })).toBeTruthy();
  });

  it('adds a panel, removes one and applies a kit only after confirmation', async () => {
    const save = etagged();
    await render(<SpacesScreen />);
    await screen.findByText('Daily');
    await fireEvent.press(screen.getByRole('button', { name: 'Edit panels' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Remove unsupported panel' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Add panel' }));
    await fireEvent.press(screen.getByRole('button', { name: /^Add Inbox/ }));
    await fireEvent.press(screen.getByRole('button', { name: 'Apply a kit' }));
    await fireEvent.press(screen.getByRole('button', { name: /^Daily check/ }));
    // Asked first: choosing a kit changes nothing until it is confirmed.
    expect(screen.getByText('Replace the panels in Daily with the Daily check kit?')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Keep my panels' }));
    expect(screen.getByRole('button', { name: 'Remove Inbox' })).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Apply a kit' }));
    await fireEvent.press(screen.getByRole('button', { name: /^Daily check/ }));
    await fireEvent.press(screen.getByRole('button', { name: 'Replace with Daily check' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(save).toHaveBeenCalled());
    const daily = save.mock.calls[0]![0].spaces.find(sp => sp.id === 'daily')!;
    expect(daily.layout).toBe('grid');
    expect(daily.slots.map(sl => sl.tabs[0])).toEqual(['approvals', 'inbox', 'health', 'apps']);
  });

  it('cancel leaves the box untouched', async () => {
    const save = etagged();
    await render(<SpacesScreen />);
    await screen.findByText('Daily');
    await fireEvent.press(screen.getByRole('button', { name: 'Edit panels' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Remove Approvals' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Cancel' }));
    expect(save).not.toHaveBeenCalled();
    expect(screen.getByText('2 awaiting a decision')).toBeTruthy();
  });

  it('on a stale version keeps the edit, says so, and reloads on request', async () => {
    const save = etagged({ saveSpaces: jest.fn().mockRejectedValue(new ApiError(412, 'stale_precondition', 'moved')) });
    await render(<SpacesScreen />);
    await screen.findByText('Daily');
    await fireEvent.press(screen.getByRole('button', { name: 'Edit panels' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Remove Approvals' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));
    expect(await screen.findByText(/changed on another device/)).toBeTruthy();
    expect(screen.getByTestId('space-editor')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Reload from the box' }));
    expect(await screen.findByText('Daily')).toBeTruthy();
    expect(screen.queryByTestId('space-editor')).toBeNull();
    void save;
  });
});

describe('live panel cards', () => {
  it('reads backups from the box and shows an honest empty state', async () => {
    const backupStatus = jest.fn().mockResolvedValue({ health: 'not_configured' });
    const spaces = jest.fn().mockResolvedValue(doc);
    jest.mocked(useSignedIn).mockReturnValue({ api: { spaces, backupStatus } } as unknown as ReturnType<typeof useSignedIn>);
    await render(<SpacesScreen />);
    await screen.findByText('Daily');
    await fireEvent.press(screen.getByRole('button', { name: 'Next Space' }));
    expect(await screen.findByText('Not set up')).toBeTruthy();
    expect(backupStatus).toHaveBeenCalledTimes(1);
  });
});
