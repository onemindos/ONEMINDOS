// SPDX-License-Identifier: Apache-2.0
import { NavigationContainer } from '@react-navigation/native';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { Text } from 'react-native';
import type { OneMindApi } from '../api/client';
import { ApiError } from '../api/types';
import { SyncScreen } from '../screens/SyncScreen';
import { nodeDb } from '../test/nodeSqlite';
import { SyncBanner } from './SyncBanner';
import { SyncProvider, useSync } from './SyncProvider';
import { SYNC_MIGRATIONS } from './store';

const mockHub: { value: Record<string, unknown> } = { value: {} };
let mockApi: Partial<OneMindApi>;
jest.mock('../session', () => ({ useSignedIn: () => ({ api: mockApi, connection: { mode: 'live' } }) }));
jest.mock('../data', () => ({ useHubData: () => mockHub.value }));

const box = new Map<string, Record<string, unknown>>();
let up = true;
const net = () => { if (!up) throw new ApiError(0, 'network', 'unreachable'); };
const r = (id: string, over = {}) => ({ id, kind: 'note', title: id, body: '', tags: [], author: 'me', version: 1, deleted: false, created_at: 't', updated_at: 't', ...over });

beforeEach(() => {
  box.clear();
  box.set('n1', r('n1', { title: 'From the box' }));
  up = true;
  mockHub.value = { builtinApps: [{ id: 'notes', name: 'Notes', state: 'records', kinds: ['note'] }], fetchedAt: 1, error: undefined, live: 'off' };
  mockApi = {
    builtinRecords: jest.fn(async () => { net(); return { records: [...box.values()] as never, next: undefined }; }),
    builtinRecord: jest.fn(async (_a: string, id: string) => { net(); return box.get(id) as never; }),
    createBuiltinRecord: jest.fn(async (_a: string, body: object) => { net(); const n = r(`b${box.size}`, body); box.set(n.id, n); return n as never; }),
    updateBuiltinRecord: jest.fn(async (_a: string, id: string, body: { version: number }) => {
      net();
      const cur = box.get(id)!;
      if (cur.version !== body.version) throw new ApiError(409, 'stale_precondition', 'moved');
      const n = { ...cur, ...body, version: body.version + 1 };
      box.set(id, n);
      return n as never;
    }),
  };
});

function Probe() {
  const s = useSync();
  return <Text testID="probe" onPress={() => void s.create('notes', { kind: 'note', title: 'Typed offline' })}>{`${s.ready}|${s.online}|${s.waiting}|${s.counts.notes ?? 0}`}</Text>;
}

// What openLocalDb does: a private database with the migrations applied.
const open = async (_id: string, migrations: typeof SYNC_MIGRATIONS) => {
  const db = nodeDb();
  for (const m of migrations) await m(db as never);
  return db;
};
const tree = (children: React.ReactNode) => (
  <NavigationContainer><SyncProvider open={open}>{children}</SyncProvider></NavigationContainer>
);
const mount = (children: React.ReactNode) => render(tree(children));

it('pulls on open into the local store and shows the saved copy', async () => {
  await mount(<><Probe /><SyncScreen /></>);
  await waitFor(() => expect(screen.getByTestId('probe').props.children).toBe('true|true|0|1'));
  expect(screen.getByText(/1 record · last synced/)).toBeTruthy();
  expect(screen.queryByTestId('sync-banner')).toBeNull();
});

it('says offline, keeps a typed change, and sends it when the box answers again', async () => {
  const ui = <><SyncBanner /><Probe /></>;
  const view = await mount(ui);
  await waitFor(() => expect(screen.getByTestId('probe').props.children).toBe('true|true|0|1'));
  up = false;
  await fireEvent.press(screen.getByTestId('probe'));
  await waitFor(() => expect(screen.getByTestId('probe').props.children).toBe('true|false|1|2'));
  expect(screen.getByTestId('sync-banner').props.accessibilityLabel).toMatch(/Offline\. 1 change is saved on this phone/);
  expect(box.size).toBe(1);

  // The hub refresh fails, then succeeds: the box is reachable again and the queue replays.
  mockHub.value = { ...mockHub.value, fetchedAt: 2, error: new ApiError(0, 'network', 'down') };
  await view.rerender(tree(ui));
  up = true;
  mockHub.value = { ...mockHub.value, fetchedAt: 3, error: undefined };
  await view.rerender(tree(ui));
  await waitFor(() => expect(box.size).toBe(2));
  await waitFor(() => expect(screen.getByTestId('probe').props.children).toBe('true|true|0|2'));
  expect(screen.queryByTestId('sync-banner')).toBeNull();
});

it('shows a conflict with both versions and lets the person pick', async () => {
  const stale = jest.fn(async () => { throw new ApiError(409, 'stale_precondition', 'moved'); });
  function Edit() { const s = useSync(); return <Text testID="edit" onPress={() => void s.update('notes', 'n1', { kind: 'note', title: 'My edit' })}>edit</Text>; }
  await mount(<><SyncBanner /><Edit /><SyncScreen /></>);
  await waitFor(() => expect(screen.getByText(/1 record/)).toBeTruthy());
  mockApi.updateBuiltinRecord = stale as never;
  box.set('n1', r('n1', { title: 'Changed on the box', version: 2 }));
  await fireEvent.press(screen.getByTestId('edit'));
  expect(await screen.findByText('Needs your decision')).toBeTruthy();
  expect(screen.getByText('My edit')).toBeTruthy();
  expect(screen.getByText('Changed on the box')).toBeTruthy();
  expect(screen.getAllByTestId('sync-banner')[0]!.props.accessibilityLabel).toMatch(/1 change needs your decision/);
  mockApi.updateBuiltinRecord = jest.fn(async (_a: string, id: string, body: { version: number }) => { const n = { ...box.get(id)!, ...body, version: body.version + 1 }; box.set(id, n); return n as never; }) as never;
  await fireEvent.press(screen.getByText('Keep mine'));
  await waitFor(() => expect(box.get('n1')?.title).toBe('My edit'));
  await waitFor(() => expect(screen.queryByText('Needs your decision')).toBeNull());
});
