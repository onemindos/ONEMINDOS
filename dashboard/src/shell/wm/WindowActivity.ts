// SPDX-License-Identifier: Apache-2.0
import { createContext } from 'react';

// Routes rendered outside a window stay active until they unmount.
export const WindowActivity = createContext(true);
