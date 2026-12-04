// SPDX-License-Identifier: Apache-2.0
// P4: the rules of the talk view, as plain functions so they are tested without a phone. Voice and gestures only ever
// ask or silence. They never approve and never stop: approve words are refused, and Stop words open the Stop sheet,
// where a person holds to confirm (C9).

/** Slide this far (dp) up to lock hands-free, or left to cancel. */
export const LOCK_DISTANCE = 72;
export const CANCEL_DISTANCE = 72;

export type HoldIntent = 'hold' | 'lock' | 'cancel';

/** Where the finger is, relative to where it touched the disc. Up locks, left cancels, whichever is further wins. */
export function holdIntent(dx: number, dy: number): HoldIntent {
  const up = -dy >= LOCK_DISTANCE;
  const left = -dx >= CANCEL_DISTANCE;
  if (up && left) return -dy >= -dx ? 'lock' : 'cancel';
  return up ? 'lock' : left ? 'cancel' : 'hold';
}

export type SpokenKind = 'ask' | 'quiet' | 'stop' | 'approve';

const QUIET = /^(stop|quiet|be quiet|silence|enough|shush|hush|stop talking|stop it)$/;
// A Stop word aimed at something ("stop the pump", "emergency stop", "shut down the barn") is a request for the Stop sheet.
const STOP = /\b(stop|halt|emergency|e-?stop|shut ?(it )?(down|off)|kill (the )?power|cut (the )?power)\b/;
const APPROVE = /^(yes|yeah|yep|approve|approved|approve it|i approve|confirm|confirmed|go ahead|do it|accept|ok|okay|sure|allow|allow it|proceed)\b/;

const plain = (words: string) => words.toLowerCase().replace(/[.,!?'’"]/g, '').replace(/\s+/g, ' ').trim();

/**
 * What the words mean to the phone. "stop" or "quiet" alone silences Legacy's voice (audio only). "stop the pump" opens
 * the Stop sheet. Words of approval are never sent anywhere as an approval.
 */
export function classifySpoken(words: string): SpokenKind {
  const w = plain(words);
  if (QUIET.test(w)) return 'quiet';
  if (STOP.test(w)) return 'stop';
  if (APPROVE.test(w)) return 'approve';
  return 'ask';
}

export const SAY = {
  stop: "I can't stop things by voice. Here is Stop: hold to confirm.",
  approve: "Saying yes never approves anything. Review it under Needs you and approve it there.",
  noSpeech: 'Voice needs the box\'s speech engine. The owner can set it up on the box.',
  noModel: 'Legacy is not set up on this box yet: it needs an on-box model.',
  noVoice: 'The box has no voice engine set up, so answers stay as text.',
  unreachable: 'Legacy runs on your box, and it is not reachable.',
} as const;

/** A conversation holds this many turns on the box. The 6th turn starts a linked conversation with a recap. */
export const TURN_CAP = 5;

export interface TurnBody {
  prompt: string;
  intent: 'chat';
  conversation_id: string | null;
  continue_from?: string;
  timezone: string;
  allow_action_request: boolean;
}

/** The request for the next turn: reopen the conversation, or, at the cap, carry it into a new one. */
export function nextTurnBody(prompt: string, conversationId: string | undefined, turnsUsed: number, timezone: string, forceCarry = false): TurnBody {
  const carry = !!conversationId && (turnsUsed >= TURN_CAP || forceCarry);
  return {
    prompt, intent: 'chat', timezone, allow_action_request: true,
    conversation_id: carry ? null : conversationId ?? null,
    ...(carry ? { continue_from: conversationId } : {}),
  };
}

/** The box says a full conversation needs another one (409). The phone then carries on instead of stopping. */
export function isConversationFull(status: number | undefined, message: string | undefined): boolean {
  return status === 409 && /start another legacy conversation/i.test(message ?? '');
}

/** Only an answer to a spoken question is read aloud. Typed questions get text. */
export function shouldSpeak(spoken: boolean, answer: string, voiceOn: boolean): boolean {
  return spoken && voiceOn && answer.trim().length > 0;
}

/** Plain text for the voice: no Markdown marks, links or code fences, capped so one answer is not a lecture. */
export function speakable(text: string, limit = 1200): string {
  const t = text
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/[*_`#>]+/g, '')
    .replace(/\s+/g, ' ')
    .trim();
  if (t.length <= limit) return t;
  const cut = t.slice(0, limit);
  const end = Math.max(cut.lastIndexOf('. '), cut.lastIndexOf('? '), cut.lastIndexOf('! '));
  return (end > limit / 2 ? cut.slice(0, end + 1) : cut).trim();
}

/** The label a screen reader hears for the disc in each moment. */
export function discLabel(state: 'idle' | 'listening' | 'locked' | 'transcribing' | 'answering' | 'speaking' | 'off'): string {
  switch (state) {
    case 'listening': return 'Listening. Release to send. Slide up to lock, slide left to cancel.';
    case 'locked': return 'Listening, locked. Tap to send.';
    case 'transcribing': return 'The box is turning your words into text.';
    case 'answering': return 'Legacy is answering.';
    case 'speaking': return 'Legacy is speaking. Tap to silence.';
    case 'off': return 'Talking is off on this box.';
    default: return 'Hold to talk.';
  }
}
