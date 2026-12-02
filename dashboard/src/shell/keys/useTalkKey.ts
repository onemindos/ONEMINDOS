// SPDX-License-Identifier: Apache-2.0
import { useEffect } from 'react';
import { useKeymap } from './useKeymap';

interface Talk { start: () => void; stop: () => void; supported: boolean }

/** The `talk` entry of the keymap, held: key down starts, letting go of the key (or Alt) or leaving the window stops. */
export function useTalkKey(talk: Talk): void {
  useKeymap({ talk: (e) => { if (!talk.supported) return false; if (!e.repeat) talk.start(); } });
  useEffect(() => {
    const up = (e: KeyboardEvent) => { if (e.code === 'KeyV' || e.key === 'Alt') talk.stop(); };
    window.addEventListener('keyup', up);
    window.addEventListener('blur', talk.stop);
    return () => { window.removeEventListener('keyup', up); window.removeEventListener('blur', talk.stop); };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- stop is stable (useCallback); the rest of `talk` is not read here
  }, [talk.stop]);
}
