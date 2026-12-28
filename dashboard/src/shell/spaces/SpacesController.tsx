// SPDX-License-Identifier: Apache-2.0
import { getAppIdentity } from '@onemind/ui';
import { useContext, type ReactNode } from 'react';
import { SpacesStoreContext, useSpacesDesktop } from '../spacesDesktop';
import { SpaceDisplayContext } from '../spaceDisplay';
import { SpacesInfoContext } from '../spacesInfo';
import { panelScreen } from './model';

/** The desktop's Spaces document, or null on a screen outside the desktop shell. */
export const useOptionalSpacesController = () => useContext(SpacesStoreContext);
export function useSpacesController() {
  const value = useOptionalSpacesController();
  if (!value) throw new Error('SpacesController is missing');
  return value;
}

export function SpacesController({ children }: { children: ReactNode }) {
  const { enabled } = useSpacesDesktop();
  const store = useOptionalSpacesController();
  // Without a hub document (classic desktop, or no hub storage) an enclosing provider keeps its say.
  const outerName = useContext(SpaceDisplayContext);
  const outerInfo = useContext(SpacesInfoContext);
  const doc = enabled ? store?.doc : undefined;
  const space = doc?.spaces.find(item => item.id === doc.active_space_id);
  const info = space && doc ? {
    name: space.name,
    panels: space.slots.map(slot => {
      const id = slot.tabs[slot.active_tab];
      return id ? getAppIdentity(id)?.name ?? panelScreen(id)?.title ?? id : 'Unknown panel';
    }),
    spaces: doc.spaces.map(({ id, name }) => ({ id, name })),
  } : null;
  return <SpaceDisplayContext.Provider value={info?.name ?? outerName}>
    <SpacesInfoContext.Provider value={info ?? outerInfo}>{children}</SpacesInfoContext.Provider>
  </SpaceDisplayContext.Provider>;
}
