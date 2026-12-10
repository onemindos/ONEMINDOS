// SPDX-License-Identifier: Apache-2.0
// "A few new things" (founder decision 2026-12-02): a short, optional setup of today's features.
//  - Pair your phone: a real one-time pairing QR from the hub (the same v2 code as Network → Add a device).
//    Showing the code pairs nothing by itself; the phone app scans it and the owner approves.
//  - Reach from anywhere: explained here, switched on in Network, where the live test runs.
//  - The OneMind brief: on by default, one tap off (founder decision 2026-12-02 #5). Shown only when the
//    host can save it on the box.
//  - Theme: the box's look, which the phone and desktop apps follow.
// Every row is optional; Skip leaves everything as it is.
import { useEffect, useId, useRef, useState } from 'react';
import type { ThemeChoice } from '../../lib/theme';
import { QrSvg } from '../../network/AddDevice';
import { secondsLeft } from '../../network/logic';
import type { PhonePairing } from '../../network/types';
import { ShellIcon } from '../icons';
import { reachSentence, type ReachStatus } from './live';

export interface FeaturesStepProps {
  theme: ThemeChoice;
  brief: boolean;
  canSaveBrief: boolean;
  networkHref?: string;
  onPairPhone?: () => Promise<PhonePairing | undefined>;
  onTheme: (t: ThemeChoice) => void;
  onBrief: (on: boolean) => void;
  /** Asks the box whether this pairing code has been used by a phone. Polled while the code is showing. */
  onCheckPhone?: (pairing: PhonePairing) => Promise<boolean>;
  /** A phone really paired: the wizard puts it on the map and in the dock. */
  onPaired?: () => void;
  /** A phone already paired earlier in this setup (the step remounts when the owner comes back). */
  alreadyPaired?: boolean;
  /** Reach from anywhere as the box reports it (undefined while unknown). */
  reach?: ReachStatus;
  /** How often to ask the box during the first minute, in ms; it slows down after that. */
  pollMs?: number;
  /** For tests: the clock used to expire the pairing code. */
  now?: () => number;
}

type Phone = { kind: 'idle' } | { kind: 'busy' } | { kind: 'shown'; pairing: PhonePairing } | { kind: 'none' } | { kind: 'error'; message: string };

const THEMES: Array<{ id: ThemeChoice; label: string }> = [
  { id: 'system', label: 'Match device' },
  { id: 'light', label: 'Light' },
  { id: 'dark', label: 'Dark' },
];

export function FeaturesStep({ theme, brief, canSaveBrief, networkHref, onPairPhone, onCheckPhone, onPaired, alreadyPaired = false, reach, pollMs = 1000, onTheme, onBrief, now = Date.now }: FeaturesStepProps) {
  const [paired, setPaired] = useState(alreadyPaired);
  const [phone, setPhone] = useState<Phone>({ kind: 'idle' });
  const live = useRef(true);
  const ids = { phone: useId(), reach: useId(), brief: useId(), theme: useId() };
  const result = useRef<HTMLDivElement>(null);
  useEffect(() => () => { live.current = false; }, []);
  // Focus follows the result, so the person is not left on a button that went away.
  useEffect(() => { if (phone.kind !== 'idle' && phone.kind !== 'busy') result.current?.focus(); }, [phone.kind]);

  const pair = async () => {
    if (!onPairPhone) return;
    setPhone({ kind: 'busy' });
    try {
      const pairing = await onPairPhone();
      if (live.current) setPhone(pairing ? { kind: 'shown', pairing } : { kind: 'none' });
    } catch (e) {
      if (live.current) setPhone({ kind: 'error', message: e instanceof Error ? e.message : 'The hub could not make a code.' });
    }
  };
  const expired = phone.kind === 'shown' && secondsLeft(phone.pairing.expiresAt, now()) === 0;

  // A phone appears the moment the box sees its one-time code used: the box is asked, nothing is assumed.
  // A failed check just waits for the next one; it never reports a pairing that did not happen.
  // The first "yes" stops the asking at once, in the same tick: waiting for the re-render to clear the timer left a
  // window where the timer asked the box again and a second "yes" reported the same phone twice.
  const shown = phone.kind === 'shown' && !expired && !paired ? phone.pairing : undefined;
  const reported = useRef(alreadyPaired);
  // Fast at first (the person is holding the phone up), then slower, so a view left open does not ask the box
  // every second for hours. It stops for good when the code expires, and sleeps while the tab is hidden.
  const [, recheck] = useState(0);
  const nowRef = useRef(now);
  nowRef.current = now;
  const checkRef = useRef(onCheckPhone);
  checkRef.current = onCheckPhone;
  const pairedRef = useRef(onPaired);
  pairedRef.current = onPaired;
  const hasCheck = !!onCheckPhone;
  useEffect(() => {
    if (!shown || !hasCheck || reported.current) return;
    const started = nowRef.current();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let busy = false;
    let stopped = false;
    const delay = () => {
      const waited = nowRef.current() - started;
      return waited < 60_000 ? pollMs : waited < 300_000 ? pollMs * 5 : pollMs * 15;
    };
    const schedule = () => {
      if (stopped || busy || reported.current || document.hidden) return;
      timer = setTimeout(tick, delay());
    };
    const tick = () => {
      timer = undefined;
      if (stopped || busy || reported.current) return;
      if (secondsLeft(shown.expiresAt, nowRef.current()) === 0) { stopped = true; recheck((x) => x + 1); return; }
      busy = true;
      checkRef.current?.(shown).then((yes) => {
        if (!yes || reported.current || !live.current) return;
        reported.current = true;
        stopped = true;
        setPaired(true);
        pairedRef.current?.();
      }, () => undefined).finally(() => { busy = false; schedule(); });
    };
    const onVisibility = () => {
      if (document.hidden) { if (timer) clearTimeout(timer); timer = undefined; } else if (!timer && !busy) tick();
    };
    document.addEventListener('visibilitychange', onVisibility);
    schedule();
    return () => { stopped = true; if (timer) clearTimeout(timer); document.removeEventListener('visibilitychange', onVisibility); };
  }, [shown, hasCheck, pollMs]);

  return (
    <div className="oms-features">
      <section className="oms-feature" aria-labelledby={ids.phone}>
        <span className="oms-feature-icon" aria-hidden="true"><ShellIcon name="qr" size={20} /></span>
        <div className="oms-feature-text">
          <h3 id={ids.phone} className="oms-feature-title">Pair your phone</h3>
          <p className="om-hint">Your phone becomes a twin of this box: the same Spaces, map and approvals, from anywhere.</p>
          {!onPairPhone && <p className="om-hint">Pair it later from Network → Add a device.</p>}
          {onPairPhone && phone.kind === 'idle' && (
            <button type="button" className="om-btn om-btn-secondary" onClick={() => void pair()}>
              <ShellIcon name="qr" size={16} /> Show the pairing code
            </button>
          )}
          {phone.kind === 'busy' && <p role="status">Making a one-time code…</p>}
          {paired && <p role="status" className="oms-feature-paired"><ShellIcon name="check" size={16} /> Your phone paired with this box. It is on your map and in your dock.</p>}
          {!paired && (phone.kind === 'shown' || phone.kind === 'none' || phone.kind === 'error') && (
            <div ref={result} tabIndex={-1} className="oms-feature-result">
              {phone.kind === 'shown' && !expired && (
                <div className="oms-feature-qr">
                  <QrSvg text={phone.pairing.payload} label="Phone pairing QR code" />
                  <div>
                    <p>In the OneMind app, choose Pair with your box and scan this code. Nothing joins until you approve it.</p>
                    <p className="oms-feature-code"><code>{phone.pairing.code}</code></p>
                    <details>
                      <summary>Pairing text</summary>
                      <p>Copy the full text into the Pairing text field in the OneMind app.</p>
                      <code className="om-net-pairing-text">{phone.pairing.payload}</code>
                    </details>
                  </div>
                </div>
              )}
              {phone.kind === 'shown' && expired && <p role="status">This pairing code has expired. <button type="button" className="oms-linkbtn" onClick={() => void pair()}>Make a new one</button></p>}
              {phone.kind === 'none' && <p role="status">Phone pairing is not connected yet on this hub. Pair later from Network → Add a device.</p>}
              {phone.kind === 'error' && <p role="alert">The hub could not make a code: {phone.message} <button type="button" className="oms-linkbtn" onClick={() => void pair()}>Try again</button></p>}
            </div>
          )}
        </div>
      </section>

      <section className="oms-feature" aria-labelledby={ids.reach}>
        <span className="oms-feature-icon" aria-hidden="true"><ShellIcon name="network" size={20} /></span>
        <div className="oms-feature-text">
          <h3 id={ids.reach} className="oms-feature-title">Reach from anywhere</h3>
          <p className="om-hint">
            Away from home, your phone and Mac reach this box through its own private mesh, with no outside account. One switch in Network turns it on and tests it live.
          </p>
          {reachSentence(reach) && <p role="status" className="om-hint">{reachSentence(reach)}</p>}
          {networkHref && <a className="oms-linkbtn" href={networkHref} target="_blank" rel="noopener">Open Network in a new tab</a>}
        </div>
      </section>

      {canSaveBrief && (
        <section className="oms-feature" aria-labelledby={ids.brief}>
          <span className="oms-feature-icon" aria-hidden="true"><ShellIcon name="agent" size={20} /></span>
          <div className="oms-feature-text">
            <h3 id={ids.brief} className="oms-feature-title">The OneMind brief</h3>
            <p className="om-hint">A short greeting on Overview with what needs you, made on this box from your own alerts and approvals.</p>
            <label className="oms-confirm">
              <input type="checkbox" role="switch" checked={brief} onChange={(e) => onBrief(e.target.checked)} />
              <span>Show the brief</span>
            </label>
          </div>
        </section>
      )}

      <section className="oms-feature" aria-labelledby={ids.theme}>
        <span className="oms-feature-icon" aria-hidden="true"><ShellIcon name="sun" size={20} /></span>
        <div className="oms-feature-text">
          <h3 id={ids.theme} className="oms-feature-title">Theme</h3>
          <p className="om-hint">The phone and desktop apps take their look from this box.</p>
          <div className="oms-suggest" role="group" aria-labelledby={ids.theme}>
            {THEMES.map((t) => (
              <button key={t.id} type="button" className="oms-chip" aria-pressed={theme === t.id} onClick={() => onTheme(t.id)}>{t.label}</button>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}
