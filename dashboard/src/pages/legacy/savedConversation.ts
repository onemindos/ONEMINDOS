// SPDX-License-Identifier: Apache-2.0
import type { BuiltinRecord } from '../../apps/registry';

export type Exchange = {
  key: string;
  prompt: string;
  reply: string;
  sources: string[];
  references: Record<string, string>[];
  approvals: string[];
  carried?: boolean;
  error?: string;
  stopped?: boolean;
};

export type SavedConversation = { id: string; place: string; rows: Exchange[] };

export function isSavedChat(record: BuiltinRecord) {
  return record.kind === 'conversation' && record.tags?.includes('legacy-chat');
}

function object(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {};
}

export function readSavedChat(record: BuiltinRecord): SavedConversation | undefined {
  if (!isSavedChat(record)) return undefined;
  let data: Record<string, unknown>;
  try { data = object(JSON.parse(record.body ?? '')); }
  catch { return undefined; }
  if (!Array.isArray(data.turns) || data.turns.length === 0) return undefined;
  const rows: Exchange[] = [];
  const keys = new Set<string>();
  for (const [index, entry] of data.turns.entries()) {
    const { key, input, answer, sources, references, approvals } = object(entry);
    const { prompt } = object(input);
    if (typeof key !== 'string' || typeof prompt !== 'string' || typeof answer !== 'string' || keys.has(key)) return undefined;
    keys.add(key);
    rows.push({
      key, prompt, reply: answer,
      sources: Array.isArray(sources) ? sources.filter((value): value is string => typeof value === 'string') : [],
      references: Array.isArray(references) ? references.map(ref => Object.fromEntries(
        Object.entries(object(ref)).filter((entry): entry is [string, string] => typeof entry[1] === 'string'),
      )) : [],
      approvals: Array.isArray(approvals) ? approvals.flatMap(ref => {
        const { action_id } = object(ref);
        return typeof action_id === 'string' ? [action_id] : [];
      }) : [],
      carried: index === 0 && Boolean(data.carried),
    });
  }
  return { id: record.id, place: record.place_id ?? '', rows };
}
