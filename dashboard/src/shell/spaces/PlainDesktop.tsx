// SPDX-License-Identifier: Apache-2.0
import { useEffect, useState } from 'react';
import { personStorage } from '../../data/prefs';
import { useSignedIn } from '../../session';

const OPENED_KEY = 'desktop.opened';

/** A Space of the kind "desktop": the wallpaper. The windows and the dock are the shell's own, around it. */
export function PlainDesktop({ id, hasWindows }: { id: string; hasWindows: boolean }) {
  const { person } = useSignedIn();
  const key = `${OPENED_KEY}.${id}`;
  const [opened, setOpened] = useState(() => {
    try { return personStorage(person)?.getItem(key) === 'yes'; }
    catch { return false; }
  });
  useEffect(() => {
    if (opened || !hasWindows) return;
    // The windows of the Space the person comes from can still be here for one pass: wait for this Space's own.
    const timer = window.setTimeout(() => {
      setOpened(true);
      try { personStorage(person)?.setItem(key, 'yes'); }
      catch { /* The line stays away until the page loads again. */ }
    });
    return () => window.clearTimeout(timer);
  }, [hasWindows, key, opened, person]);
  return <div className="spaces-desktop">{!opened && !hasWindows && <p className="spaces-quiet">Open an app from the dock.</p>}</div>;
}
