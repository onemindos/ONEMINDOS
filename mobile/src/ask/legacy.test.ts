// SPDX-License-Identifier: Apache-2.0
import { applyEvent, askFailure, emptyAnswer, takeLines, transcriptFromNote, type LegacyEvent } from './legacy';

describe('Legacy stream', () => {
  it('folds sources, text, an approval and done into one answer', () => {
    let m = emptyAnswer('a');
    const events: LegacyEvent[] = [
      { type: 'sources', sources: ['Alerts'] }, { type: 'text', text: 'Two ' }, { type: 'text', text: 'alerts.' },
      { type: 'approval', action_id: 'act-1', state: 'awaiting_approval' }, { type: 'done', conversation_id: 'c' },
    ];
    for (const e of events) m = applyEvent(m, e);
    expect(m).toMatchObject({ text: 'Two alerts.', sources: ['Alerts'], streaming: false, approvals: [{ actionId: 'act-1' }] });
  });

  it('keeps what was said when the box reports an error', () => {
    const m = applyEvent(applyEvent(emptyAnswer('a'), { type: 'text', text: 'Part' }), { type: 'error', message: 'No model' });
    expect(m).toMatchObject({ text: 'Part', error: 'No model', streaming: false });
  });

  it('waits for a whole line and skips a broken one', () => {
    const a = takeLines('', '{"type":"text","text":"a"}\n{"type":"te');
    expect(a.events).toHaveLength(1);
    const b = takeLines(a.pending, 'xt","text":"b"}\nnot json\n');
    expect(b.events).toEqual([{ type: 'text', text: 'b' }]);
  });

  it('undoes the Recorder note quoting', () => {
    expect(transcriptFromNote('> is the door \\(front\\) shut\n> tonight\n\nFlag\n\n[Play recording](/apps/recorder?file=x.m4a)')).toBe('is the door (front) shut tonight');
    expect(transcriptFromNote('Saved without transcription.')).toBe('');
  });

  it('says plainly when Legacy has no model', () => {
    expect(askFailure(503, 'unavailable')).toMatch(/not set up/);
    expect(askFailure(undefined, undefined)).toMatch(/could not be reached/);
  });
});
