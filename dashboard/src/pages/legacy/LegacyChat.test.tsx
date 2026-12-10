// SPDX-License-Identifier: Apache-2.0
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { OneMindError } from '@onemind/sdk';
import { beforeEach, expect, it, vi } from 'vitest';
import { LegacyChat } from './LegacyChat';

const fixture = vi.hoisted(() => ({
  canDecide: 'yes',
  turn: vi.fn(),
  speak: vi.fn(),
  sites: vi.fn(async () => [{ id: 'yard', name: 'Service yard' }]),
  signOut: vi.fn(),
}));
vi.mock('../../session', () => ({
  useSignedIn: () => ({ token: 'fixture', canRequest: 'yes', canDecide: fixture.canDecide, signOut: fixture.signOut }),
  useSession: () => ({ signOut: fixture.signOut }),
}));
vi.mock('../../lib/gateway', () => ({
  useGateway: () => ({ legacy: { turn: fixture.turn, speak: fixture.speak }, maps: { sites: fixture.sites } }),
  viaSdk: (call: () => Promise<unknown>) => call(),
  sessionLapsed: () => false,
}));

beforeEach(() => { fixture.turn.mockReset(); fixture.speak.mockReset(); fixture.canDecide = 'yes'; });

it('streams the reply and renders verified source links and an approval reference', async () => {
  let finish!: () => void;
  const ready = new Promise<void>(resolve => { finish = resolve; });
  fixture.turn.mockImplementation(async function* () {
    yield { type: 'sources', sources: ['notes'], references: [
      { kind: 'record', label: 'Equipment', href: '/apps/notes' },
      { kind: 'panel', label: 'Workshop', href: 'https://elsewhere.example' },
    ] };
    yield { type: 'text', text: 'The yard ' };
    await ready;
    yield { type: 'text', text: 'has one note.' };
    yield { type: 'approval', action_id: 'act_fixture', state: 'awaiting_approval' };
    yield { type: 'done', conversation_id: 'conversation-fixture' };
  });
  const user = userEvent.setup();
  render(<MemoryRouter><LegacyChat initialPrompt="Summarise this place" initialPlaceId="yard" /></MemoryRouter>);
  await screen.findByRole('option', { name: 'Service yard' });
  await user.click(screen.getByRole('checkbox', { name: 'Allow an approval request' }));
  await user.click(screen.getByRole('button', { name: 'Send' }));
  expect(await screen.findByText('The yard')).toBeVisible();
  expect(screen.getByRole('status')).toHaveTextContent('Legacy is answering');
  expect(fixture.turn).toHaveBeenCalledWith(expect.objectContaining({
    prompt: 'Summarise this place', intent: 'place', place_id: 'yard', allow_action_request: true,
  }), expect.any(String), expect.any(AbortSignal));
  await act(async () => { finish(); });
  expect(screen.getByText('The yard has one note.')).toBeVisible();
  await user.click(screen.getByText('Sources'));
  expect(screen.getByRole('link', { name: 'Record · Equipment' })).toHaveAttribute('href', '/apps/notes');
  expect(screen.getByText('Panel · Workshop')).toBeVisible();
  expect(screen.queryByRole('link', { name: 'Panel · Workshop' })).toBeNull();
  expect(screen.getByRole('link', { name: 'Review approval act_fixture' })).toHaveAttribute('href', '/approvals?highlight=act_fixture');
});

it('retries a truncated response with the same key and keeps the confirmed conversation for a follow-up', async () => {
  fixture.canDecide = 'no';
  fixture.turn.mockImplementationOnce(async function* () { yield { type: 'text', text: 'Partial reply' }; });
  fixture.turn.mockImplementation(async function* () {
    yield { type: 'text', text: 'Full reply' };
    yield { type: 'done', conversation_id: 'conversation-fixture' };
  });
  const user = userEvent.setup();
  render(<MemoryRouter><LegacyChat initialPrompt="What happened overnight?" /></MemoryRouter>);
  expect(screen.queryByRole('checkbox', { name: 'Allow an approval request' })).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Send' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('interrupted');
  await user.click(screen.getByRole('button', { name: 'Retry reply' }));
  expect(await screen.findByText('Full reply')).toBeVisible();
  expect(screen.queryByText('Partial reply')).toBeNull();
  expect(fixture.turn.mock.calls[1]?.slice(0, 2)).toEqual(fixture.turn.mock.calls[0]?.slice(0, 2));
  expect(fixture.turn.mock.calls[1]?.[0]).toMatchObject({ intent: 'overnight', allow_action_request: false });
  await user.type(screen.getByRole('textbox', { name: 'Message Legacy' }), 'Tell me more');
  await user.click(screen.getByRole('button', { name: 'Send' }));
  await waitFor(() => expect(fixture.turn.mock.calls[2]?.[0]).toMatchObject({ conversation_id: 'conversation-fixture' }));
});

it('stops the active stream and ignores late events while a new reply is in progress', async () => {
  let finishStopped!: () => void;
  let finishNext!: () => void;
  const stopped = new Promise<void>(resolve => { finishStopped = resolve; });
  const next = new Promise<void>(resolve => { finishNext = resolve; });
  fixture.turn.mockImplementationOnce(async function* () {
    yield { type: 'text', text: 'Partial reply' };
    await stopped;
    yield { type: 'text', text: 'Late text' };
    yield { type: 'done', conversation_id: 'stopped-conversation' };
  });
  fixture.turn.mockImplementationOnce(async function* () {
    yield { type: 'text', text: 'Next reply' };
    await next;
    yield { type: 'done', conversation_id: 'next-conversation' };
  });
  const user = userEvent.setup();
  render(<MemoryRouter><LegacyChat initialPrompt="First question" /></MemoryRouter>);
  await user.click(screen.getByRole('button', { name: 'Send' }));
  expect(await screen.findByText('Partial reply')).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Stop reply' }));
  expect(fixture.turn.mock.calls[0]?.[2].aborted).toBe(true);
  expect(screen.getByText('Reply stopped.')).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Retry reply' })).toBeNull();

  await user.type(screen.getByRole('textbox', { name: 'Message Legacy' }), 'Next question');
  await user.click(screen.getByRole('button', { name: 'Send' }));
  expect(await screen.findByText('Next reply')).toBeVisible();
  await act(async () => { finishStopped(); });
  expect(screen.queryByText(/Late text/)).toBeNull();
  expect(screen.getByRole('status')).toHaveTextContent('Legacy is answering');
  expect(fixture.turn.mock.calls[1]?.[0].conversation_id).toBeUndefined();
  await act(async () => { finishNext(); });
});

it('waits out gateway cleanup when sending a follow-up after stopping a saved chat', async () => {
  const saved = { id: 'saved-conversation', place: '', rows: [
    { key: 'saved-turn', prompt: 'Earlier question', reply: 'Earlier reply', sources: [], references: [], approvals: [] },
  ] };
  fixture.turn.mockImplementationOnce(async function* (_body, _key, signal: AbortSignal) {
    yield { type: 'text', text: 'Partial reply' };
    if (!signal.aborted) await new Promise(resolve => signal.addEventListener('abort', resolve, { once: true }));
  });
  fixture.turn.mockImplementationOnce(async function* () {
    yield await Promise.reject(new OneMindError(409, 'conflict', 'A Legacy turn is still running', { reason: 'legacy_turn_busy' }));
  });
  fixture.turn.mockImplementationOnce(async function* () {
    yield { type: 'error', error: 'legacy_turn_busy' };
  });
  fixture.turn.mockImplementationOnce(async function* () {
    yield { type: 'text', text: 'Follow-up reply' };
    yield { type: 'done', conversation_id: saved.id };
  });

  const user = userEvent.setup();
  render(<MemoryRouter><LegacyChat saved={saved} /></MemoryRouter>);
  const input = screen.getByRole('textbox', { name: 'Message Legacy' });
  const send = screen.getByRole('button', { name: 'Send' });
  await user.type(input, 'Interrupt this reply');
  await user.click(send);
  expect(await screen.findByText('Partial reply')).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Stop reply' }));
  await user.type(input, 'Follow-up question');
  await user.click(send);
  expect(await screen.findByText('Follow-up reply')).toBeVisible();
  expect(screen.getAllByText('Follow-up question')).toHaveLength(1);
  expect(fixture.turn.mock.calls[1]?.[0]).toMatchObject({ conversation_id: saved.id, prompt: 'Follow-up question' });
  expect(fixture.turn.mock.calls.slice(1)).toEqual(Array(3).fill(fixture.turn.mock.calls[1]));
});

it('renders safe Markdown and copies the original reply', async () => {
  const text = '# Summary\n\n- **Ready**\n\n```sh\necho ready\n```\n\n'
    + '<script>unsafe()</script>\n\n[Bad link](javascript:unsafe) ![Remote](https://example.org/pixel.png)';
  fixture.turn.mockImplementationOnce(async function* () {
    yield { type: 'text', text };
    yield { type: 'done', conversation_id: 'conversation-fixture' };
  });
  const user = userEvent.setup();
  const copy = vi.spyOn(navigator.clipboard, 'writeText');
  const { container } = render(<MemoryRouter><LegacyChat initialPrompt="Summarise" /></MemoryRouter>);
  await user.click(screen.getByRole('button', { name: 'Send' }));
  expect(await screen.findByRole('heading', { name: 'Summary' })).toBeVisible();
  expect(screen.getByText('Ready').tagName).toBe('STRONG');
  expect(screen.getByText('echo ready').tagName).toBe('CODE');
  expect(container.querySelector('script, img, a[href^="javascript:"]')).toBeNull();
  await user.click(await screen.findByRole('button', { name: 'Copy reply' }));
  expect(copy).toHaveBeenCalledWith(text);
  expect(screen.getByRole('status')).toHaveTextContent('Reply copied.');
  copy.mockRestore();
});

it('carries on past the box turn cap in a linked conversation and says so', async () => {
  fixture.canDecide = 'no';
  let n = 0;
  fixture.turn.mockImplementation(async function* (body: { continue_from?: string }) {
    n += 1;
    if (body.continue_from) yield { type: 'carried', carried_from: body.continue_from, text: 'You asked: q1' };
    yield { type: 'text', text: `reply ${n}` };
    yield { type: 'done', conversation_id: body.continue_from ? 'conversation-two' : 'conversation-one' };
  });
  const user = userEvent.setup();
  render(<MemoryRouter><LegacyChat /></MemoryRouter>);
  for (let i = 1; i <= 6; i += 1) {
    await user.type(screen.getByRole('textbox', { name: 'Message Legacy' }), `question ${i}`);
    await user.click(screen.getByRole('button', { name: 'Send' }));
    await screen.findByText(`reply ${i}`);
  }
  expect(fixture.turn.mock.calls[4]?.[0]).toMatchObject({ conversation_id: 'conversation-one' });
  expect(fixture.turn.mock.calls[5]?.[0]).toMatchObject({ continue_from: 'conversation-one' });
  expect(fixture.turn.mock.calls[5]?.[0].conversation_id).toBeUndefined();
  expect(screen.getByText(/Continued from your earlier conversation/)).toBeVisible();
  await user.type(screen.getByRole('textbox', { name: 'Message Legacy' }), 'question 7');
  await user.click(screen.getByRole('button', { name: 'Send' }));
  await waitFor(() => expect(fixture.turn.mock.calls[6]?.[0]).toMatchObject({ conversation_id: 'conversation-two' }));
});

it('reads a finished answer aloud through the box voice and says so when the box has none', async () => {
  fixture.turn.mockImplementation(async function* () {
    yield { type: 'text', text: 'All quiet.' };
    yield { type: 'done', conversation_id: 'c1' };
  });
  const played: string[] = [];
  vi.stubGlobal('Audio', class { onended: (() => void) | null = null; onerror: (() => void) | null = null; constructor(public src: string) { played.push(src); }
    play() { return Promise.resolve(); } pause() { /* nothing */ } });
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => 'blob:voice', revokeObjectURL: () => undefined }));
  const user = userEvent.setup();
  render(<MemoryRouter><LegacyChat initialPrompt="Status?" /></MemoryRouter>);
  await user.click(screen.getByRole('button', { name: 'Send' }));
  const read = await screen.findByRole('button', { name: 'Read aloud' });
  fixture.speak.mockResolvedValueOnce(new Blob(['RIFF'], { type: 'audio/wav' }));
  await user.click(read);
  await waitFor(() => expect(played).toEqual(['blob:voice']));
  expect(fixture.speak).toHaveBeenCalledWith('All quiet.', undefined);
  expect(await screen.findByRole('button', { name: 'Stop reading' })).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Stop reading' }));
  fixture.speak.mockRejectedValueOnce(new OneMindError(503, 'unavailable', 'no voice'));
  await user.click(await screen.findByRole('button', { name: 'Read aloud' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('no voice set up');
});
