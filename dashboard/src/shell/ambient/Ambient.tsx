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
import { AMBIENT_IDLE_MS, ambientEnabled, briefAllowed, clockText } from './ambientRules';
import './ambient.css';

const WAKE = ['pointerdown', 'pointermove', 'keydown', 'wheel', 'touchstart'] as const;

/** Shows after a quiet spell, wakes on the first touch. `idleMs` and `enabled` are for tests. */
export function Ambient({ idleMs = AMBIENT_IDLE_MS, enabled = ambientEnabled(inKiosk()) }: { idleMs?: number; enabled?: boolean }) {
  const [idle, setIdle] = useState(false);
  useEffect(() => {
    if (!enabled) return;
    let timer = window.setTimeout(() => setIdle(true), idleMs);
    const wake = () => {
      setIdle(false);
      window.clearTimeout(timer);
      timer = window.setTimeout(() => setIdle(true), idleMs);
    };
    for (const e of WAKE) window.addEventListener(e, wake, { passive: true });
    return () => {
      window.clearTimeout(timer);
      for (const e of WAKE) window.removeEventListener(e, wake);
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
