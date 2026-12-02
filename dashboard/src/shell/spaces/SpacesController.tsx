// SPDX-License-Identifier: Apache-2.0
import { createContext, useContext, type ReactNode } from 'react';
import { useGateway } from '../../lib/gateway';
import { useSignedIn } from '../../session';
import { useSpacesPreview } from '../spacesPreview';
import { SpaceDisplayContext } from '../spaceDisplay';
import { SpacesInfoContext } from '../spacesInfo';
import { panelScreen } from './model';
import { useSpaces } from './useSpaces';

const Context = createContext<ReturnType<typeof useSpaces> | null>(null);
export const useOptionalSpacesController = () => useContext(Context);
export function useSpacesController() {
  const value = useOptionalSpacesController();
  if (!value) throw new Error('SpacesController is missing');
  return value;
}

/** The desktop's Spaces document, or null on a screen outside the desktop shell. */
export function useOptionalSpacesController() {
  return useContext(Context);
}

export function SpacesController({ children }: { children: ReactNode }) {
  const { enabled } = useSpacesPreview();
  const { token, mock } = useSignedIn();
  const sdk = useGateway(token);
  const store = useSpaces(enabled && !mock ? sdk.me.spaces : undefined);
  // Without a hub document (preview off, or no hub storage) an enclosing provider keeps its say.
  const outerName = useContext(SpaceDisplayContext);
  const outerInfo = useContext(SpacesInfoContext);
  const space = store.doc?.spaces.find(item => item.id === store.doc?.active_space_id);
  const info = space && store.doc ? {
    name: space.name,
    panels: space.slots.map(slot => {
      const id = slot.tabs[slot.active_tab];
      return id ? panelScreen(id)?.title ?? id : 'Unknown panel';
    }),
    spaces: store.doc.spaces.map(({ id, name }) => ({ id, name })),
  } : null;
  return <Context.Provider value={store}>
    <SpaceDisplayContext.Provider value={info?.name ?? outerName}>
      <SpacesInfoContext.Provider value={info ?? outerInfo}>{children}</SpacesInfoContext.Provider>
    </SpaceDisplayContext.Provider>
  </Context.Provider>;
}
