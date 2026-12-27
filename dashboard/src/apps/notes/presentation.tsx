// SPDX-License-Identifier: Apache-2.0
import type { BuiltinRecordPresentation } from '../BuiltinAppScreen';
import { NotesLayout } from './NotesLayout';

const presentation: BuiltinRecordPresentation = {
  label: 'note',
  Layout: NotesLayout,
  empty: { icon: 'apps', title: 'No notes yet', hint: 'Notes are written in Markdown and kept on this box. Link one to a place or add tags to find it later.', action: 'Write your first note' },
};

export default presentation;
