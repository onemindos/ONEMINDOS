// SPDX-License-Identifier: Apache-2.0
// Saved Legacy conversations. Live chat, agents, teams and runs are on the Legacy screen; this is the written record
// of conversations a person keeps on the box (the "Saved" tab there opens it).
import type { BuiltinRecordPresentation } from '../BuiltinAppScreen';
import { previewLine } from '../preview';

const presentation: BuiltinRecordPresentation = {
  label: 'conversation',
  subtitle: (record) => previewLine(record.body),
  empty: { icon: 'agent', title: 'No saved conversations yet',
    hint: 'Write down a conversation with Legacy to keep it on this box. You can share it with a role or an AI agent later.',
    action: 'Save your first conversation' },
};
export default presentation;
