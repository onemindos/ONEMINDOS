// SPDX-License-Identifier: Apache-2.0
// The Ask tab against a fake box: streamed answer with sources, an approval that only goes to Needs you, an honest
// "not set up" when the box has no model, and push-to-talk that stays off without a speech engine.
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { Features, OP, type OneMindApi } from '../api/client';
import { ApiError } from '../api/types';
import type { LegacyEvent } from '../ask/legacy';
import { AskScreen } from './AskScreen';

const mockNavigate = jest.fn();
let mockApi: Partial<OneMindApi>;
let mockFeatures: Features;
let mockParams: { talk?: number } | undefined;
jest.mock('@react-navigation/native', () => ({ useNavigation: () => ({ navigate: mockNavigate }), useRoute: () => ({ params: mockParams }) }));
jest.mock('react-native-safe-area-context', () => ({ SafeAreaView: ({ children }: { children: unknown }) => children }));
jest.mock('../session', () => ({ useSignedIn: () => ({ api: mockApi, features: mockFeatures, me: { principal: { id: 'p' } } }) }));
jest.mock('../data', () => ({ useHubData: () => ({ fetchedAt: undefined, error: undefined, refreshing: false, reload: jest.fn() }), useNow: () => Date.now() }));
jest.mock('../device/speaker', () => ({ playWav: jest.fn() }));
jest.mock('../device/mic', () => ({ useRecorder: () => ({ start: jest.fn(), stop: jest.fn() }) }));

async function* stream(events: LegacyEvent[]) { for (const e of events) yield e; }
const on = (extra: Partial<OneMindApi> = {}) => {
  mockFeatures = new Features([OP.legacyTurn, OP.recorder], 'openapi');
  mockApi = { legacyBriefing: async () => ({ text: 'Good morning. 1 alert · 0 approvals.' }), recorderStatus: async () => ({ transcription_configured: false }), saveRecording: jest.fn(), ...extra };
};
const ask = async (q: string) => {
  fireEvent.changeText(screen.getByTestId('ask-input'), q);
  await screen.findByDisplayValue(q);
  fireEvent.press(screen.getByTestId('ask-send'));
};

beforeEach(() => { mockNavigate.mockClear(); mockParams = undefined; });

describe('Ask tab', () => {
  it('opens the talk view when the disc is held, and also from its own button', async () => {
    on({ legacyTurn: () => stream([{ type: 'done' }]) });
    mockParams = { talk: 1 };
    await render(<AskScreen />);
    expect(await screen.findByTestId('talk')).toBeTruthy();
  });

  it('shows the briefing, then the streamed answer with what it used', async () => {
    const turn = jest.fn((_b: unknown) => stream([{ type: 'sources', sources: ['Alerts'] }, { type: 'text', text: 'One alert.' }, { type: 'done', conversation_id: 'c1' }]));
    on({ legacyTurn: turn });
    await render(<AskScreen />);
    expect(await screen.findByText(/Good morning/)).toBeTruthy();
    await ask('what needs me?');
    expect(await screen.findByText('One alert.')).toBeTruthy();
    expect(screen.getByText('Alerts')).toBeTruthy();
    expect(turn.mock.calls[0]![0]).toMatchObject({ prompt: 'what needs me?', conversation_id: null });
    await ask('and now?');
    expect(turn.mock.calls[1]![0]).toMatchObject({ conversation_id: 'c1' });
  });

  it('sends a request Legacy raised to Needs you and changes nothing itself', async () => {
    on({ legacyTurn: () => stream([{ type: 'text', text: 'Asked.' }, { type: 'approval', action_id: 'act-7', state: 'awaiting_approval' }, { type: 'done' }]) });
    await render(<AskScreen />);
    await ask('close the vent');
    fireEvent.press(await screen.findByTestId('ask-approval-act-7'));
    expect(mockNavigate).toHaveBeenCalledWith('Tabs', { screen: 'Approvals', params: expect.objectContaining({ id: 'act-7' }) });
  });

  it('says plainly when Legacy has no model on the box', async () => {
    on({ legacyTurn: () => { throw new ApiError(503, 'unavailable', 'Legacy needs an on-box model'); } });
    await render(<AskScreen />);
    await ask('hello');
    expect((await screen.findAllByText(/not set up on this box/)).length).toBeGreaterThan(0);
  });

  it('keeps talking off, with a reason, when the box has no speech engine', async () => {
    on({ legacyTurn: () => stream([]) });
    await render(<AskScreen />);
    expect(await screen.findByText(/Speech is not set up on this box/)).toBeTruthy();
    expect(screen.getByTestId('ask-talk').props.accessibilityState.disabled).toBe(true);
  });

  it('opens the talk view from the Ask tab on the same conversation, and closes it again', async () => {
    on({ legacyTurn: () => stream([]) });
    await render(<AskScreen />);
    fireEvent.press(await screen.findByTestId('ask-open-talk'));
    expect(await screen.findByTestId('talk')).toBeTruthy();
    expect(screen.getByTestId('talk-no-speech')).toBeTruthy();
    fireEvent.press(screen.getByTestId('talk-close'));
    await waitFor(() => expect(screen.queryByTestId('talk')).toBeNull());
  });

  it('is honest when the box does not offer Legacy chat', async () => {
    on();
    mockFeatures = new Features([], 'openapi');
    await render(<AskScreen />);
    expect(screen.getByText(/does not offer Legacy chat/)).toBeTruthy();
    await waitFor(() => expect(screen.queryByTestId('ask-input')).toBeNull());
  });
});
