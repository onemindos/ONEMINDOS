// SPDX-License-Identifier: Apache-2.0
// The talk view against a fake box. Voice asks and silences; it never approves and never stops.
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { OneMindApi } from '../api/client';
import { ApiError } from '../api/types';
import type { LegacyEvent } from '../ask/legacy';
import { useLegacyChat } from '../ask/useLegacyChat';
import { TalkView } from './TalkView';

let mockApi: Partial<OneMindApi>;
let mockWords: ((w: string) => void) | undefined;
let mockVoice: { state: string; message: string; begin: jest.Mock; end: jest.Mock; cancel: jest.Mock };
const mockOpenStop = jest.fn();
const mockPlay = jest.fn();
const mockStopPlaying = jest.fn();
jest.mock('react-native-safe-area-context', () => ({ SafeAreaView: ({ children }: { children: unknown }) => children }));
jest.mock('../session', () => ({ useSignedIn: () => ({ api: mockApi, features: { has: () => true }, me: { principal: { id: 'p' } } }) }));
jest.mock('../control/Controls', () => ({ useControls: () => ({ openStop: mockOpenStop }) }));
jest.mock('../ask/useVoice', () => ({ useVoice: (cb: (w: string) => void) => { mockWords = cb; return mockVoice; } }));
jest.mock('../device/speaker', () => ({ playWav: (...a: unknown[]) => mockPlay(...a) }));

async function* stream(events: LegacyEvent[]) { for (const e of events) yield e; }
const answer = (text: string, extra: LegacyEvent[] = []) => () => stream([{ type: 'sources', sources: ['Alerts'] }, ...extra, { type: 'text', text }, { type: 'done', conversation_id: 'c1' }]);

function Harness({ onClose = jest.fn(), onOpen = jest.fn() }: { onClose?: () => void; onOpen?: (id: string) => void }) {
  const chat = useLegacyChat();
  return <TalkView chat={chat} onClose={onClose} onOpenApproval={onOpen} />;
}
const say = async (words: string) => { await act(async () => { mockWords!(words); }); };

beforeEach(() => {
  jest.clearAllMocks();
  mockVoice = { state: 'idle', message: '', begin: jest.fn(), end: jest.fn(), cancel: jest.fn() };
  mockPlay.mockResolvedValue({ stop: mockStopPlaying, done: new Promise(() => undefined) });
  mockApi = { legacyTurn: jest.fn(answer('One alert.')), legacySpeak: jest.fn(async () => new Uint8Array([82, 73, 70, 70])), action: jest.fn() as never };
});

describe('Talk view', () => {
  it('answers a spoken question with its sources and reads it aloud with the box voice', async () => {
    await render(<Harness />);
    await say('what needs me');
    expect(await screen.findByText('One alert.')).toBeTruthy();
    expect(screen.getByText('Alerts')).toBeTruthy();
    expect(mockApi.legacyTurn).toHaveBeenCalledWith(expect.objectContaining({ prompt: 'what needs me' }), expect.any(String), expect.anything());
    await waitFor(() => expect(mockApi.legacySpeak).toHaveBeenCalledWith('One alert.', expect.anything()));
    await waitFor(() => expect(mockPlay).toHaveBeenCalled());
  });

  it('tapping the disc silences the voice and nothing else', async () => {
    await render(<Harness />);
    await say('what needs me');
    await waitFor(() => expect(screen.getByTestId('talk-disc').props.accessibilityLabel).toMatch(/Tap to silence/));
    fireEvent.press(screen.getByTestId('talk-disc'));
    expect(mockStopPlaying).toHaveBeenCalled();
    await waitFor(() => expect(screen.getByTestId('talk-disc').props.accessibilityLabel).toMatch(/Hold to talk/));
    expect(mockOpenStop).not.toHaveBeenCalled();
  });

  it('opens the Stop sheet for "stop the pump" and sends nothing to Legacy', async () => {
    const onClose = jest.fn();
    await render(<Harness onClose={onClose} />);
    await say('stop the pump');
    expect(mockOpenStop).toHaveBeenCalledTimes(1);
    expect(onClose).toHaveBeenCalled();
    expect(mockApi.legacyTurn).not.toHaveBeenCalled();
  });

  it('refuses to treat "yes, approve it" as an approval and sends nothing', async () => {
    await render(<Harness />);
    await say('yes approve it');
    await screen.findByTestId('talk-notice');
    expect(screen.getByText(/never approves/)).toBeTruthy();
    expect(mockApi.legacyTurn).not.toHaveBeenCalled();
    expect(mockApi.action).not.toHaveBeenCalled();
  });

  it('shows a proposed change as a plan card that only opens it in Needs you', async () => {
    mockApi.legacyTurn = jest.fn(answer('Asked.', [{ type: 'approval', action_id: 'act-7', state: 'awaiting_approval' }]));
    mockApi.action = jest.fn(async () => ({ id: 'act-7', type: 'app.restart', params: { app_id: 'barn' }, state: 'awaiting_approval', risk: 'actuate' })) as never;
    const onOpen = jest.fn();
    await render(<Harness onOpen={onOpen} />);
    await say('restart the barn app');
    expect(await screen.findByText('Restart barn')).toBeTruthy();
    expect(screen.getByText('Needs your approval')).toBeTruthy();
    fireEvent.press(screen.getByTestId('talk-plan-open-act-7'));
    expect(onOpen).toHaveBeenCalledWith('act-7');
  });

  it('keeps the answer as text and says so when the box has no voice engine', async () => {
    mockApi.legacySpeak = jest.fn(async () => { throw new ApiError(503, 'unavailable', 'no voice'); });
    await render(<Harness />);
    await say('what needs me');
    expect(await screen.findByText('One alert.')).toBeTruthy();
    expect(await screen.findByText(/no voice engine set up/)).toBeTruthy();
    expect(mockPlay).not.toHaveBeenCalled();
  });

  it('says plainly that talking is off when the box has no speech engine', async () => {
    mockVoice.state = 'unavailable';
    await render(<Harness />);
    expect(screen.getByTestId('talk-no-speech')).toBeTruthy();
    expect(screen.getByTestId('talk-disc').props.accessibilityState.disabled).toBe(true);
  });

  it('lets a screen reader start a locked recording and send it with the same action', async () => {
    await render(<Harness />);
    const press = async () => { await act(async () => { screen.getByTestId('talk-disc').props.onAccessibilityAction({ nativeEvent: { actionName: 'activate' } }); }); };
    await press();
    expect(mockVoice.begin).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId('talk-disc').props.accessibilityLabel).toMatch(/locked. Tap to send/);
    await press();
    expect(mockVoice.end).toHaveBeenCalledTimes(1);
  });
});
