// SPDX-License-Identifier: Apache-2.0
// G3b: Inbox, Needs you and Spaces open from the copy saved on the phone when the box has not answered, read-only and
// labelled. The hub data and the saved store are fakes; nothing here is sample data a real box would not have sent.
import { fireEvent, render, screen } from '@testing-library/react-native';
import type { SpacesDocument } from '@onemind/sdk';
import { makeActions, makeAlerts } from '../api/fixtures';
import { ApiError } from '../api/types';
import { fakeKey } from '../approvalKey/testKey';
import { useHubData } from '../data';
import { ApprovalsScreen } from './ApprovalsScreen';
import { InboxBody as InboxScreen } from './InboxScreen';
import { SpacesScreen } from './SpacesScreen';
import { YouScreen } from './YouScreen';

jest.mock('@react-navigation/native', () => ({
  ...jest.requireActual('@react-navigation/native'),
  useNavigation: () => ({ navigate: jest.fn() }),
  useRoute: () => ({ params: undefined }),
  useFocusEffect: (callback: () => void) => jest.requireActual('react').useEffect(callback, [callback]),
}));
const mockHub = jest.fn();
jest.mock('../data', () => ({ useHubData: () => mockHub(), useNow: () => Date.now() }));
const mockApi: Record<string, unknown> = {};
jest.mock('../session', () => {
  const { Features, OP } = jest.requireActual('../api/client');
  const features = new Features(new Set([OP.notifications, OP.approveOptions]), 'openapi');
  return { useSession: () => ({ boxes: [] }), useSignedIn: () => ({
    api: mockApi, features, canDecide: 'yes', canRequest: 'yes',
    principal: { id: 'owner', kind: 'person', role: 'owner' },
    me: { principal: { id: 'owner', kind: 'person', role: 'owner' }, passkeys: 1 }, markForbidden: jest.fn(),
    connection: { mode: 'live', hubUrl: 'https://hub.test' },
  }) };
});
const mockSnapshots: Record<string, { value: unknown; savedAt: number }> = {};
const mockSave = jest.fn(async () => undefined);
jest.mock('../sync/SyncProvider', () => ({
  ...jest.requireActual('../sync/SyncProvider'),
  useSyncOptional: () => mockSyncState.current,
}));
const mockSyncState: { current: unknown } = { current: undefined };

const down = new ApiError(0, 'network', 'down');
const savedAt = Date.now() - 5 * 60_000;
const base = { loading: false, refreshing: false, reload: async () => undefined, hubOffsetMs: 0, live: 'off', pendingCount: 0, unreadCount: 0 };
const coldOffline = { ...base, error: down, fetchedAt: undefined };

beforeEach(() => {
  Object.keys(mockSnapshots).forEach((k) => delete mockSnapshots[k]);
  Object.keys(mockApi).forEach((k) => delete mockApi[k]);
  mockSave.mockClear();
  mockSyncState.current = { ready: true, online: true, conflicts: [], rejected: [], waiting: 0,
    get saved() { return Object.fromEntries(Object.entries(mockSnapshots).map(([key, copy]) => [key, copy.savedAt])); },
    snapshot: async (k: string) => mockSnapshots[k], saveSnapshot: mockSave };
  mockHub.mockReturnValue(coldOffline);
});

describe('Inbox', () => {
  const ntf = { id: 'n1', topic: 'backup', severity: 'info', title: 'Backup finished', body: 'All good', read_at: null, created_at: new Date(savedAt).toISOString() };
  it('opens from the saved copy with a label, and offers no acknowledge, fix or mark-read', async () => {
    const alert = makeAlerts(savedAt)[0]!;
    mockSnapshots.inbox = { value: { inbox: [ntf], alerts: [alert] }, savedAt };
    await render(<InboxScreen />);
    expect(await screen.findByText(/Saved on this phone 5m ago/)).toBeTruthy();
    expect(screen.getByTestId('ntf-n1')).toBeTruthy();
    expect(screen.getByTestId(`alert-${alert.id}`)).toBeTruthy();
    expect(screen.queryByTestId(`ack-${alert.id}`)).toBeNull();
    expect(screen.queryByTestId(`fix-${alert.id}`)).toBeNull();
    expect(screen.queryByTestId('read-all')).toBeNull();
  });

  it('says nothing about a copy when the box answered, and never shows one without a failure', async () => {
    mockSnapshots.inbox = { value: { inbox: [ntf], alerts: [] }, savedAt };
    mockHub.mockReturnValue({ ...base, inbox: [], alerts: [], fetchedAt: Date.now() });
    await render(<InboxScreen />);
    expect(screen.queryByText(/Saved on this phone/)).toBeNull();
    expect(screen.queryByTestId('ntf-n1')).toBeNull();
  });

  it('shows no copy that was never saved: the honest state stays', async () => {
    await render(<InboxScreen />);
    expect(screen.queryByText(/Saved on this phone/)).toBeNull();
    expect(screen.queryByTestId('ntf-n1')).toBeNull();
  });
});

describe('Needs you', () => {
  it('lists the saved waiting request but keeps Approve and Refuse off, and says why', async () => {
    const a = makeActions(Date.now())[0]!;
    mockSnapshots.approvals = { value: [a], savedAt };
    await render(<ApprovalsScreen keyNative={fakeKey().native} />);
    expect(await screen.findByTestId(`pending-${a.id}`)).toBeTruthy();
    expect(screen.getByText(/Saved on this phone 5m ago/)).toBeTruthy();
    expect(screen.getByText(/Approve and Refuse stay off until it answers/)).toBeTruthy();
    await fireEvent.press(screen.getByTestId(`details-${a.id}`));
    expect(screen.getByTestId(`approve-${a.id}`).props.accessibilityState.disabled).toBe(true);
    expect(screen.getByTestId(`deny-${a.id}`).props.accessibilityState.disabled).toBe(true);
  });

  it('shows the plain "cannot read" notice, not a copy, when the box never offered requests', async () => {
    mockHub.mockReturnValue({ ...base, actions: undefined, error: undefined, fetchedAt: Date.now() });
    mockSnapshots.approvals = { value: makeActions(Date.now()), savedAt };
    await render(<ApprovalsScreen keyNative={fakeKey().native} />);
    expect(screen.queryByText(/Saved on this phone/)).toBeNull();
    expect(screen.getByText('This account cannot read approval requests.')).toBeTruthy();
  });
});

describe('Spaces', () => {
  const sp = { kind: 'panels', place_id: null, split: 0.6, wallpaper: 'default' } as const;
  const doc: SpacesDocument = { version: 1, active_space_id: 'daily', classic_desktop: false, spaces: [{ ...sp, id: 'daily', name: 'Daily', layout: 'one', slots: [{ tabs: ['backups'], active_tab: 0 }] }] };

  it('keeps each good read on the phone', async () => {
    mockApi.spaces = jest.fn().mockResolvedValue(doc);
    await render(<SpacesScreen />);
    expect(await screen.findByText('Daily')).toBeTruthy();
    expect(mockSave).toHaveBeenCalledWith('spaces', doc);
    expect(screen.queryByText(/Saved on this phone/)).toBeNull();
  });

  it('shows the saved Spaces, labelled, when the box cannot be reached', async () => {
    mockApi.spaces = jest.fn().mockRejectedValue(down);
    mockSnapshots.spaces = { value: doc, savedAt };
    await render(<SpacesScreen />);
    expect(await screen.findByText(/Saved on this phone 5m ago/)).toBeTruthy();
    expect(screen.getByText('Daily')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Open Backups' })).toBeTruthy();
    expect(mockSave).not.toHaveBeenCalled();
  });

  it('offers the saved Spaces destination in Me while offline without negotiated Spaces', async () => {
    mockSnapshots.spaces = { value: doc, savedAt };
    await render(<YouScreen />);
    expect(screen.getByTestId('you-Spaces')).toHaveTextContent(/Read the copy saved on this phone/);
  });

  it('keeps the old error and retry when nothing was ever saved', async () => {
    mockApi.spaces = jest.fn().mockRejectedValue(down);
    await render(<SpacesScreen />);
    expect(await screen.findByText('Could not read your Spaces from the box.')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Try again' })).toBeTruthy();
  });
});
