// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { Share } from 'react-native';
import { DictationModelsScreen } from '../screens/DictationModelsScreen';
import { useSignedIn } from '../session';
import { DictationKey } from './DictationKey';

const mockNavigate = jest.fn();
jest.mock('@react-navigation/native', () => ({ useNavigation: () => ({ navigate: mockNavigate }) }));
jest.mock('../session', () => ({ useSignedIn: jest.fn() }));
jest.mock('../data', () => ({ useHubData: () => ({ loading: false, refreshing: false, reload: jest.fn() }) }));
const mockRecorder = { start: jest.fn(), stop: jest.fn() };
jest.mock('../device/mic', () => ({ useRecorder: () => mockRecorder }));
jest.mock('../device/files', () => ({
  File: class { async base64() { return 'QUJD'; } },
}));

const model = (id: string, installed: boolean, active = false) =>
  ({ id, label: id, engine: 'whisper.cpp', size_mb: installed ? 142 : 1620, installed, active });
const ready = { state: 'ready', message: 'Dictation is ready.', engine_configured: true, active_model: 'base',
  kit: 'speech-kit', models: [model('base', true, true)] };
const notSetUp = { ...ready, state: 'not_set_up', engine_configured: false, active_model: null,
  message: 'Dictation is not set up: this box has no speech engine. Install the Speech kit from Market.',
  models: [model('base', false), model('turbo', false)] };

function signIn(api: object, role = 'owner') {
  jest.mocked(useSignedIn).mockReturnValue({ api, principal: { id: 'p', kind: 'person', role } } as unknown as ReturnType<typeof useSignedIn>);
}

beforeEach(() => { jest.clearAllMocks(); mockRecorder.start.mockResolvedValue('Allowed'); mockRecorder.stop.mockResolvedValue('file:///clip.m4a'); });

it('says plainly that dictation is not set up and offers no key', async () => {
  signIn({ dictationStatus: jest.fn().mockResolvedValue(notSetUp) });
  await render(<DictationKey />);
  expect(await screen.findByText(notSetUp.message)).toBeTruthy();
  expect(screen.queryByTestId('dictation-key')).toBeNull();
  await fireEvent.press(screen.getByRole('button', { name: 'Open Models' }));
  expect(mockNavigate).toHaveBeenCalledWith('DictationModels');
});

it('says so when the box does not offer dictation at all', async () => {
  signIn({});
  await render(<DictationKey />);
  expect(await screen.findByText('This box does not offer dictation yet.')).toBeTruthy();
});

it('records while held, sends the clip to the box and shows the text it returns', async () => {
  const dictationTranscribe = jest.fn().mockResolvedValue({ text: 'buy more nails', record_id: 'r1' });
  signIn({ dictationStatus: jest.fn().mockResolvedValue(ready), dictationTranscribe });
  const share = jest.spyOn(Share, 'share').mockResolvedValue({ action: 'sharedAction', activityType: undefined });
  await render(<DictationKey />);
  const key = await screen.findByTestId('dictation-key');
  await fireEvent(key, 'pressIn');
  expect(await screen.findByText('Listening… release to finish')).toBeTruthy();
  await act(async () => { fireEvent(key, 'pressOut'); });
  expect(dictationTranscribe).toHaveBeenCalledWith({ audio: 'QUJD', format: 'm4a', save: true });
  expect(await screen.findByText('buy more nails')).toBeTruthy();
  await fireEvent.press(screen.getByRole('button', { name: 'Share or copy text' }));
  expect(share).toHaveBeenCalledWith({ message: 'buy more nails' });
});

it('shows the hub refusal instead of inventing text', async () => {
  const dictationTranscribe = jest.fn().mockRejectedValue(new Error('Dictation is not set up on this box'));
  signIn({ dictationStatus: jest.fn().mockResolvedValue(ready), dictationTranscribe });
  await render(<DictationKey />);
  const key = await screen.findByTestId('dictation-key');
  await fireEvent(key, 'pressIn');
  await screen.findByText('Listening… release to finish');
  await act(async () => { fireEvent(key, 'pressOut'); });
  expect(await screen.findByText('Dictation is not set up on this box')).toBeTruthy();
});

it('lists models with sizes and real history, and lets the owner pick an installed one', async () => {
  const status = { ...ready, active_model: null, state: 'no_model', models: [model('base', true), model('turbo', false)] };
  const dictationChooseModel = jest.fn().mockResolvedValue(ready);
  signIn({
    dictationStatus: jest.fn().mockResolvedValue(status), dictationChooseModel,
    dictationHistory: jest.fn().mockResolvedValue([{ id: 'r1', created_at: new Date().toISOString(), text: 'first words' }]),
  });
  await render(<DictationModelsScreen />);
  expect(await screen.findByText('142 MB · installed')).toBeTruthy();
  expect(screen.getByText('1.6 GB · not installed')).toBeTruthy();
  expect(screen.getByText('first words')).toBeTruthy();
  expect(screen.getByText(/Models come in the speech-kit from Market/)).toBeTruthy();
  await fireEvent.press(screen.getByRole('button', { name: 'Use base' }));
  expect(dictationChooseModel).toHaveBeenCalledWith('base');
  expect(await screen.findByText('142 MB · in use')).toBeTruthy();
});

it('shows an honest empty history', async () => {
  signIn({ dictationStatus: jest.fn().mockResolvedValue(notSetUp), dictationHistory: jest.fn().mockResolvedValue([]) }, 'adult');
  await render(<DictationModelsScreen />);
  expect(await screen.findByText(/Nothing dictated yet/)).toBeTruthy();
  expect(screen.queryByRole('button', { name: /^Use / })).toBeNull();
});
