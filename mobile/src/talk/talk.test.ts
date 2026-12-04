// SPDX-License-Identifier: Apache-2.0
import { classifySpoken, discLabel, holdIntent, isConversationFull, nextTurnBody, shouldSpeak, speakable, TURN_CAP } from './talk';

describe('hold gesture', () => {
  it('holds, locks upward and cancels to the left', () => {
    expect(holdIntent(0, 0)).toBe('hold');
    expect(holdIntent(-10, -30)).toBe('hold');
    expect(holdIntent(5, -80)).toBe('lock');
    expect(holdIntent(-90, 4)).toBe('cancel');
    expect(holdIntent(-90, -75)).toBe('cancel');
    expect(holdIntent(-75, -90)).toBe('lock');
  });
});

describe('words that sound like control', () => {
  it('silences the voice for "stop" or "quiet" alone', () => {
    for (const w of ['Stop.', 'quiet', 'Be quiet!', 'enough']) expect(classifySpoken(w)).toBe('quiet');
  });
  it('sends "stop" aimed at something to the Stop sheet, never acting itself', () => {
    for (const w of ['stop the pump', 'Emergency stop', 'shut down the barn', 'halt everything']) expect(classifySpoken(w)).toBe('stop');
  });
  it('never treats words of approval as an approval', () => {
    for (const w of ['yes', 'Approve it', 'go ahead', 'okay do it', 'confirm']) expect(classifySpoken(w)).toBe('approve');
  });
  it('lets everything else through as a question', () => {
    for (const w of ['what needs me', 'open the greenhouse space', 'is the barn stopped']) expect(classifySpoken(w)).toBe('ask');
  });
});

describe('carry-over past the turn cap', () => {
  it('reopens the conversation until it is full, then carries it into a new one', () => {
    const open = nextTurnBody('hi', 'c1', TURN_CAP - 1, 'UTC');
    expect(open).toMatchObject({ conversation_id: 'c1' });
    expect(open.continue_from).toBeUndefined();
    const full = nextTurnBody('hi', 'c1', TURN_CAP, 'UTC');
    expect(full).toMatchObject({ conversation_id: null, continue_from: 'c1' });
    expect(nextTurnBody('hi', undefined, 0, 'UTC')).toMatchObject({ conversation_id: null });
    expect(nextTurnBody('hi', 'c1', 2, 'UTC', true)).toMatchObject({ conversation_id: null, continue_from: 'c1' });
  });
  it('recognises the box saying a conversation is full', () => {
    expect(isConversationFull(409, 'Start another Legacy conversation')).toBe(true);
    expect(isConversationFull(409, 'A Legacy turn is still running')).toBe(false);
    expect(isConversationFull(503, 'Start another Legacy conversation')).toBe(false);
  });
});

describe('reading aloud', () => {
  it('speaks only an answer to a spoken question, and only when the box has a voice', () => {
    expect(shouldSpeak(true, 'One alert.', true)).toBe(true);
    expect(shouldSpeak(false, 'One alert.', true)).toBe(false);
    expect(shouldSpeak(true, 'One alert.', false)).toBe(false);
    expect(shouldSpeak(true, '  ', true)).toBe(false);
  });
  it('strips marks and links and cuts at a sentence', () => {
    expect(speakable('**Two** alerts: [open](/a) `x`')).toBe('Two alerts: open x');
    const long = `${'Word. '.repeat(400)}`;
    expect(speakable(long, 100).endsWith('.')).toBe(true);
    expect(speakable(long, 100).length).toBeLessThanOrEqual(100);
  });
  it('labels the disc for a screen reader in every state', () => {
    expect(discLabel('speaking')).toMatch(/Tap to silence/);
    expect(discLabel('off')).toMatch(/off/);
    expect(discLabel('locked')).toMatch(/Tap to send/);
  });
});
