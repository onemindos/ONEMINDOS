// SPDX-License-Identifier: Apache-2.0
// The Ask tab's pure logic (E5): fold the Legacy chat stream into messages, read the stream's lines, and pull the
// spoken words out of the note the box's speech engine writes. No network and no phone parts here, so it is tested alone.
import type { LegacyTurnEvent } from '@onemind/sdk';

export type LegacyEvent = LegacyTurnEvent;

export interface LegacyApproval {
  actionId: string;
  state: string;
}

export interface ChatMessage {
  id: string;
  role: 'you' | 'legacy';
  text: string;
  /** Names of the panels and records the answer used (the box sends them first, before any text). */
  sources: string[];
  references: Record<string, string>[];
  /** Requests Legacy raised. They wait in Needs you; nothing here changes the box. */
  approvals: LegacyApproval[];
  error?: string;
  streaming?: boolean;
  /** Set on the first answer of a carried-over conversation: the box's recap of the earlier one. */
  carriedRecap?: string;
  /** The question was spoken, so the answer may be read aloud. */
  spoken?: boolean;
}

export function userMessage(id: string, text: string): ChatMessage {
  return { id, role: 'you', text, sources: [], references: [], approvals: [] };
}

export function emptyAnswer(id: string): ChatMessage {
  return { id, role: 'legacy', text: '', sources: [], references: [], approvals: [], streaming: true };
}

/** One stream event applied to the answer being written. `done` ends the turn; `error` keeps what was said so far. */
export function applyEvent(msg: ChatMessage, e: LegacyEvent): ChatMessage {
  switch (e.type) {
    case 'sources':
      return { ...msg, sources: e.sources ?? [], references: e.references ?? [] };
    case 'text':
      return { ...msg, text: msg.text + (e.text ?? '') };
    case 'carried':
      return { ...msg, carriedRecap: e.text ?? '' };
    case 'approval':
      return e.action_id ? { ...msg, approvals: [...msg.approvals, { actionId: e.action_id, state: e.state ?? 'awaiting_approval' }] } : msg;
    case 'error':
      return { ...msg, streaming: false, error: e.message ?? 'Legacy could not finish this answer.' };
    case 'done':
      return { ...msg, streaming: false };
    default:
      return msg;
  }
}

/** Splits a growing text into whole JSON lines; the rest stays pending until its newline arrives. */
export function takeLines(pending: string, chunk: string): { events: LegacyEvent[]; pending: string } {
  const lines = (pending + chunk).split('\n');
  const rest = lines.pop() ?? '';
  const events: LegacyEvent[] = [];
  for (const line of lines) {
    if (!line.trim()) continue;
    try {
      const v = JSON.parse(line) as LegacyEvent;
      if (v && typeof v === 'object' && typeof v.type === 'string') events.push(v);
    } catch {
      // A broken line is skipped; the answer so far still shows.
    }
  }
  return { events, pending: rest };
}

/**
 * The Recorder app saves a transcript as a note: each spoken line quoted with "> " and Markdown characters
 * escaped, then the play link. Undo that to get the plain words back.
 */
export function transcriptFromNote(body: string): string {
  const lines = body.split('\n').filter((l) => l.startsWith('> ')).map((l) => l.slice(2).replace(/\\([\\`*_{}[\]()<>])/g, '$1'));
  return lines.join(' ').trim();
}

/** The answer text for a refused or failed turn, in plain words. */
export function askFailure(status: number | undefined, code: string | undefined): string {
  if (status === 503 || code === 'unavailable') return 'Legacy is not set up on this box yet: it needs an on-box model. Nothing was sent anywhere else.';
  if (status === 403) return 'Your sign-in may not ask Legacy.';
  if (status === 409) return 'Legacy is still answering the last question. Try again in a moment.';
  return 'Legacy could not be reached. Check your connection to the box and try again.';
}
