// SPDX-License-Identifier: Apache-2.0
import { CALM_SIGNALS, DISC_INFO, DISC_PRIORITY, discAction, discCaption, discLabel, discOpacity, discState, type DiscSignals, type DiscState } from './discState';

/** Signals with `state` and every lower-priority state turned on. */
function from(state: DiscState): DiscSignals {
  const i = DISC_PRIORITY.indexOf(state);
  const on = (s: DiscState) => DISC_PRIORITY.indexOf(s) >= i;
  return {
    stopActive: on('stopped'),
    reachable: !on('not-reachable'),
    listening: on('listening'),
    answering: on('answering'),
    waiting: on('waits'),
    aiWorking: on('ai-working'),
    movingIn: on('moving-in') ? 0.4 : undefined,
  };
}

describe('the disc priority', () => {
  it('shows Calm when nothing applies', () => expect(discState(CALM_SIGNALS)).toBe('calm'));

  it.each(DISC_PRIORITY.map((s) => [s]))('%s wins over everything below it', (state) => {
    expect(discState(from(state))).toBe(state);
  });

  it('keeps the fixed order: Stopped, Not reachable, Listening, Answering, Something waits, AI working, Moving in, Calm', () => {
    expect(DISC_PRIORITY).toEqual(['stopped', 'not-reachable', 'listening', 'answering', 'waits', 'ai-working', 'moving-in', 'calm']);
  });

  it('Focus hides AI working and Moving in, never the states above them', () => {
    expect(discState({ ...from('ai-working'), mode: 'focus' })).toBe('calm');
    expect(discState({ ...from('moving-in'), mode: 'focus' })).toBe('calm');
    expect(discState({ ...from('waits'), mode: 'focus' })).toBe('waits');
    expect(discState({ ...from('stopped'), mode: 'focus' })).toBe('stopped');
  });
});

describe('shape and words', () => {
  it('gives every state its own shape cue, so colour is never the only signal', () => {
    const shapes = DISC_PRIORITY.map((s) => DISC_INFO[s].shape);
    expect(new Set(shapes).size).toBe(8);
  });

  it('shows no number anywhere on the disc (captions and state words)', () => {
    for (const s of DISC_PRIORITY) {
      expect(discCaption(s, true)).not.toMatch(/\d/);
      expect(discCaption(s, false)).not.toMatch(/\d/);
    }
  });

  it('says OneMind under the disc, and the state word when motion is reduced', () => {
    expect(discCaption('waits', false)).toBe('OneMind');
    expect(discCaption('waits', true)).toBe('Waiting');
    expect(discCaption('ai-working', true)).toBe('Working');
    expect(discCaption('not-reachable', true)).toBe('Offline');
    expect(discCaption('stopped', true)).toBe('Stopped');
  });

  it('gives a screen reader a sentence for each state, with the real facts', () => {
    expect(discLabel('stopped', { stopLabel: 'Everything' })).toBe('OneMind. Stopped: Everything. Resume is in the top bar.');
    expect(discLabel('not-reachable', { lastSynced: '5m ago' })).toBe('OneMind. Box not reachable, last synced 5m ago.');
    expect(discLabel('not-reachable')).toBe('OneMind. Box not reachable.');
    expect(discLabel('listening')).toBe('Listening. Release to send.');
    expect(discLabel('answering')).toBe('Legacy is answering.');
    expect(discLabel('waits')).toBe('OneMind. Decisions are waiting in Inbox.');
    expect(discLabel('ai-working', { aiTasks: 3 })).toBe('OneMind. AI is working on 3 tasks.');
    expect(discLabel('ai-working', { aiTasks: 1 })).toBe('OneMind. AI is working on a task.');
    expect(discLabel('moving-in', { movingKind: 'photos' })).toBe('Moving to OneMind, photos in progress.');
    expect(discLabel('calm')).toBe('OneMind. All calm.');
  });

  it('Night dims the whole disc to 70 percent', () => {
    expect(discOpacity('night')).toBe(0.7);
    expect(discOpacity('omni')).toBe(1);
    expect(discOpacity(undefined)).toBe(1);
  });
});

describe('gestures', () => {
  it('a tap opens the sheet, and closes it when it is open', () => {
    expect(discAction('tap', 'calm', false, false)).toBe('open-sheet');
    expect(discAction('tap', 'calm', true, false)).toBe('close-sheet');
  });

  it('a tap while Legacy speaks silences the audio only', () => {
    expect(discAction('tap', 'answering', false, true)).toBe('silence');
  });

  it('a hold talks, except while Stopped or Not reachable, where it opens that state sheet', () => {
    expect(discAction('hold', 'calm', false, false)).toBe('talk');
    expect(discAction('hold', 'waits', false, false)).toBe('talk');
    expect(discAction('hold', 'stopped', false, false)).toBe('state-sheet');
    expect(discAction('hold', 'not-reachable', false, false)).toBe('state-sheet');
  });

  it('no gesture in any state can approve, stop or resume anything', () => {
    const allowed = new Set(['open-sheet', 'close-sheet', 'talk', 'silence', 'state-sheet']);
    for (const s of DISC_PRIORITY) for (const g of ['tap', 'hold'] as const) for (const open of [true, false]) for (const sp of [true, false]) {
      expect(allowed.has(discAction(g, s, open, sp))).toBe(true);
    }
  });
});
