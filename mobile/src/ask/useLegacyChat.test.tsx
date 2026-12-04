// SPDX-License-Identifier: Apache-2.0
// A conversation past the box's 5-turn cap carries on in a linked one, from either side noticing it.
import { act, renderHook } from '@testing-library/react-native';
import { ApiError } from '../api/types';
import type { LegacyEvent } from './legacy';
import { useLegacyChat } from './useLegacyChat';

let mockApi: { legacyTurn: jest.Mock };
jest.mock('../session', () => ({ useSignedIn: () => ({ api: mockApi }) }));

async function* done(id: string, extra: LegacyEvent[] = []) {
  for (const e of extra) yield e;
  yield { type: 'text', text: `answer ${id}` } as LegacyEvent;
  yield { type: 'done', conversation_id: id } as LegacyEvent;
}

describe('useLegacyChat', () => {
  it('carries on in a new conversation after 5 turns, with the box recap shown', async () => {
    let n = 0;
    mockApi = {
      legacyTurn: jest.fn((body: { continue_from?: string }) => {
        n += 1;
        return body.continue_from ? done('c2', [{ type: 'carried', carried_from: 'c1', text: 'You asked: q0' }]) : done('c1');
      }),
    };
    const { result } = await renderHook(() => useLegacyChat());
    for (let i = 0; i < 5; i += 1) await act(async () => { await result.current.send(`q${i}`); });
    expect(mockApi.legacyTurn.mock.calls[4]![0]).toMatchObject({ conversation_id: 'c1' });
    await act(async () => { await result.current.send('q5'); });
    expect(mockApi.legacyTurn.mock.calls[5]![0]).toMatchObject({ conversation_id: null, continue_from: 'c1' });
    expect(n).toBe(6);
    expect(result.current.continued).toBe(1);
    expect(result.current.messages.at(-1)).toMatchObject({ text: 'answer c2', carriedRecap: 'You asked: q0' });
    await act(async () => { await result.current.send('q6'); });
    expect(mockApi.legacyTurn.mock.calls[6]![0]).toMatchObject({ conversation_id: 'c2' });
  });

  it('retries once as a carry-over when the box says the conversation is full', async () => {
    let calls = 0;
    mockApi = {
      legacyTurn: jest.fn((body: { continue_from?: string }) => {
        calls += 1;
        if (calls === 1) return done('c1');
        if (!body.continue_from) throw new ApiError(409, 'conflict', 'Start another Legacy conversation');
        return done('c9');
      }),
    };
    const { result } = await renderHook(() => useLegacyChat());
    await act(async () => { await result.current.send('first'); });
    // The phone counted 1 turn; the box already holds 5 (another device used it), so it answers 409.
    await act(async () => { await result.current.send('second'); });
    expect(mockApi.legacyTurn.mock.calls.at(-1)![0]).toMatchObject({ continue_from: 'c1' });
    expect(result.current.messages.at(-1)).toMatchObject({ text: 'answer c9' });
  });

  it('answers a refused turn in plain words, keeps what it has, and returns no answer to read aloud', async () => {
    mockApi = { legacyTurn: jest.fn(() => { throw new ApiError(503, 'unavailable', 'Legacy needs an on-box model'); }) };
    const { result } = await renderHook(() => useLegacyChat());
    let sent: { answer: string; failed: boolean } | undefined;
    await act(async () => { sent = await result.current.send('hello', true); });
    expect(sent).toEqual({ answer: '', failed: true });
    expect(result.current.notSetUp).toMatch(/not set up/);
    expect(result.current.messages[0]).toMatchObject({ role: 'you', spoken: true });
  });
});
