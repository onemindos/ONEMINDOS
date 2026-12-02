// SPDX-License-Identifier: Apache-2.0
// What a transcript may become. A spoken line goes through the same resolver as a typed one
// (`resolveRun`), so it can only open a screen or start the reviewed request that waits in
// Approvals. It can never approve: words that mean "approve" are refused here, and the gateway
// refuses an approval that says it came by voice (actions.approve, reason approval_not_by_voice).
import type { PaletteCommand } from '@onemind/ui';
import { resolveRun, type RunResolution, type WaitingRequest } from '../RunBar';

export type SpokenResolution = RunResolution | { kind: 'refused' };

/** Words a person says around a command that are not part of it. */
const FILLER = new Set(['now', 'please', 'the', 'a', 'hey', 'onemind', 'just', 'can', 'you', 'could', 'would', 'to']);
/** Saying these never decides anything. */
const DECISIONS = /\b(approve|approved|approving|deny|denied|confirm|confirmed|accept|allow|authori[sz]e|yes|okay|ok|go ahead)\b/;

/** `Restart Nextcloud now.` becomes `restart nextcloud`. */
export function cleanSpoken(text: string): string {
  const words = text.toLowerCase().replace(/[^\p{L}\p{N}\s]/gu, ' ').split(/\s+/).filter(Boolean);
  return words.filter((w) => !FILLER.has(w)).join(' ');
}

export function resolveSpoken(text: string, commands: readonly PaletteCommand[], waiting: readonly WaitingRequest[]): SpokenResolution {
  const line = cleanSpoken(text);
  if (DECISIONS.test(line)) return { kind: 'refused' };
  // "open nodes" names a screen "Nodes": try the line without a leading verb first, then as said.
  const bare = line.replace(/^(open|go|show|switch|take me)( me)?( to)?\s+/, '');
  const first = bare !== line ? resolveRun(bare, commands, waiting) : { kind: 'none' as const };
  return first.kind === 'none' ? resolveRun(line, commands, waiting) : first;
}

/** The titles the box hears for: handed to Whisper as a prompt so "Nextcloud" is not "next cloud". */
export function promptLabels(commands: readonly PaletteCommand[]): string[] {
  const seen = new Set<string>();
  for (const c of commands) if (c.group !== 'Approvals' && c.title.trim()) seen.add(c.title.trim().slice(0, 80));
  return [...seen].slice(0, 200);
}
