// SPDX-License-Identifier: Apache-2.0
import { NavigationContainer } from '@react-navigation/native';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { components } from '@onemind/sdk';
import * as Notifications from 'expo-notifications';
import type { ReactElement } from 'react';
import { Platform } from 'react-native';
import { Features, HttpApi, type FetchLike, type TokenSource } from '../api/client';
import { useSignedIn } from '../session';
import { setDeviceScheme } from '../ui/theme';
import { tokens as themeTokens } from '../ui/tokens.generated';
import { CalculatorApp } from './calculator/CalculatorApp';
import { ClockApp } from './clock/ClockApp';

jest.mock('../session', () => ({ useSignedIn: jest.fn() }));
jest.mock('expo-notifications', () => ({
  getPermissionsAsync: jest.fn(),
  requestPermissionsAsync: jest.fn(),
  scheduleNotificationAsync: jest.fn(async () => 'scheduled'),
  cancelScheduledNotificationAsync: jest.fn(),
  setNotificationHandler: jest.fn(),
  setNotificationChannelAsync: jest.fn(async () => null),
  setNotificationCategoryAsync: jest.fn(async () => null),
  AndroidImportance: { HIGH: 4 },
  SchedulableTriggerInputTypes: { DATE: 'date' },
}));

const originalOS = Platform.OS;
const HUB = 'https://hub.example';
const RECORDS = '/v1/builtin-apps/clock/records';
const RECORD_ID = '00000000-0000-4000-8000-000000000011';
const DISABLED_SOUND = 'Saved to the box. This phone could not schedule a sound.';
type ClockRecord = components['schemas']['BuiltinRecord'];
type NewRecord = components['schemas']['RecordInput'];

function json(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } });
}

function permission(granted: boolean, canAskAgain = true) {
  return { granted, canAskAgain, status: (granted ? 'granted' : 'denied') as never, expires: 'never' as const };
}

function mount(screen: ReactElement, fetchFn: FetchLike, tokens?: TokenSource) {
  const api = new HttpApi({ baseUrl: HUB, token: 'fixture-owner', tokens, fetchFn });
  jest.mocked(useSignedIn).mockReturnValue({
    api,
    connection: { mode: 'live', hubUrl: HUB, token: 'fixture-owner' },
    principal: { kind: 'person', role: 'owner', id: 'owner' },
    me: undefined,
    features: Features.none(),
    canDecide: 'yes',
    canRequest: 'yes',
    label: 'Test hub',
    remembered: false,
    disconnect: async () => undefined,
    refreshIdentity: async () => undefined,
    markForbidden: () => undefined,
  });
  return render(<NavigationContainer>{screen}</NavigationContainer>);
}

function clockGateway(create: (row: ClockRecord) => Response | Promise<Response>) {
  const rows: ClockRecord[] = [];
  const fetchFn: FetchLike = async (url, init) => {
    const path = new URL(url).pathname;
    expect(path).toBe(RECORDS);
    expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer fixture-owner');
    if (init?.method === 'GET') return json(rows);
    expect(init?.method).toBe('POST');
    expect(new Headers(init?.headers).get('Idempotency-Key')).toMatch(/^[a-f0-9-]{36}$/);
    const input: NewRecord = JSON.parse(String(init?.body));
    const at = new Date().toISOString();
    const row = { ...input, id: RECORD_ID, author: 'owner', created_at: at, updated_at: at, version: 1 } as ClockRecord;
    const response = await create(row);
    if (response.ok) rows.push(row);
    return response;
  };
  return fetchFn;
}

async function enterClockItem(action: string, title: string, value: string) {
  const timer = action === 'Start timer';
  await fireEvent.press(await screen.findByRole('radio', { name: timer ? 'Timer' : 'Alarm' }));
  await fireEvent.changeText(screen.getByLabelText('Name'), title);
  await fireEvent.changeText(screen.getByLabelText(timer ? 'Minutes' : 'Local date and time'), value);
  await fireEvent.press(screen.getByRole('button', { name: action }));
}

beforeEach(() => {
  jest.clearAllMocks();
  jest.mocked(Notifications.getPermissionsAsync).mockResolvedValue(permission(false));
  jest.mocked(Notifications.requestPermissionsAsync).mockResolvedValue(permission(true));
});

afterEach(() => {
  Platform.OS = originalOS;
  setDeviceScheme('box');
});

it('gets consent and schedules an audible Android timer only after the gateway saves it', async () => {
  Platform.OS = 'android';
  let accept!: (value: Response) => void;
  const response = new Promise<Response>((resolve) => { accept = resolve; });
  const create = jest.fn(async (_row: ClockRecord) => response);
  await mount(<ClockApp />, clockGateway(create));
  expect(Notifications.getPermissionsAsync).not.toHaveBeenCalled();
  const started = Date.now();
  await enterClockItem('Start timer', 'Tea', '3');
  await waitFor(() => expect(create).toHaveBeenCalledTimes(1));
  const row = create.mock.calls[0]![0];
  expect(row).toMatchObject({ title: 'Tea', kind: 'timer' });
  expect(Date.parse(row.body)).toBeGreaterThanOrEqual(started + 180_000);
  expect(Date.parse(row.body)).toBeLessThanOrEqual(Date.now() + 180_000);
  expect(Notifications.getPermissionsAsync).not.toHaveBeenCalled();
  expect(Notifications.scheduleNotificationAsync).not.toHaveBeenCalled();
  await act(async () => accept(json(row, 201)));

  expect(await screen.findByText('Saved and scheduled on this phone.')).toBeTruthy();
  expect(Notifications.requestPermissionsAsync).toHaveBeenCalledTimes(1);
  expect(Notifications.scheduleNotificationAsync).toHaveBeenCalledWith(expect.objectContaining({
    identifier: 'onemind-clock-' + RECORD_ID,
    content: expect.objectContaining({ title: 'Timer finished', body: 'Tea', sound: true, data: { onemind_clock: true } }),
    trigger: { type: Notifications.SchedulableTriggerInputTypes.DATE, date: new Date(row.body), channelId: 'clock' },
  }));

  expect(Notifications.setNotificationChannelAsync).toHaveBeenCalledWith('clock', expect.objectContaining({
    importance: Notifications.AndroidImportance.HIGH, sound: 'default',
  }));
  const [request] = jest.mocked(Notifications.scheduleNotificationAsync).mock.calls[0]!;
  const [handler] = jest.mocked(Notifications.setNotificationHandler).mock.calls[0]!;
  const delivered: Notifications.Notification = {
    date: Date.parse(row.body),
    request: {
      identifier: request.identifier!,
      content: {
        title: request.content.title ?? null,
        subtitle: null,
        body: request.content.body ?? null,
        categoryIdentifier: null,
        threadIdentifier: null,
        sound: 'default',
        data: request.content.data,
      },
      trigger: request.trigger,
    },
  };
  await expect(handler?.handleNotification(delivered)).resolves.toMatchObject({ shouldPlaySound: true });
  await expect(handler?.handleNotification({
    ...delivered,
    request: {
      ...delivered.request,
      identifier: 'box-notification',
      content: { ...delivered.request.content, data: { notification_id: 'ntf_fixture', onemind_clock: true } },
    },
  })).resolves.toMatchObject({ shouldPlaySound: false, shouldShowBanner: false });
});

it.each([true, false])('keeps an alarm without scheduling when notifications are denied (canAskAgain=%s)', async (canAskAgain) => {
  jest.mocked(Notifications.getPermissionsAsync).mockResolvedValue(permission(false, canAskAgain));
  jest.mocked(Notifications.requestPermissionsAsync).mockResolvedValue(permission(false, false));
  const create = jest.fn((row: ClockRecord) => json(row, 201));
  const due = new Date(Date.now() + 180_000).toISOString();
  await mount(<ClockApp />, clockGateway(create));
  await enterClockItem('Set alarm', 'Reminder', due);

  expect(await screen.findByText(DISABLED_SOUND)).toBeTruthy();
  expect(await screen.findByText('Reminder')).toBeTruthy();
  expect(create).toHaveBeenCalledWith(expect.objectContaining({ title: 'Reminder', kind: 'alarm', body: due }));
  expect(Notifications.requestPermissionsAsync).toHaveBeenCalledTimes(canAskAgain ? 1 : 0);
  expect(Notifications.scheduleNotificationAsync).not.toHaveBeenCalled();
});

it('does not ask for consent or schedule while the gateway rejects a save', async () => {
  await mount(<ClockApp />, clockGateway(() => json({ error: 'permission_denied', message: 'Clock save refused' }, 403)));
  await enterClockItem('Start timer', 'Tea', '3');
  expect(await screen.findByText(/Clock save refused/)).toBeTruthy();
  expect(Notifications.getPermissionsAsync).not.toHaveBeenCalled();
  expect(Notifications.requestPermissionsAsync).not.toHaveBeenCalled();
  expect(Notifications.scheduleNotificationAsync).not.toHaveBeenCalled();
});

it.each(['light', 'dark'] as const)('presents an editable expression field in the %s theme', async (scheme) => {
  setDeviceScheme(scheme);
  const colors = themeTokens[scheme];
  await mount(<CalculatorApp />, async (url) =>
    new URL(url).searchParams.get('expression') === '6 / 0'
      ? json({ error: 'invalid', message: 'The expression has no finite result.' }, 422)
      : json({ result: '42' }));

  expect(screen.getByText('Expression')).toBeVisible();
  const field = screen.getByLabelText('Expression');
  expect(field).toHaveProp('placeholder', 'Try (6 + 8) * 3');
  expect(field).toHaveProp('placeholderTextColor', colors['text-muted']);
  expect(field).toHaveStyle({ borderColor: colors['control-border'], color: colors.text, minHeight: 44 });
  await fireEvent(field, 'focus');
  expect(screen.getByLabelText('Expression')).toHaveStyle({ borderColor: colors.focus });

  await fireEvent.changeText(field, '6 / 0');
  await fireEvent.press(screen.getByRole('button', { name: 'Calculate' }));
  expect(await screen.findByText('The expression has no finite result.')).toBeTruthy();
  await fireEvent.changeText(field, '(6 + 8) * 3');
  await fireEvent.press(screen.getByRole('button', { name: 'Calculate' }));
  expect(await screen.findByText('42')).toBeTruthy();

  await fireEvent(field, 'blur');
  expect(screen.getByLabelText('Expression')).toHaveStyle({ borderColor: colors['control-border'] });
});

it('encodes an expression through the actual SDK and displays the gateway result as a string', async () => {
  const expression = '((11 + 1) % 5) / 3';
  const reply = { result: '0.666666666666666666666667' } satisfies components['schemas']['Calculation'];
  const fetchFn = jest.fn<ReturnType<FetchLike>, Parameters<FetchLike>>(async (url, init) => {
    expect(init?.method).toBe('GET');
    const request = new URL(url);
    expect(request.pathname).toBe('/v1/calculator');
    expect(request.searchParams.get('expression')).toBe(expression);
    return json(reply);
  });
  await mount(<CalculatorApp />, fetchFn);
  expect(screen.getByRole('button', { name: 'Calculate' })).toBeDisabled();
  await fireEvent.changeText(screen.getByLabelText('Expression'), expression);
  await fireEvent.press(screen.getByRole('button', { name: 'Calculate' }));

  expect(await screen.findByText(reply.result)).toBeTruthy();
  expect(fetchFn).toHaveBeenCalledTimes(1);
});


it('uses the phone session renewal path on an expired Calculator credential', async () => {
  let current = 'fixture-expired';
  const refresh = jest.fn(async () => (current = 'fixture-owner'));
  const tokens = { current: () => current, refresh };
  const headers: (string | null)[] = [];
  await mount(<CalculatorApp />, async (_url, init) => {
    headers.push(new Headers(init?.headers).get('Authorization'));
    if (headers.length === 1) return json({ error: 'unauthenticated', message: 'Session expired' }, 401);
    return json({ result: '42' } satisfies components['schemas']['Calculation']);
  }, tokens);
  await fireEvent.changeText(screen.getByLabelText('Expression'), '6 * 7');
  await fireEvent.press(screen.getByRole('button', { name: 'Calculate' }));
  expect(await screen.findByText('42')).toBeTruthy();
  expect(refresh).toHaveBeenCalledTimes(1);
  expect(headers).toEqual(['Bearer fixture-expired', 'Bearer fixture-owner']);
});
