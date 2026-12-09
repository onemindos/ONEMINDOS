// SPDX-License-Identifier: Apache-2.0
// The box code on the box's own screen while the kiosk is on (founder "Not built" list). The text screen that shows
// the 6-digit box code (D-034) does not run while the kiosk does, so the kiosk page shows it instead: only while setup
// is open (no account yet), and the phone pairing QR only while an owner has opened pairing at the box. The gateway
// decides both and answers only this screen's own account over loopback (GET /v1/instance/kiosk/screen, 404 to any
// other caller), so a phone or laptop that opens the dashboard never sees the code, even with ?kiosk=1.
import { useEffect, useState } from 'react';
import { QrSvg } from '@onemind/ui';
import type { components } from '@onemind/sdk';
import { ApiError } from '../api/types';
import { useSession } from '../session';
import { inKiosk } from './lock/state';
import './kioskScreenCode.css';

type Screen = components['schemas']['KioskScreen'];
export const SCREEN_POLL_MS = 3000;

export function KioskScreenCode({ kiosk = inKiosk() }: { kiosk?: boolean } = {}) {
  const { anon } = useSession();
  const [screen, setScreen] = useState<Screen | null>(null);
  useEffect(() => {
    if (!kiosk || !anon.kioskScreen) return undefined;
    const ask = anon.kioskScreen.bind(anon);
    let stop = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      try {
        const next = await ask();
        if (!stop) setScreen(next);
      } catch (e) {
        if (!stop) setScreen(null);
        // 404: this browser is not the box's own screen (the marker alone proves nothing). Stop asking.
        if (e instanceof ApiError && e.status === 404) return;
      }
      if (!stop) timer = setTimeout(() => { void tick(); }, SCREEN_POLL_MS);
    };
    void tick();
    return () => { stop = true; if (timer) clearTimeout(timer); };
  }, [kiosk, anon]);
  if (!kiosk || !screen) return null;
  const box = screen.box_code;
  const pair = screen.phone_pair;
  if (box) {
    return (
      <aside className="ksc" role="status" aria-live="polite" aria-label="Box code">
        <p className="ksc-title">Code on this box</p>
        <p className="ksc-code" aria-label={`Box code ${box.code.split('').join(' ')}`}>{box.code.slice(0, 3)} {box.code.slice(3)}</p>
        {box.what && <p className="ksc-what">For: {box.what}</p>}
        <p className="ksc-hint">Type it where OneMind asks for it. It works once, for 2 minutes.</p>
      </aside>
    );
  }
  if (pair) {
    return (
      <aside className="ksc ksc-pair" role="status" aria-live="polite" aria-label="Pair a phone">
        <p className="ksc-title">Pair a phone</p>
        <QrSvg text={pair.payload} label="Phone pairing code" />
        <p className="ksc-hint">Scan it in the OneMind app, then sign in with your passkey or enrolment code.</p>
      </aside>
    );
  }
  return null;
}
