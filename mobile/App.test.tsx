// SPDX-License-Identifier: Apache-2.0
// Smoke test of the whole shell: Connect → sign in with a token → tabs → Me → Inbox. The gateway is the
// in-memory fake (src/test/mockHub.ts) handed in for the test; the app itself has no demo to open.
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react-native';
import * as Notifications from 'expo-notifications';
import { Linking } from 'react-native';
import App, { AppRoot } from './App';
import { Features, OP, type BuiltinApp, type BuiltinRecord } from './src/api/client';
import { makeActions, makeInbox } from './src/api/fixtures';
import { ApiError } from './src/api/types';
import { resetDiscBus } from './src/disc/discBus';
import { forgetBox, listBoxes } from './src/boxes/boxes';
import type { Connection } from './src/storage';
import { v0Api } from './src/test/fakes';
import { mockApi } from './src/test/mockHub';

// eslint-disable-next-line @typescript-eslint/no-require-imports
jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);
// Signed in as a person to a hub, the app also watches for files shared into it: nothing is shared here.
jest.mock('expo-sharing', () => ({ getSharedPayloads: () => [], getResolvedSharedPayloadsAsync: async () => [], clearSharedPayloads: jest.fn() }));

const deps = (save = jest.fn(async (_c: Connection) => undefined)) => ({ load: async () => null, save, clear: async () => undefined, makeApi: mockApi });

describe('app shell', () => {
  afterEach(() => jest.restoreAllMocks());
  // Boxes the phone remembers outlive a test (the secure store fake is shared by the file): start each one with none.
  beforeEach(async () => {
    for (const b of await listBoxes()) await forgetBox(b.hubUrl);
  });

  it('opens Atlas Home first even on a box with Spaces, and keeps Spaces reachable from Me', async () => {
    const box: Connection = { mode: 'live', hubUrl: 'https://hub.example', token: 'owner-demo' };
    const spaces = jest.fn(async () => ({ version: 1 as const, active_space_id: '', classic_desktop: false, spaces: [] }));
    const api = Object.assign(mockApi(box), { spaces });
    await render(<AppRoot deps={{ ...deps(), load: async () => box, makeApi: () => api }} />);
    expect(await screen.findByTestId('home')).toBeTruthy();
    expect(spaces).not.toHaveBeenCalled();
    await fireEvent.press(screen.getByTestId('tab-me'));
    await fireEvent.press(await screen.findByTestId('you-Spaces'));
    expect(await screen.findByText(/no Spaces yet/)).toBeTruthy();
    expect(spaces).toHaveBeenCalled();
  });

  it('opens the Space named by an existing pinned shortcut', async () => {
    const box: Connection = { mode: 'live', hubUrl: 'https://hub.example', token: 'owner-demo' };
    const space = { kind: 'panels' as const, place_id: null, split: 0.6, wallpaper: 'default', layout: 'one' as const, slots: [] };
    const spaces = async () => ({
      version: 1, active_space_id: 'daily', classic_desktop: false,
      spaces: [{ ...space, id: 'daily', name: 'Daily' }, { ...space, id: 'tools', name: 'Tools' }],
    });
    const api = Object.assign(mockApi(box), { spaces });
    const initialURL = jest.spyOn(Linking, 'getInitialURL').mockResolvedValue('onemind://spaces?space=tools');
    try {
      await render(<AppRoot deps={{ ...deps(), load: async () => box, makeApi: () => api }} />);
      expect(await screen.findByRole('header', { name: 'Tools' })).toBeTruthy();
      expect(screen.queryByRole('header', { name: 'Daily' })).toBeNull();
    } finally {
      initialURL.mockResolvedValue(null);
    }
  });

  it('starts at Connect with pairing first, signs in with a token, then reaches the Inbox and Activity from Me', async () => {
    await render(<AppRoot deps={deps()} />);
    expect(await screen.findByTestId('brand-mark')).toBeTruthy();
    expect(screen.getByTestId('scan-join')).toBeTruthy();
    // #1726: the default https://onemind.local cannot hold a passkey, so the screen says why instead of a dead button.
    expect(screen.getByTestId('passkey-unavailable')).toBeTruthy();
    expect(screen.queryByTestId('passkey-sign-in')).toBeNull();
    expect(screen.queryByTestId('token')).toBeNull();
    await fireEvent.changeText(screen.getByTestId('hub-url'), 'https://hub.example');
    expect(screen.getByTestId('passkey-sign-in')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('use-token'));
    await fireEvent.changeText(screen.getByTestId('token'), 'owner-demo');
    await fireEvent.press(screen.getByTestId('connect'));
    expect(await screen.findByText('Home OneMind')).toBeTruthy();
    await fireEvent.press(await screen.findByTestId('review-first'));
    expect(await screen.findByTestId('pending-act-0001')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('avatar'));
    for (const id of ['Settings', 'Nodes', 'Tips', 'DeviceInfo', 'PhotoBackup']) {
      expect(await screen.findByTestId(`you-${id}`)).toBeTruthy();
    }
    await fireEvent.press(screen.getByTestId('you-Inbox'));
    await fireEvent.press(await screen.findByTestId('inbox-seg-alerts'));
    expect(await screen.findByTestId('ntf-ntf_demo_01')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('tab-me'));
    await fireEvent.press(await screen.findByTestId('you-Activity'));
    expect(await screen.findByTestId('activity-act-0001')).toBeTruthy();
  });

  it('Connect offers no demo: only your own hub', async () => {
    await render(<App />);
    expect(await screen.findByTestId('pair-card')).toBeTruthy();
    expect(screen.queryByText(/demo/i)).toBeNull();
    expect(screen.queryByTestId('demo-owner-demo')).toBeNull();
    expect(screen.queryByTestId('demo-adult-demo')).toBeNull();
    expect(screen.queryByTestId('demo-agent-demo')).toBeNull();
  });

  it('keeps the Connect form inside the native navigation insets', async () => {
    await render(<AppRoot deps={deps()} />);
    const safeArea = await screen.findByTestId('connect-safe-area');
    expect(safeArea).toHaveProp('edges', { top: 'off', right: 'additive', bottom: 'additive', left: 'additive' });
    await fireEvent.press(within(safeArea).getByTestId('use-token'));
    expect(within(safeArea).getByTestId('token')).toBeTruthy();
    expect(within(safeArea).getByTestId('connect')).toBeTruthy();
  });

  it('keeps Add another box inside the same native navigation insets', async () => {
    const box: Connection = { mode: 'live', hubUrl: 'https://hub.example', token: 'owner-demo' };
    await render(<AppRoot deps={{ ...deps(), load: async () => box }} />);
    await fireEvent.press(await screen.findByTestId('box-button'));
    await fireEvent.press(await screen.findByTestId('add-box'));
    const safeArea = await screen.findByTestId('connect-safe-area');
    expect(within(safeArea).getByText('Add another box')).toBeTruthy();
    expect(within(safeArea).getByTestId('cancel-add-box')).toBeTruthy();
  });

  it('the onemind://demo link connects nothing, at start or while open', async () => {
    const listeners: ((e: { url: string }) => void)[] = [];
    jest.spyOn(Linking, 'getInitialURL').mockResolvedValue('onemind://demo?as=owner');
    jest.spyOn(Linking, 'addEventListener').mockImplementation((_type, fn) => {
      listeners.push(fn as (e: { url: string }) => void);
      return { remove: jest.fn() } as unknown as ReturnType<typeof Linking.addEventListener>;
    });
    const save = jest.fn(async (_c: Connection) => undefined);
    // Even with a gateway that would accept the demo tokens, nothing signs in.
    await render(<AppRoot deps={deps(save)} />);
    expect(await screen.findByTestId('pair-card')).toBeTruthy();
    await act(async () => {
      for (const fn of listeners) fn({ url: 'onemind://demo?as=adult' });
      await new Promise((r) => setTimeout(r, 50));
    });
    expect(save).not.toHaveBeenCalled();
    expect(screen.queryByText('Home OneMind')).toBeNull();
    expect(screen.getByTestId('pair-card')).toBeTruthy();
  });
});

describe('built-in apps', () => {
  const box: Connection = { mode: 'live', hubUrl: 'https://hub.example', token: 'test' };
  const app = (id: string, name: string, state: BuiltinApp['state']): BuiltinApp => ({
    id, name, state, color: '#12ab34', icon: 'circle', route: `/apps/${id}`, description: null, panels: [],
    mcp_tools: [], cli_group: id, nats_subjects: [], kinds: [], roles: ['owner'], moments: [],
  });

  it('opens a record from the live registry and keeps Market apps visible', async () => {
    const record: BuiltinRecord = {
      id: 'record1', kind: 'note', title: 'Field notes', body: 'The box sent this record.', tags: ['field'],
      place_id: null, node_id: null, author: 'owner', shared_roles: [], version: 1, deleted: false,
      created_at: '2026-12-01T12:00:00Z', updated_at: '2026-12-01T12:00:00Z',
    };
    const builtinRecords = jest.fn(async (_appId: string, cursor?: string) => cursor
      ? { records: [record] } : { records: [{ ...record, id: 'earlier', title: 'Earlier note' }], next: 'after-one' });
    const builtinRecord = jest.fn(async () => record);
    const api = v0Api({
      features: async () => new Features([OP.builtinApps], 'openapi'),
      builtinApps: async () => [app('notes', 'Notes', 'records')],
      builtinRecords, builtinRecord,
    });
    await render(<AppRoot deps={{ ...deps(), load: async () => box, makeApi: () => api }} />);
    await screen.findByTestId('home');
    await fireEvent.press(screen.getByText('Apps'));
    expect(await screen.findByTestId('app-uptime-kuma')).toBeTruthy();
    await fireEvent.press(await screen.findByRole('button', { name: 'Notes' }));
    expect(await screen.findByText('Earlier note')).toBeTruthy();
    await fireEvent.press(screen.getByText('Next page'));
    await fireEvent.press(await screen.findByRole('button', { name: 'Field notes' }));
    expect(await screen.findByText('The box sent this record.')).toBeTruthy();
    expect(builtinRecords).toHaveBeenCalledWith('notes', 'after-one');
    expect(builtinRecord).toHaveBeenCalledWith('notes', 'record1');
  });

  it('has the Atlas bottom tabs, a waiting count on Approvals and the OneMind disc in the top bar', async () => {
    await render(<AppRoot deps={deps()} />);
    await fireEvent.changeText(screen.getByTestId('hub-url'), 'https://hub.example');
    await fireEvent.press(screen.getByTestId('use-token'));
    await fireEvent.changeText(screen.getByTestId('token'), 'owner-demo');
    await fireEvent.press(screen.getByTestId('connect'));
    await screen.findByText('Home OneMind');
    for (const name of ['Home', 'Map', 'Approvals', 'Apps', 'Me']) expect(screen.getAllByRole('button', { name: new RegExp(`^${name}`) }).length).toBeGreaterThan(0);
    expect(await screen.findByLabelText('Approvals, 1 waiting')).toBeTruthy();
    expect(screen.queryByTestId('tab-inbox')).toBeNull();
    expect(screen.queryByTestId('tab-spaces')).toBeNull();
    for (const tab of ['tab-map', 'tab-approvals', 'tab-apps', 'tab-me', 'tab-home']) {
      await fireEvent.press(screen.getByTestId(tab));
      expect(await screen.findByTestId('box-button')).toBeTruthy();
      expect(screen.getByTestId('path-dot')).toBeTruthy();
      expect(screen.getByTestId('avatar')).toBeTruthy();
      expect(screen.getByTestId('tab-needs-you')).toBeTruthy();
    }
    // The disc opens the OneMind sheet; closing it leaves the bar as it was.
    await fireEvent.press(screen.getByTestId('tab-ask'));
    expect(await screen.findByTestId('onemind-sheet')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('sheet-close'));
    // From any tab, the Needs you sheet lists what is waiting and a row opens its review.
    await fireEvent.press(screen.getByTestId('tab-needs-you'));
    expect(await screen.findByTestId('needs-you-sheet')).toBeTruthy();
    await fireEvent.press(await screen.findByTestId('needs-you-act-0001'));
    expect(await screen.findByTestId('pending-act-0001')).toBeTruthy();
  });

  it('displays the unavailable state without making up records', async () => {
    const builtinRecords = jest.fn();
    const api = v0Api({
      features: async () => new Features([OP.builtinApps], 'openapi'),
      builtinApps: async () => [app('cameras', 'Cameras', 'unavailable')],
      builtinRecords,
    });
    await render(<AppRoot deps={{ ...deps(), load: async () => box, makeApi: () => api }} />);
    await screen.findByTestId('home');
    await fireEvent.press(screen.getByText('Apps'));
    await fireEvent.press(await screen.findByRole('button', { name: 'Cameras' }));
    expect(await screen.findByText('This app is unavailable on this box.')).toBeTruthy();
    expect(builtinRecords).not.toHaveBeenCalled();
  });
});

describe('approval notifications open the named card', () => {
  const target = 'act-notification-target';
  const earlier = 'act-other-request';
  const connection: Connection = { mode: 'live', hubUrl: 'https://hub.example', token: 'owner-demo' };
  const lastResponse = jest.mocked(Notifications.getLastNotificationResponseAsync);
  const clearResponse = jest.mocked(Notifications.clearLastNotificationResponse);
  const asOwner = (targetState: 'awaiting_approval' | 'succeeded' = 'awaiting_approval') => {
    const now = Date.now();
    const a = { ...makeActions(now)[0]!, expires_at: new Date(now + 60_000).toISOString() };
    const actions = [
      { ...a, id: earlier, updated_at: new Date(now).toISOString() },
      { ...a, id: target, state: targetState, updated_at: new Date(now - 1_000).toISOString() },
    ];
    const api = Object.assign(mockApi(connection), {
      actions: async () => actions,
      notification: jest.fn(async () => ({ ...makeInbox(now, 'owner')[0]!, action_id: target })),
      approve: jest.fn(),
      deny: jest.fn(),
    });
    return { api, session: { ...deps(), load: async () => connection, makeApi: () => api } };
  };

  async function expectTarget() {
    expect(await screen.findByTestId(`deny-${target}`)).toBeTruthy();
    expect(screen.getByTestId(`expand-${earlier}`)).toBeTruthy();
    expect(screen.queryByTestId(`deny-${earlier}`)).toBeNull();
  }

  afterEach(() => {
    lastResponse.mockResolvedValue(null);
    clearResponse.mockClear();
    jest.restoreAllMocks();
  });

  it('opens the Needs you tab and its notification settings', async () => {
    const { session } = asOwner();
    await render(<AppRoot deps={session} />);
    await fireEvent.press(await screen.findByTestId('tab-needs-you'));
    await fireEvent.press(await screen.findByTestId('needs-you-open'));
    expect(await screen.findByTestId('approvals')).toBeTruthy();
    expect(screen.getByText('Refuse')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Notification settings' }));
    expect(await screen.findByTestId('push')).toBeTruthy();
  });

  it('keeps iOS cold-start Review until the navigator is ready', async () => {
    let releaseLink!: (url: string | null) => void;
    const linking = new Promise<string | null>((resolve) => { releaseLink = resolve; });
    jest.spyOn(Linking, 'getInitialURL').mockReturnValue(linking);
    // React Navigation waits for getInitialURL at most 150 ms of wall-clock time (useLinking.native), then shows
    // the tabs anyway. On a loaded CI runner more than 150 ms can pass before the check below, so the test held
    // only on fast machines. Hold that fallback until the link is released: the navigator then stays not ready
    // for exactly as long as this test says, however slow the runner.
    const heldFallbacks: Array<() => void> = [];
    let linkReleased = false;
    const realSetTimeout = globalThis.setTimeout;
    jest.spyOn(globalThis, 'setTimeout').mockImplementation(((fn: (...a: unknown[]) => void, ms?: number, ...args: unknown[]) => {
      if (ms === 150 && !linkReleased) {
        heldFallbacks.push(() => fn(...args));
        return 0 as unknown as ReturnType<typeof setTimeout>;
      }
      return realSetTimeout(fn, ms, ...args);
    }) as unknown as typeof setTimeout);
    lastResponse.mockResolvedValue({
      actionIdentifier: 'review',
      notification: { request: { identifier: 'ntf-ios-cold', content: { data: { action_id: target } } } },
    } as unknown as Notifications.NotificationResponse);
    clearResponse.mockClear();
    const { api, session } = asOwner();
    await render(<AppRoot deps={session} />);
    await waitFor(() => expect(clearResponse).toHaveBeenCalled());
    expect(screen.queryByTestId('tab-home')).toBeNull();
    await act(async () => {
      linkReleased = true;
      releaseLink(null);
      heldFallbacks.forEach((f) => f());
    });
    await expectTarget();
    expect(api.approve).not.toHaveBeenCalled();
    expect(api.deny).not.toHaveBeenCalled();
  });

  it('turns a newly fetched iOS inbox approval into an actionable local notification', async () => {
    const { api, session } = asOwner();
    const item = { ...makeInbox(Date.now(), 'owner')[0]!, topic: 'approvals', action_id: target, read_at: null };
    const notifications = jest.spyOn(api, 'notifications').mockResolvedValue([]);
    const schedule = jest.mocked(Notifications.scheduleNotificationAsync);
    schedule.mockClear();

    await render(<AppRoot deps={session} />);
    await waitFor(() => expect(notifications).toHaveBeenCalled());
    // Only this phone's two daily brief notifications (on by default, founder 2026-12-02); no approval notice yet.
    // The briefs are scheduled once the navigator is up, a few awaits after the inbox fetch: wait for them rather
    // than for one tick, which a loaded CI runner does not always give them.
    await waitFor(() =>
      expect(schedule.mock.calls.map(([request]) => request.identifier)).toEqual(['onemind-brief-morning', 'onemind-brief-evening']));
    schedule.mockClear();

    notifications.mockResolvedValue([item]);
    await fireEvent.press(screen.getByTestId('tab-me'));
    await fireEvent.press(await screen.findByTestId('you-Inbox'));
    await fireEvent.press(await screen.findByTestId('inbox-seg-alerts'));
    await act(async () => screen.getByTestId('inbox').props.refreshControl.props.onRefresh());
    await waitFor(() => expect(schedule).toHaveBeenCalledWith({
      identifier: `ntf:${item.id}`,
      content: {
        title: item.title, body: item.body,
        categoryIdentifier: 'approval',
        data: { route: 'approvals', action_id: target },
      },
      trigger: null,
    }));
    expect(api.approve).not.toHaveBeenCalled();
    expect(api.deny).not.toHaveBeenCalled();
  });

  it('opens the requested card from an Android foreground Review and reopens it from another segment', async () => {
    const listeners: ((event: { url: string }) => void)[] = [];
    jest.spyOn(Linking, 'addEventListener').mockImplementation((_type, fn) => {
      listeners.push(fn as (event: { url: string }) => void);
      return { remove: jest.fn() } as unknown as ReturnType<typeof Linking.addEventListener>;
    });
    const { api, session } = asOwner();
    await render(<AppRoot deps={session} />);
    await screen.findByTestId('tab-home');
    const tap = () => act(async () => {
      for (const fn of listeners) fn({ url: `onemind://approvals?review=${target}` });
    });
    await tap();
    await expectTarget();
    await fireEvent.press(screen.getByTestId('segment-Decided'));
    expect(screen.queryByTestId(`deny-${target}`)).toBeNull();
    await tap();
    await expectTarget();
    expect(api.notification).not.toHaveBeenCalled();
    expect(api.approve).not.toHaveBeenCalled();
    expect(api.deny).not.toHaveBeenCalled();
  });

  it('resolves the link used by Android closed-app taps and Review', async () => {
    jest.spyOn(Linking, 'getInitialURL').mockResolvedValue('onemind://approvals?review_notification=ntf-android-cold');
    const { api, session } = asOwner();
    await render(<AppRoot deps={session} />);
    await expectTarget();
    expect(api.notification).toHaveBeenCalledWith('ntf-android-cold');
    expect(api.approve).not.toHaveBeenCalled();
    expect(api.deny).not.toHaveBeenCalled();
  });
  it('resolves an opaque notification tap through the hub without changing the request', async () => {
    lastResponse.mockResolvedValue({
      actionIdentifier: 'default',
      notification: { request: { identifier: 'ntf-opaque', content: { data: { opaque_id: 'ntf-opaque' } } } },
    } as unknown as Notifications.NotificationResponse);
    const { api, session } = asOwner();
    await render(<AppRoot deps={session} />);
    await expectTarget();
    expect(api.notification).toHaveBeenCalledWith('ntf-opaque');
    expect(api.approve).not.toHaveBeenCalled();
    expect(api.deny).not.toHaveBeenCalled();
  });
  it('keeps a non-approval ping in the Inbox even when it has an action ID', async () => {
    jest.spyOn(Linking, 'getInitialURL').mockResolvedValue('onemind://approvals?review_notification=ntf-node');
    const { api, session } = asOwner();
    api.notification.mockResolvedValue({ ...makeInbox(Date.now(), 'owner')[1]!, action_id: target });
    await render(<AppRoot deps={session} />);
    expect(await screen.findByTestId('inbox')).toBeTruthy();
    expect(api.notification).toHaveBeenCalledWith('ntf-node');
    expect(screen.queryByTestId(`pending-${target}`)).toBeNull();
  });
  it('shows that a reviewed request has closed and keeps other cards collapsed', async () => {
    jest.spyOn(Linking, 'getInitialURL').mockResolvedValue(`onemind://approvals?review=${target}`);
    const { session } = asOwner('succeeded');
    await render(<AppRoot deps={session} />);
    expect(await screen.findByText('This request is no longer waiting for approval.')).toBeTruthy();
    expect(await screen.findByTestId(`expand-${earlier}`)).toBeTruthy();
    expect(screen.queryByTestId(`deny-${earlier}`)).toBeNull();
  });

});

describe('the OneMind disc in the bar', () => {
  const box: Connection = { mode: 'live', hubUrl: 'https://hub.example', token: 'test' };
  afterEach(async () => { await act(() => resetDiscBus()); });
  const open = async (over: Parameters<typeof v0Api>[0], ops: string[] = []) => {
    const api = v0Api({ features: async () => new Features(ops, 'openapi'), ...over });
    await render(<AppRoot deps={{ ...deps(), load: async () => box, makeApi: () => api }} />);
  };

  it('is Calm when nothing waits, and a tap opens the OneMind sheet', async () => {
    await open({ actions: async () => [] });
    expect(await screen.findByRole('button', { name: 'OneMind. All calm.' })).toBeTruthy();
    await fireEvent.press(screen.getByTestId('tab-ask'));
    expect(await screen.findByTestId('onemind-sheet')).toBeTruthy();
  });

  it('says Decisions are waiting when a request waits, from the real action list', async () => {
    await open({});
    expect(await screen.findByRole('button', { name: 'OneMind. Decisions are waiting in Inbox.' })).toBeTruthy();
  });

  it('says AI is working only for agent work in flight', async () => {
    const now = Date.now();
    const running = { ...makeActions(now)[0]!, id: 'run1', state: 'dispatched' as const, requested_by: { id: 'helper', kind: 'agent' as const } };
    await open({ actions: async () => [running] });
    expect(await screen.findByRole('button', { name: 'OneMind. AI is working on a task.' })).toBeTruthy();
  });

  it('says Stopped while the AI kill switch is on, and a hold opens the state sheet, which cannot resume', async () => {
    await open({ actions: async () => [], killSwitch: async () => ({ on: true, reason: 'maintenance' }) }, [OP.killSwitch]);
    expect(await screen.findByRole('button', { name: 'OneMind. Stopped: AI agents. Resume is in the top bar.' })).toBeTruthy();
    await fireEvent(screen.getByTestId('tab-ask'), 'longPress');
    const sheet = await screen.findByTestId('disc-state-sheet');
    expect(sheet).toBeTruthy();
    expect(screen.getByText('AI agents are stopped.')).toBeTruthy();
    expect(screen.getByText('Reason: maintenance')).toBeTruthy();
    expect(within(sheet).queryByRole('button', { name: /resume/i })).toBeNull();
  });

  it('says Not reachable when the box cannot be reached, and Try again asks the box again', async () => {
    const actions = jest.fn(async () => { throw new ApiError(0, 'network', 'Network request failed'); });
    await open({ actions });
    expect(await screen.findByRole('button', { name: /^OneMind\. Box not reachable/ })).toBeTruthy();
    await fireEvent(screen.getByTestId('tab-ask'), 'longPress');
    expect(await screen.findByTestId('disc-state-sheet')).toBeTruthy();
    expect(screen.getByText('Box not reachable')).toBeTruthy();
    const before = actions.mock.calls.length;
    await fireEvent.press(screen.getByTestId('disc-try-again'));
    await waitFor(() => expect(actions.mock.calls.length).toBeGreaterThan(before));
  });

  it('a hold does nothing while Calm until the talk view is mounted', async () => {
    await open({ actions: async () => [] });
    await screen.findByRole('button', { name: 'OneMind. All calm.' });
    await fireEvent(screen.getByTestId('tab-ask'), 'longPress');
    expect(screen.queryByTestId('disc-state-sheet')).toBeNull();
  });
});
