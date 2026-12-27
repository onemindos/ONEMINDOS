// SPDX-License-Identifier: Apache-2.0
import { KEYMAP, matches } from '../../shell/keys/keymap';

type NotesKey = 'notes-new' | 'notes-find' | 'notes-save' | 'notes-bold' | 'notes-italic';
const entry = (id: NotesKey) => KEYMAP.find((one) => one.id === id)!;
/** Notes binds its keys on its own window, so they do nothing while another window is in use. */
export const isKey = (id: NotesKey, e: KeyboardEvent) => matches(entry(id), e);
/** A button's tip with its key, for example "Bold (Ctrl/⌘ B)". */
export const tip = (label: string, id: NotesKey) => `${label} (${entry(id).keys})`;
