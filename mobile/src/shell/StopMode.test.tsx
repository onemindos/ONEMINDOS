// SPDX-License-Identifier: Apache-2.0
// The mode chip and the red Stop in the top bar against a fake gateway: shown only when the box serves them,
// Stop needs the hold and sends the idempotency key, resuming is the owner's, a tap never stops anything.
import { NavigationContainer } from '@react-navigation/native';
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import type { ReactElement, ReactNode } from 'react';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { Features, OP } from '../api/client';
import type { HubModeState, StopView } from '../api/types';
import { HubDataProvider } from '../data';
import { setDiscBus } from '../disc/discBus';
import { SessionProvider, useSession, type SessionDeps } from '../session';
import type { Connection } from '../storage';
import { v0Api } from '../test/fakes';
import { effectiveMode } from './ModeChip';
import { TopBar } from './TopBar';

const person = (role: 'owner' | 'adult') => ({ principal: { id: `${role}1`, kind: 'person' as const, role }, token: null, session: null, passkeys: 0, capabilities: [] as string[] });
const MODE_OPS = [OP.me, OP.modeGet, OP.modeSet];
const STOP_OPS = [OP.me, OP.stopList, OP.stopApply, OP.stopResume];
const mode = (m: HubModeState['mode'], extra: Partial<HubModeState> = {}): HubModeState => ({ mode: m, observed_at: new Date().toISOString(), ...extra });
const stopView = (over: Partial<StopView> = {}): StopView => ({
  id: 'stp_1', scope: { kind: 'everything', id: null }, level: 'freeze', duration: 'until_resumed', active: true,
  created_at: new Date(Date.now() - 60_000).toISOString(), expires_at: null, resumed_at: null, targets: [], ...over,
});

function Gate({ children }: { children: ReactNode }) {
  const s = useSession().session;
  return s && s.features.source !== 'unknown' ? children : null;
}
async function mount(ops: string[], role: 'owner' | 'adult', over: Parameters<typeof v0Api>[0] = {}) {
  const api = v0Api({ features: async () => new Features(ops, 'openapi'), me: async () => person(role), actions: async () => [], ...over });
  const conn: Connection = { mode: 'live', hubUrl: 'https://192.168.1.20', token: 't' };
  const deps: SessionDeps = { load: async () => conn, save: async () => undefined, clear: async () => undefined, makeApi: () => api };
  const ui: ReactElement = (
    <SessionProvider deps={deps}>
      <Gate>
        <HubDataProvider intervalMs={0}>
          <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width: 360, height: 800 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}>
            <NavigationContainer><TopBar /></NavigationContainer>
          </SafeAreaProvider>
        </HubDataProvider>
      </Gate>
    </SessionProvider>
  );
  await render(ui);
}

describe('mode chip', () => {
  it('is absent when the box does not serve modes', async () => {
    await mount([OP.me], 'owner');
    await screen.findByTestId('box-button');
    expect(screen.queryByTestId('mode-chip')).toBeNull();
  });

  it('shows the mode, lets the owner change it, and reads the new one back', async () => {
    let current = mode('calm');
    const setHubMode = jest.fn(async (m: string) => { current = mode(m as HubModeState['mode']); return current; });
    await mount(MODE_OPS, 'owner', { hubMode: async () => current, setHubMode });
    const chip = await screen.findByTestId('mode-chip');
    expect(screen.getByText('Calm ▾')).toBeTruthy();
    await fireEvent.press(chip);
    await fireEvent.press(await screen.findByTestId('mode-night'));
    expect(setHubMode).toHaveBeenCalledWith('night');
    expect(await screen.findByLabelText(/^Mode: Night/)).toBeTruthy();
  });

  it('asks for a confirmation before Omni', async () => {
    const setHubMode = jest.fn(async () => mode('omni'));
    await mount(MODE_OPS, 'owner', { hubMode: async () => mode('calm'), setHubMode });
    await fireEvent.press(await screen.findByTestId('mode-chip'));
    await fireEvent.press(await screen.findByTestId('mode-omni'));
    expect(setHubMode).not.toHaveBeenCalled();
    await fireEvent.press(await screen.findByTestId('omni-go'));
    expect(setHubMode).toHaveBeenCalledWith('omni');
  });

  it('is read only for anyone but the owner', async () => {
    const setHubMode = jest.fn();
    await mount(MODE_OPS, 'adult', { hubMode: async () => mode('focus'), setHubMode });
    await fireEvent.press(await screen.findByTestId('mode-chip'));
    expect(await screen.findByText('Only the owner changes the mode.')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('mode-night'));
    expect(setHubMode).not.toHaveBeenCalled();
  });

  it('treats an Omni that has run out as the mode before it', () => {
    const past = new Date(Date.now() - 1000).toISOString();
    expect(effectiveMode(mode('omni', { previous_mode: 'focus', expires_at: past }), Date.now())).toBe('focus');
    expect(effectiveMode(mode('omni', { previous_mode: 'focus', expires_at: new Date(Date.now() + 60_000).toISOString() }), Date.now())).toBe('omni');
  });
});

describe('Stop', () => {
  it('is absent when the box does not serve /v1/stop', async () => {
    await mount([OP.me], 'owner');
    await screen.findByTestId('box-button');
    expect(screen.queryByTestId('stop-button')).toBeNull();
  });

  it('opens the sheet when the talk view hears a stop word, and still needs the hold', async () => {
    const applyStop = jest.fn(async () => stopView({ level: 'pause' }));
    await mount(STOP_OPS, 'owner', { stops: async () => [], applyStop });
    await screen.findByTestId('stop-button');
    expect(screen.queryByTestId('stop-sheet')).toBeNull();
    await act(async () => { setDiscBus({ stopRequest: Date.now() }); });
    expect(await screen.findByTestId('stop-sheet')).toBeTruthy();
    expect(applyStop).not.toHaveBeenCalled();
  });

  it('does nothing on a tap; the hold sends the level, scope and an idempotency key', async () => {
    const applyStop = jest.fn(async () => stopView({ level: 'pause' }));
    const clock = jest.spyOn(performance, 'now').mockReturnValue(0);
    try {
      await mount(STOP_OPS, 'owner', { stops: async () => [], applyStop });
      await fireEvent.press(await screen.findByTestId('stop-button'));
      const hold = await screen.findByTestId('stop-hold');
      await fireEvent.press(hold);
      expect(applyStop).not.toHaveBeenCalled();
      await fireEvent(hold, 'pressIn', { nativeEvent: { touches: [{}] } });
      clock.mockReturnValue(1000);
      await fireEvent(hold, 'longPress');
      expect(applyStop).not.toHaveBeenCalled();
      clock.mockReturnValue(2500);
      await fireEvent(hold, 'longPress');
      expect(applyStop).toHaveBeenCalledTimes(1);
      expect(applyStop).toHaveBeenCalledWith({ scope: { kind: 'everything' }, level: 'pause', duration: 'until_resumed' }, expect.stringMatching(/^[0-9a-f-]{36}$/));
      expect(await screen.findByText('Pause is on for everything.')).toBeTruthy();
    } finally {
      clock.mockRestore();
    }
  });

  it('lists active stops for the owner and resumes one', async () => {
    let list = [stopView()];
    const resumeStop = jest.fn(async () => { list = []; return stopView({ active: false }); });
    await mount(STOP_OPS, 'owner', { stops: async () => list, resumeStop });
    await fireEvent.press(await screen.findByTestId('stop-button'));
    await fireEvent.press(await screen.findByTestId('stop-resume-stp_1'));
    expect(resumeStop).toHaveBeenCalledWith('stp_1', expect.any(String));
    expect(await screen.findByText(/Released/)).toBeTruthy();
  });

  it('lets an adult stop but tells them only the owner can release', async () => {
    const stops = jest.fn(async () => [stopView()]);
    await mount([OP.me, OP.stopApply], 'adult', { stops });
    await fireEvent.press(await screen.findByTestId('stop-button'));
    expect(await screen.findByText('Only the owner can release a Stop.')).toBeTruthy();
    expect(screen.queryByTestId('stop-resume-stp_1')).toBeNull();
    expect(stops).not.toHaveBeenCalled();
  });
});
