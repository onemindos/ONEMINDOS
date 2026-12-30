// SPDX-License-Identifier: Apache-2.0
import { useEffect, useState } from 'react';
import { BrandMark } from '@onemind/ui';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll, useNow } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { DISC_SENTENCE, DISC_WORD } from '../disc/disc';
import { useDisc } from '../disc/DiscProvider';
import { OneMindDisc } from '../disc/OneMindDisc';
import { inKiosk } from '../lock/state';
import { useHubMode } from '../modes/hubMode';
import { AMBIENT_IDLE_MS, FRAME_LOOK_MS, ambientEnabled, briefAllowed, clockText } from './ambientRules';
import './ambient.css';

const WAKE = ['pointerdown', 'pointermove', 'keydown', 'wheel', 'touchstart'] as const;

// Kept from the moment the page opens, because the desktop can be drawn again (the hub restarts, say) while a terminal is
// in front, and no new blur comes then. A page that never lost the keyboard counts as in use, as in the kiosk.
let blurred = false;
window.addEventListener('blur', () => { blurred = true; });
window.addEventListener('focus', () => { blurred = false; });

/**
 * Shows after a quiet spell, wakes on the first touch, and only while the OneMind window is the one in use: when the app
 * list, a terminal or another program has the keyboard, this page sees no touches at all, so the quiet spell says nothing
 * about the person (WO-131). `idleMs` and `enabled` are for tests.
 */
export function Ambient({ idleMs = AMBIENT_IDLE_MS, enabled = ambientEnabled(inKiosk()) }: { idleMs?: number; enabled?: boolean }) {
  const [idle, setIdle] = useState(false);
  useEffect(() => {
    if (!enabled) return;
    let timer = 0;
    let away = false;
    const restart = () => {
      away = false;
      setIdle(false);
      window.clearTimeout(timer);
      timer = window.setTimeout(() => setIdle(true), idleMs);
    };
    const leave = () => {
      away = true;
      setIdle(false);
      window.clearTimeout(timer);
    };
    // The pointer can pass over this window while another program has the keyboard; that does not start the quiet spell.
    const wake = () => { if (!away) restart(); };
    // A frame inside the page (a browser window, the office editor) takes the keyboard with the same blur, but then the
    // document still has focus. From there the page hears no further blur or focus, so it looks until it has it back.
    let watch = 0;
    const look = () => { if (document.hasFocus() === away) (away ? restart : leave)(); };
    const focus = () => { window.clearInterval(watch); restart(); };
    const blur = () => {
      window.clearInterval(watch);
      if (!document.hasFocus()) return leave();
      watch = window.setInterval(look, FRAME_LOOK_MS);
    };
    restart();
    if (blurred) blur();
    for (const e of WAKE) window.addEventListener(e, wake, { passive: true });
    window.addEventListener('focus', focus);
    window.addEventListener('blur', blur);
    return () => {
      window.clearTimeout(timer);
      window.clearInterval(watch);
      for (const e of WAKE) window.removeEventListener(e, wake);
      window.removeEventListener('focus', focus);
      window.removeEventListener('blur', blur);
    };
  }, [enabled, idleMs]);
  return enabled && idle ? <AmbientScreen /> : null;
}

function AmbientScreen() {
  const { token, mock } = useSignedIn();
  const sdk = useGateway(token);
  const disc = useDisc() ?? 'calm';
  const night = useHubMode()?.mode === 'night';
  const now = useNow(15_000);
  const clock = clockText(now);
  const allowBrief = briefAllowed();
  const sites = usePoll(() => mock ? Promise.resolve([]) : viaSdk(sdk.maps.sites), 60_000);
  const brief = usePoll(() => !allowBrief || mock ? Promise.resolve(undefined) : viaSdk(() => sdk.legacy.briefing(Intl.DateTimeFormat().resolvedOptions().timeZone)), 60_000);
  return (
    <div className="om-ambient" data-night={night || undefined} role="status" aria-label={`OneMind ambient screen. ${DISC_WORD[disc]}.`}>
      <OneMindDisc state={disc} size={220} showWord><BrandMark size={110} /></OneMindDisc>
      <p className="om-ambient-line">{brief.data?.text ?? DISC_SENTENCE[disc]}</p>
      {(sites.data?.length ?? 0) > 0 && (
        <ul className="om-ambient-places" aria-label="Places">
          {sites.data!.map(p => <li key={p.id}>{p.name}</li>)}
        </ul>
      )}
      <div className="om-ambient-clock"><strong>{clock.time}</strong><span>{clock.date}</span></div>
    </div>
  );
}
