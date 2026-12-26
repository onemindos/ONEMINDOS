// SPDX-License-Identifier: Apache-2.0
// Text that was not saved when its page went away without a question: another Space, the screen lock, a window that
// made room for others. It waits in this tab's memory, per person, and is there again when the note is opened.
import type { BuiltinRecord, RecordInput } from '../registry';

/** `record` is the version the text was written over; absent for a new note. */
export interface Kept { fields: Required<RecordInput>; record?: BuiltinRecord }
const texts = new Map<string, Kept & { person: string }>();
const keyOf = (person: string, note?: string) => JSON.stringify([person, note ?? '']);

export const keep = (person: string, text: Kept) => { texts.set(keyOf(person, text.record?.id), { ...text, person }); };
export const keptText = (person: string, note?: string): Kept | undefined => texts.get(keyOf(person, note));
export const forget = (person: string, note?: string) => { texts.delete(keyOf(person, note)); };
/** The saved notes with text that waits, for a line above the list. */
export const keptNotes = (person: string): BuiltinRecord[] => [...texts.values()].flatMap((one) => (one.person === person && one.record ? [one.record] : []));
