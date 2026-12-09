// SPDX-License-Identifier: Apache-2.0
import { createContext, type ReactNode } from 'react';

/**
 * What the menu bar hands to the quick-settings panel: the places and facts that used to crowd the bar (the mode,
 * the current space, Spaces, Ask, Search, Voice, the mesh and the power state). The bar keeps the time, the
 * network, the alerts and approvals, STOP and the person.
 */
export const QuickExtraContext = createContext<ReactNode>(null);
