// SPDX-License-Identifier: Apache-2.0
// Saved Legacy conversations. Live chat, agents, teams and runs are on the Legacy screen; this is the written record
// of conversations a person keeps on the box (the "Saved" tab there opens it).
import { Link } from 'react-router';
import type { BuiltinRecordPresentation } from '../BuiltinAppScreen';
import type { BuiltinRecord } from '../registry';
import { previewLine } from '../preview';
import { isSavedChat, readSavedChat } from '../../pages/legacy/savedConversation';

function HistoryBody({ record }: { record: BuiltinRecord }) {
  if (!isSavedChat(record)) return <p style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{record.body}</p>;
  const chat = readSavedChat(record);
  if (!chat) return <p role="alert">This conversation could not be read.</p>;
  return <ol>{chat.rows.map(row => <li key={row.key}>
    <p><strong>You</strong> {row.prompt}</p>
    <p><strong>Legacy</strong> {row.reply}</p>
  </li>)}</ol>;
}

function ConversationBody({ record }: { record: BuiltinRecord }) {
  return <>
    {isSavedChat(record) && <Link to={`/apps/legacy?conversation=${encodeURIComponent(record.id)}`}>Open in chat</Link>}
    <HistoryBody record={record} />
  </>;
}

const presentation: BuiltinRecordPresentation = {
  label: 'conversation',
  subtitle: (record) => previewLine(isSavedChat(record) ? readSavedChat(record)?.rows[0]?.prompt ?? '' : record.body),
  Body: ConversationBody,
  HistoryBody,
  empty: { icon: 'agent', title: 'No saved conversations yet',
    hint: 'Write down a conversation with Legacy to keep it on this box. You can share it with a role or an AI agent later.',
    action: 'Save your first conversation' },
};
export default presentation;
