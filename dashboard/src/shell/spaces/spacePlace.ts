// SPDX-License-Identifier: Apache-2.0
import { createContext } from 'react';

// Undefined outside a Space. Null is the explicit All places choice.
export const SpacePlaceContext = createContext<string | null | undefined>(undefined);
