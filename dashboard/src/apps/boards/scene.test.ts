// SPDX-License-Identifier: Apache-2.0
import type { ExcalidrawElement } from '@excalidraw/excalidraw/element/types';
import { decodeScene, EMPTY_BOARD, encodeScene } from './scene';

function element(type: string, extra: object = {}) {
  return { type, id: type, x: 0, y: 10, width: 40, height: 40, angle: 0, ...extra } as ExcalidrawElement;
}

it('stores open Excalidraw scenes with local vector elements only', () => {
  const body = encodeScene([element('rectangle', { link: 'https://example.invalid', customData: { payload: 'external' } }),
    element('text'), element('iframe'), element('image'), element('ellipse', { isDeleted: true })], '#ffcc33');
  const scene = JSON.parse(body);
  expect(scene).toMatchObject({ type: 'excalidraw', version: 2, appState: { viewBackgroundColor: '#ffcc33' }, files: {} });
  expect(scene.elements.map((e: ExcalidrawElement) => e.type)).toEqual(['rectangle', 'text']);
  expect(scene.elements[0]).toMatchObject({ link: null });
  expect(scene.elements[0]).not.toHaveProperty('customData');
  expect(decodeScene(body)?.elements).toHaveLength(2);
});

it('loads a blank scene and blocks malformed scenes or remote background values', () => {
  expect(decodeScene(EMPTY_BOARD)?.elements).toEqual([]);
  expect(decodeScene('invalid')).toBeUndefined();
  expect(decodeScene('{"type":"excalidraw","version":2,"elements":[null]}')).toBeUndefined();
  expect(decodeScene(encodeScene([], 'url(https://example.invalid)'))?.appState?.viewBackgroundColor).toBe('#ffffff');
});
