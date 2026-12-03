// SPDX-License-Identifier: Apache-2.0
import { DefaultSidebar, Excalidraw, MainMenu } from '@excalidraw/excalidraw';
import type { MouseEvent } from 'react';
import type { ExcalidrawInitialDataState } from '@excalidraw/excalidraw/types';
import '@excalidraw/excalidraw/index.css';
import './boards.css';
import { encodeScene } from './scene';

function blockExternalNavigation(event: MouseEvent<HTMLElement>) {
  const link = event.target instanceof Element && event.target.closest('a[href]');
  if (link instanceof HTMLAnchorElement && link.origin !== window.location.origin) {
    event.preventDefault();
    event.stopPropagation();
  }
}

export default function BoardCanvas({ initialData, onEdit }: {
  initialData: ExcalidrawInitialDataState;
  onEdit?: (body: string) => void;
}) {
  return <div className="board-canvas" aria-label={onEdit ? 'Board drawing editor' : 'Saved drawing'}
    onClickCapture={blockExternalNavigation} onAuxClickCapture={blockExternalNavigation}
    onDropCapture={(event) => {
      if (!event.dataTransfer.files.length) return;
      event.preventDefault();
      event.stopPropagation();
    }}>
    <Excalidraw
      initialData={initialData}
      viewModeEnabled={!onEdit}
      aiEnabled={false}
      validateEmbeddable={false}
      onLinkOpen={(_, event) => event.preventDefault()}
      onPaste={(data) => !Object.keys(data.files ?? {}).length && !data.mixedContent?.some(({ type }) => type === 'imageUrl')
        && !data.elements?.some(({ type }) => type === 'iframe' || type === 'embeddable' || type === 'image')}
      onChange={onEdit ? (elements, state) => onEdit(encodeScene(elements, state.viewBackgroundColor)) : undefined}
      UIOptions={{ tools: { image: false }, canvasActions: {
        export: false, loadScene: false, saveToActiveFile: false, saveAsImage: false,
      } }}
    >
      <DefaultSidebar.Trigger hidden />
      <MainMenu><MainMenu.DefaultItems.ClearCanvas /></MainMenu>
    </Excalidraw>
  </div>;
}
