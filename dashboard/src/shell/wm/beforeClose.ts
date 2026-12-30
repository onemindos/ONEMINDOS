// SPDX-License-Identifier: Apache-2.0
// Lets the app in a window ask first when the person closes it, for example because text is not saved.
import { createContext, useContext, useEffect, useRef } from 'react';

/** Takes over the closing (true) and calls `close` once the person has decided, or lets it go on (false). */
type Ask = (close: () => void) => boolean;
const asking = new Map<string, Ask>();

/** The id of the window a screen is drawn in; undefined outside a window. */
export const WindowId = createContext<string | undefined>(undefined);

/** Whether the app in this window wants to ask first. It then calls `close` itself, or not at all. */
export const asksBeforeClose = (id: string, close: () => void): boolean => asking.get(id)?.(close) ?? false;

export function useBeforeClose(ask: Ask) {
  const id = useContext(WindowId);
  const latest = useRef(ask);
  latest.current = ask;
  useEffect(() => {
    if (!id) return;
    const mine: Ask = (close) => latest.current(close);
    asking.set(id, mine);
    return () => { if (asking.get(id) === mine) asking.delete(id); };
  }, [id]);
}
