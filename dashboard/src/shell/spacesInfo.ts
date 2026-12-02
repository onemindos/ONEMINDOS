// SPDX-License-Identifier: Apache-2.0
import { createContext } from 'react';

export const SpacesInfoContext = createContext<{ name: string; placeId?: string; panels: string[]; spaces: { id: string; name: string }[] } | null>(null);
