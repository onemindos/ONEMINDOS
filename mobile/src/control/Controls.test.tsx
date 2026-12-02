// SPDX-License-Identifier: Apache-2.0
// The top bar's Stop and mode chip against a fake gateway: Stop applies only after a full hold, a retry reuses the
// same key, resume asks first, non-owners and older boxes are told plainly, and the mode follows the owner rules.
import { NavigationContainer } from '@react-navigation/native';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactNode } from 'react';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { Features, OP, type OneMindApi } from '../api/client';
import { ApiError, type GeoSite, type ModeState, type StopRequest, type StopView } from '../api/types';
import { SessionProvider, useSession, type SessionDeps } from '../session';
import type { Connection } from '../storage';
import { v0Api } from '../test/fakes';
import { ControlsProvider } from './Controls';
import { ControlSheets, TopBar } from './TopBar';

const LIVE: Connection = { mode: 'live', hubUrl: 'https://hub.example', token: 't' };
const ALL_OPS = [OP.me, OP.stopList, OP.stopApply, OP.stopResume, OP.mode, OP.modeSet, OP.sites];
const meOf = (role: 'owner' | 'adult') => ({ principal: { id: 'p', kind: 'person' as const, role }, token: null, session: null, passkeys: 0, capabilities: ['can_request'] });
const SITE = { id: 'site-farm', name: 'Farm', areas: [{ id: 'area-barn', name: 'Barn' }] } as unknown as GeoSite;
const calm: ModeState = { mode: 'calm', observed_at: '2026-12-02T10:00:00Z' };

function view(req: StopRequest, over: Partial<StopView> = {}): StopView {
  return {
    id: 'stop_1', ...req, active: true, created_at: '2026-12-02T10:00:00Z', expires_at: null, resumed_at: null,
    targets: [{ kind: 'nats', id: 'agents', status: 'confirmed', detail: 'Broker confirmed' }], ...over,
  };
}

function Gate({ children }: { children: ReactNode }) {
  const s = useSession().session;
  return s && s.features.source !== 'unknown' ? children : null;
}

async function mount(over: Partial<OneMindApi> = {}, role: 'owner' | 'adult' = 'owner', ops: string[] = ALL_OPS) {
  const api = v0Api({ features: async () => new Features(ops, 'openapi'), me: async () => meOf(role), sites: async () => [SITE], mode: async () => calm, stops: async () => [], ...over });
  const deps: SessionDeps = { load: async () => LIVE, save: async () => undefined, clear: async () => undefined, makeApi: () => api };
  await render(
    <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 390, height: 844 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
      <SessionProvider deps={deps}>
        <Gate>
          <NavigationContainer>
            <ControlsProvider pollMs={0}>
              <TopBar />
              <ControlSheets />
            </ControlsProvider>
          </NavigationContainer>
        </Gate>
      </SessionProvider>
    </SafeAreaProvider>,
  );
  return api;
}

async function hold(clock: jest.SpyInstance<number, []>) {
  const button = screen.getByTestId('stop-hold');
  clock.mockReturnValue(0);
  await fireEvent(button, 'pressIn', { nativeEvent: { touches: [{}] } });
  clock.mockReturnValue(2000);
  await fireEvent(button, 'longPress');
}

describe('Stop in the top bar', () => {
  let clock: jest.SpyInstance<number, []>;
  beforeEach(() => { clock = jest.spyOn(performance, 'now').mockReturnValue(0); });
  afterEach(() => clock.mockRestore());

  it('applies the chosen Stop only after a full two-second hold', async () => {
    const applyStop = jest.fn(async (req: StopRequest) => view(req));
    await mount({ applyStop });
    await fireEvent.press(await screen.findByTestId('top-stop'));
    expect(await screen.findByTestId('stop-scope-place:area-barn')).toBeTruthy();

    await fireEvent.press(screen.getByTestId('stop-scope-place:area-barn'));
    await fireEvent.press(screen.getByTestId('stop-level-freeze'));
    await fireEvent.press(screen.getByTestId('stop-for-1h'));
    expect(screen.getByTestId('stop-hold')).toHaveTextContent(/Hold to stop Farm · Barn/);

    // A tap, and a hold released early, never stop anything.
    await fireEvent.press(screen.getByTestId('stop-hold'));
    await fireEvent(screen.getByTestId('stop-hold'), 'pressIn', { nativeEvent: { touches: [{}] } });
    clock.mockReturnValue(1500);
    await fireEvent(screen.getByTestId('stop-hold'), 'longPress');
    await fireEvent(screen.getByTestId('stop-hold'), 'pressOut');
    expect(applyStop).not.toHaveBeenCalled();

    await hold(clock);
    expect(await screen.findByText(/Stop is on. The box confirmed all 1 targets/)).toBeTruthy();
    expect(applyStop).toHaveBeenCalledTimes(1);
    expect(applyStop).toHaveBeenCalledWith({ scope: { kind: 'place', id: 'area-barn' }, level: 'freeze', duration: '1h' }, expect.any(String));
  });

  it('retries a lost Stop with the same key, and a new choice gets a new key', async () => {
    const keys: string[] = [];
    const applyStop = jest.fn(async (req: StopRequest, key: string) => {
      keys.push(key);
      if (keys.length === 1) throw new ApiError(0, 'network', 'timed out');
      return view(req);
    });
    await mount({ applyStop });
    await fireEvent.press(await screen.findByTestId('top-stop'));
    await screen.findByTestId('stop-hold');
    await hold(clock);
    expect(await screen.findByText(/Could not reach the hub: timed out/)).toBeTruthy();
    await hold(clock);
    await screen.findByText(/Stop is on/);
    expect(keys[1]).toBe(keys[0]);
    await fireEvent.press(screen.getByTestId('stop-level-safe_state'));
    await hold(clock);
    await waitFor(() => expect(keys).toHaveLength(3));
    expect(keys[2]).not.toBe(keys[0]);
  });

  it('lists active Stops with what the box confirmed, and resumes only after a confirm', async () => {
    const active = view({ scope: { kind: 'category', id: 'physical' }, level: 'safe_state', duration: 'until_resumed' }, {
      targets: [{ kind: 'action', id: 'a', status: 'confirmed', detail: '' }, { kind: 'action', id: 'b', status: 'unconfirmed', detail: '' }],
    });
    let rows = [active];
    const resumeStop = jest.fn(async () => {
      rows = [{ ...active, active: false }];
      return rows[0]!;
    });
    await mount({ stops: async () => rows, resumeStop });
    expect(await screen.findByLabelText('Stop, 1 active')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('top-stop'));
    expect(await screen.findByText('Physical actions · Safe state')).toBeTruthy();
    expect(screen.getByText('1 of 2 confirmed')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('stop-resume-stop_1'));
    expect(resumeStop).not.toHaveBeenCalled();
    expect(screen.getByText(/asks for your passkey first/)).toBeTruthy();
    await fireEvent.press(screen.getByTestId('stop-resume-confirm'));
    expect(await screen.findByText('Physical actions can run again.')).toBeTruthy();
    expect(resumeStop).toHaveBeenCalledWith('stop_1', expect.any(String));
    expect(await screen.findByText('No Stop is active.')).toBeTruthy();
  });

  it('says so when the passkey for resume is cancelled, and keeps the Stop', async () => {
    const active = view({ scope: { kind: 'everything' }, level: 'pause', duration: 'until_resumed' });
    const resumeStop = jest.fn(async () => { throw new ApiError(401, 'unauthenticated', 'cancelled', { reason: 'step_up_cancelled' }); });
    await mount({ stops: async () => [active], resumeStop });
    await fireEvent.press(await screen.findByTestId('top-stop'));
    await fireEvent.press(await screen.findByTestId('stop-resume-stop_1'));
    await fireEvent.press(screen.getByTestId('stop-resume-confirm'));
    expect(await screen.findByText(/passkey confirmation was cancelled/)).toBeTruthy();
    expect(screen.getByTestId('stop-active-stop_1')).toBeTruthy();
  });

  it('tells an adult only the owner can use Stop, and asks the box for nothing', async () => {
    const stops = jest.fn(async () => []);
    const applyStop = jest.fn();
    await mount({ stops, applyStop }, 'adult');
    await fireEvent.press(await screen.findByTestId('top-stop'));
    expect(await screen.findByTestId('stop-not-owner')).toBeTruthy();
    expect(screen.queryByTestId('stop-hold')).toBeNull();
    expect(stops).not.toHaveBeenCalled();
  });

  it('says an older box has no Stop yet', async () => {
    await mount({}, 'owner', [OP.me]);
    await fireEvent.press(await screen.findByTestId('top-stop'));
    expect(await screen.findByTestId('stop-unsupported')).toBeTruthy();
    expect(screen.queryByTestId('stop-hold')).toBeNull();
    expect(screen.queryByTestId('top-mode')).toBeNull();
  });
});

describe('Mode chip', () => {
  it('shows the box mode and lets the owner change it, reading it back from the box', async () => {
    let current: ModeState = calm;
    const setMode = jest.fn(async (mode: string) => {
      current = { ...calm, mode: mode as ModeState['mode'] };
      return current;
    });
    await mount({ mode: async () => current, setMode });
    expect(await screen.findByLabelText('Mode: Calm')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('top-mode'));
    await fireEvent.press(await screen.findByTestId('mode-night'));
    await waitFor(() => expect(screen.getByLabelText('Mode: Night')).toBeTruthy());
    expect(setMode).toHaveBeenCalledWith('night');
  });

  it('confirms Omni before asking the box', async () => {
    const setMode = jest.fn(async () => calm);
    await mount({ setMode });
    await fireEvent.press(await screen.findByTestId('top-mode'));
    await fireEvent.press(await screen.findByTestId('mode-omni'));
    expect(setMode).not.toHaveBeenCalled();
    expect(screen.getByTestId('omni-confirm')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('omni-activate'));
    expect(setMode).toHaveBeenCalledWith('omni');
  });

  it('shows the mode to an adult but does not let them change it', async () => {
    const setMode = jest.fn();
    await mount({ setMode }, 'adult');
    await fireEvent.press(await screen.findByTestId('top-mode'));
    expect(await screen.findByText('Only the box owner can change the mode.')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('mode-focus'));
    expect(setMode).not.toHaveBeenCalled();
  });

  it('puts a refused change in plain words', async () => {
    const setMode = jest.fn(async () => { throw new ApiError(403, 'permission_denied', 'no'); });
    await mount({ setMode });
    await fireEvent.press(await screen.findByTestId('top-mode'));
    await fireEvent.press(await screen.findByTestId('mode-ops'));
    expect(await screen.findByTestId('mode-message')).toHaveTextContent(/Only an owner can/);
  });
});
