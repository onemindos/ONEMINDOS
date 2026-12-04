// SPDX-License-Identifier: Apache-2.0
// P1: the living OneMind disc (research/ONEMIND-EXPERIENCE.md section 2.1). The disc always shows exactly one of
// eight states, chosen by a fixed priority, so a person learns it once. It never shows a number: counts live in
// the Inbox badge. This file is pure (no React, no network), so the priority and the words are tested directly.

export type DiscState = 'stopped' | 'not-reachable' | 'listening' | 'answering' | 'waits' | 'ai-working' | 'moving-in' | 'calm';

/** Highest priority first. Stopped always wins, Calm is what is left. */
export const DISC_PRIORITY: readonly DiscState[] = [
  'stopped', 'not-reachable', 'listening', 'answering', 'waits', 'ai-working', 'moving-in', 'calm',
];

/** The hub's modes (C10). Only Omni, Night and Focus change how the disc looks. */
export type DiscMode = 'calm' | 'focus' | 'away' | 'night' | 'ops' | 'omni';

/** What the disc is drawn from. Every field is a real signal; an unknown one is simply false or absent. */
export interface DiscSignals {
  /** A Stop is active (a scoped Stop, or the AI agents kill switch). */
  stopActive: boolean;
  /** False only when the last read of the box failed to reach it. */
  reachable: boolean;
  /** The person is holding the disc to talk. */
  listening: boolean;
  /** Legacy is streaming an answer. */
  answering: boolean;
  /** At least one decision is waiting, or a serious alert is open. */
  waiting: boolean;
  /** At least one agent has work in flight. */
  aiWorking: boolean;
  /** A Move to OneMind job is running: 0..1 of items verified, or undefined when none runs. */
  movingIn?: number;
  mode?: DiscMode;
}

export const CALM_SIGNALS: DiscSignals = { stopActive: false, reachable: true, listening: false, answering: false, waiting: false, aiWorking: false };

/** The state to draw. Focus hides AI working and Moving in on the disc (they still show inside the sheet). */
export function discState(s: DiscSignals): DiscState {
  const focus = s.mode === 'focus';
  if (s.stopActive) return 'stopped';
  if (!s.reachable) return 'not-reachable';
  if (s.listening) return 'listening';
  if (s.answering) return 'answering';
  if (s.waiting) return 'waits';
  if (s.aiWorking && !focus) return 'ai-working';
  if (s.movingIn !== undefined && !focus) return 'moving-in';
  return 'calm';
}

/** The shape cue each state carries, so colour is never the only signal (and reduced motion still reads). */
export type ShapeCue = 'square-notch' | 'gap' | 'swelling' | 'travelling-arc' | 'dot' | 'dotted-ring' | 'partial-arc' | 'plain';
export type DiscTone = 'danger' | 'neutral' | 'accent' | 'warn' | 'agent';

interface Info {
  shape: ShapeCue;
  tone: DiscTone;
  /** The word under the disc when the OS asks for reduced motion (instead of "OneMind"). */
  word: string;
}

export const DISC_INFO: Record<DiscState, Info> = {
  stopped: { shape: 'square-notch', tone: 'danger', word: 'Stopped' },
  'not-reachable': { shape: 'gap', tone: 'neutral', word: 'Offline' },
  listening: { shape: 'swelling', tone: 'accent', word: 'Listening' },
  answering: { shape: 'travelling-arc', tone: 'accent', word: 'Answering' },
  waits: { shape: 'dot', tone: 'warn', word: 'Waiting' },
  'ai-working': { shape: 'dotted-ring', tone: 'agent', word: 'Working' },
  'moving-in': { shape: 'partial-arc', tone: 'accent', word: 'Moving in' },
  calm: { shape: 'plain', tone: 'neutral', word: 'OneMind' },
};

/** Facts the screen-reader sentence may quote; the screen never shows them as numbers. */
export interface DiscDetail {
  /** Which Stop, in the box's words ("Everything", "AI agents"). */
  stopLabel?: string;
  /** When the phone last heard from the box, already worded ("5m ago"). */
  lastSynced?: string;
  aiTasks?: number;
  /** What kind of move is running ("photos"). */
  movingKind?: string;
}

/** What a screen reader says for each state (the words are from the experience design). */
export function discLabel(state: DiscState, d: DiscDetail = {}): string {
  switch (state) {
    case 'stopped': return `OneMind. Stopped${d.stopLabel ? `: ${d.stopLabel}` : ''}. Resume is in the top bar.`;
    case 'not-reachable': return `OneMind. Box not reachable${d.lastSynced ? `, last synced ${d.lastSynced}` : ''}.`;
    case 'listening': return 'Listening. Release to send.';
    case 'answering': return 'Legacy is answering.';
    case 'waits': return 'OneMind. Decisions are waiting in Inbox.';
    case 'ai-working': return d.aiTasks && d.aiTasks > 1 ? `OneMind. AI is working on ${d.aiTasks} tasks.` : 'OneMind. AI is working on a task.';
    case 'moving-in': return `Moving to OneMind${d.movingKind ? `, ${d.movingKind}` : ''} in progress.`;
    case 'calm': return 'OneMind. All calm.';
  }
}

/** The label under the disc: "OneMind", or the state word when motion is reduced (the shape alone may be too subtle). */
export function discCaption(state: DiscState, reducedMotion: boolean): string {
  return reducedMotion ? DISC_INFO[state].word : 'OneMind';
}

/** Night dims the whole disc to 70 %. */
export function discOpacity(mode: DiscMode | undefined): number {
  return mode === 'night' ? 0.7 : 1;
}

/** Gestures that may never approve or stop anything: the disc only opens things and talks. */
export type DiscGesture = 'tap' | 'hold';
export type DiscAction = 'open-sheet' | 'close-sheet' | 'talk' | 'silence' | 'state-sheet';

/**
 * What a gesture does (section 2.2). Tap while Legacy speaks silences the audio only. Hold while Stopped or Not
 * reachable opens that state's own sheet instead of talking. Nothing here approves, stops or resumes.
 */
export function discAction(gesture: DiscGesture, state: DiscState, sheetOpen: boolean, speaking: boolean): DiscAction {
  if (gesture === 'hold') return state === 'stopped' || state === 'not-reachable' ? 'state-sheet' : 'talk';
  if (speaking) return 'silence';
  return sheetOpen ? 'close-sheet' : 'open-sheet';
}
