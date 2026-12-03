// SPDX-License-Identifier: Apache-2.0
// The OneMind disc: eight states in one fixed priority, the same words and order as the Mac bar and the phone
// (desktop/src-tauri/src/disc.rs, research/ONEMIND-EXPERIENCE.md §2.1). Founder decision 2026-12-02: no numbers on
// the disc. Pure functions: what the box reported in, one state out.

export const DISC_STATES = ['stopped', 'unreachable', 'listening', 'answering', 'waiting', 'working', 'moving', 'calm'] as const;
export type DiscState = (typeof DISC_STATES)[number];

export interface DiscSignals {
  /** The agent kill switch is on (`GET /v1/agents/kill-switch`). */
  stopped: boolean;
  /** The box answered its latest read. */
  reachable: boolean;
  listening?: boolean;
  answering?: boolean;
  /** A decision or a serious alert waits for the person. */
  waiting: boolean;
  /** Not reported by the box yet (no presence summary, task X1): never set from a guess. */
  working?: boolean;
  moving?: boolean;
}

/** The first state, in priority order, that applies. */
export function pickDisc(s: DiscSignals): DiscState {
  if (s.stopped) return 'stopped';
  if (!s.reachable) return 'unreachable';
  if (s.listening) return 'listening';
  if (s.answering) return 'answering';
  if (s.waiting) return 'waiting';
  if (s.working) return 'working';
  if (s.moving) return 'moving';
  return 'calm';
}

/** The short word shown when motion is reduced, and next to the large disc. */
export const DISC_WORD: Record<DiscState, string> = {
  stopped: 'Stopped', unreachable: 'Offline', listening: 'Listening', answering: 'Answering',
  waiting: 'Waiting', working: 'Working', moving: 'Moving in', calm: 'Calm',
};

/** What a screen reader says. */
export const DISC_READER: Record<DiscState, string> = {
  stopped: 'OneMind. Stopped. AI agents are refused until you resume.',
  unreachable: 'OneMind. Box not reachable.',
  listening: 'Listening. Release to send.',
  answering: 'Legacy is answering.',
  waiting: 'OneMind. Decisions are waiting.',
  working: 'OneMind. AI is working.',
  moving: 'OneMind. Moving in.',
  calm: 'OneMind. All calm.',
};

/** A plain sentence with no names and no counts, safe on a wall screen where others walk past. */
export const DISC_SENTENCE: Record<DiscState, string> = {
  stopped: 'AI is stopped.',
  unreachable: 'The box is not reachable.',
  listening: 'Listening.',
  answering: 'Answering.',
  waiting: 'Something is waiting for you.',
  working: 'AI is working.',
  moving: 'Moving your things in.',
  calm: 'All calm.',
};
