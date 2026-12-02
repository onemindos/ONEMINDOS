// SPDX-License-Identifier: Apache-2.0
import type { ExcalidrawElement } from '@excalidraw/excalidraw/element/types';
import type { ExcalidrawInitialDataState } from '@excalidraw/excalidraw/types';

const TYPES = new Set(['rectangle', 'diamond', 'ellipse', 'arrow', 'line', 'freedraw', 'text', 'frame']);
const COLOR = /^(#(?:[0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})|transparent)$/i;
export const BOARD_LIMIT = 65_536;
export const EMPTY_BOARD = encodeScene([], '#ffffff');

export function localElements(elements: readonly ExcalidrawElement[]) {
  return elements.filter((element) => TYPES.has(element.type) && !element.isDeleted)
    .map((element) => ({ ...element, customData: undefined, link: null }));
}

export function encodeScene(elements: readonly ExcalidrawElement[], background: string) {
  return JSON.stringify({
    type: 'excalidraw', version: 2, source: 'OneMind Boards',
    elements: localElements(elements),
    appState: { viewBackgroundColor: COLOR.test(background) ? background : '#ffffff' },
    files: {},
  });
}

export function decodeScene(body: string): ExcalidrawInitialDataState | undefined {
  try {
    const scene: unknown = JSON.parse(body);
    if (!scene || typeof scene !== 'object' || !('type' in scene) || scene.type !== 'excalidraw'
      || !('version' in scene) || scene.version !== 2 || !('elements' in scene) || !Array.isArray(scene.elements)
      || scene.elements.some((element: unknown) => !element || typeof element !== 'object')) return undefined;
    const appState = 'appState' in scene ? scene.appState : null;
    const background = appState && typeof appState === 'object' && 'viewBackgroundColor' in appState
      ? appState.viewBackgroundColor : undefined;
    return {
      elements: localElements(scene.elements as ExcalidrawElement[]),
      appState: { viewBackgroundColor: typeof background === 'string' && COLOR.test(background) ? background : '#ffffff' },
      scrollToContent: true,
    };
  } catch {
    return undefined;
  }
}
