// SPDX-License-Identifier: Apache-2.0
import { lazy, Suspense, useRef, useState } from 'react';
import type { BuiltinRecordPresentation } from '../BuiltinAppScreen';
import type { BuiltinRecord } from '../registry';
import { BOARD_LIMIT, decodeScene, EMPTY_BOARD } from './scene';

const BoardCanvas = lazy(() => {
  const host = window as Window & { EXCALIDRAW_ASSET_PATH?: string };
  host.EXCALIDRAW_ASSET_PATH = new URL('/boards-assets/', window.location.origin).href;
  return import('./BoardCanvas');
});

function BoardBody({ record }: { record: BuiltinRecord }) {
  const initialData = decodeScene(record.body);
  if (!initialData) return <p role="alert">This board could not be loaded.</p>;
  return <Suspense fallback={<p role="status">Loading board…</p>}>
    <BoardCanvas key={record.version} initialData={initialData} />
  </Suspense>;
}

function BoardField({ id, record }: { id: string; record?: BuiltinRecord }) {
  const initial = record?.body ?? EMPTY_BOARD;
  const initialData = decodeScene(initial);
  const input = useRef<HTMLInputElement>(null);
  const [tooLarge, setTooLarge] = useState(initial.length > BOARD_LIMIT);
  if (!initialData) return <p role="alert">This board could not be loaded for editing.</p>;
  return <>
    <input type="hidden" id={id} ref={input} name="body" defaultValue={initial} />
    <p>Draw on the board and select Save board to keep a version on this box.</p>
    {tooLarge && <p role="alert">This board exceeds the size limit. Remove elements to save it.</p>}
    <Suspense fallback={<p role="status">Loading drawing tools…</p>}>
      <BoardCanvas initialData={initialData} onEdit={(body) => {
        if (input.current) input.current.value = body;
        setTooLarge(body.length > BOARD_LIMIT);
      }} />
    </Suspense>
  </>;
}

function encodeBody(fields: FormData): string {
  const body = fields.get('body');
  if (typeof body !== 'string' || !decodeScene(body)) throw new Error('The board could not be loaded.');
  if (body.length > BOARD_LIMIT) throw new Error('This board exceeds the size limit. Remove elements and retry.');
  return body;
}

function BoardRevision({ record }: { record: BuiltinRecord }) {
  const elements = decodeScene(record.body)?.elements?.length;
  return <p>{elements === undefined ? 'This version could not be read.' : `${elements} drawing element(s)`}</p>;
}

function boardLine(record: BuiltinRecord) {
  const n = decodeScene(record.body)?.elements?.length;
  return n === undefined ? 'This board could not be read' : n === 0 ? 'Empty board' : `${n} drawing element${n === 1 ? '' : 's'}`;
}

export default { label: 'board', titleLabel: 'Board name', layout: 'grid', subtitle: boardLine,
  empty: { icon: 'apps', title: 'No boards yet', hint: 'A board is a whiteboard for sketches, diagrams and plans. Every save keeps an earlier version you can look back at.', action: 'Start your first board' }, Body: BoardBody, BodyField: BoardField, encodeBody,
  HistoryBody: BoardRevision } satisfies BuiltinRecordPresentation;
