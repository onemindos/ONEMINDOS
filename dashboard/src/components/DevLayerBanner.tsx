// SPDX-License-Identifier: Apache-2.0
// "DEV CODE" on every screen while lab dev code runs on the box (scripts/lab-dev.sh, docs/learning/lab-live-loop.md):
// the box's own screen, the sign-in page and any browser, so nobody mistakes a lab-dev build for the release.
// Real data only: the gateway's open GET /v1/instance/dev-layer says whether the lab dev folder exists (it is removed
// by `lab-dev.sh undo` and at every boot). Nothing shows on an answer that has not come, an error, or a test double.
import { useEffect, useState } from 'react';
import type { components } from '@onemind/sdk';
import { useSession } from '../session';
import './devLayerBanner.css';

type DevLayer = components['schemas']['DevLayer'];
/** Often enough that the banner appears and goes within seconds of a sync or undo; one tiny open GET. */
export const DEV_LAYER_POLL_MS = 15_000;

export function devLayerText(parts: string[]): string {
  return parts.length ? `DEV CODE: ${parts.join(', ')}` : 'DEV CODE';
}

/** "LAB UNLOCKED until 3:12 AM": while `lab-dev.sh unlock` lets the box's admin use sudo without a password. */
export function unlockedText(until: string | null | undefined, locale?: string): string {
  if (!until) return '';
  const d = new Date(until);
  if (Number.isNaN(d.getTime())) return '';
  return `LAB UNLOCKED until ${d.toLocaleTimeString(locale, { hour: 'numeric', minute: '2-digit' })}`;
}

export function DevLayerBanner() {
  const { anon } = useSession();
  const [layer, setLayer] = useState<DevLayer | null>(null);
  useEffect(() => {
    if (!anon.devLayer) return undefined;
    const ask = anon.devLayer.bind(anon);
    let stop = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      try {
        const next = await ask();
        if (!stop) setLayer(next);
      } catch {
        if (!stop) setLayer(null);
      }
      if (!stop) timer = setTimeout(() => { void tick(); }, DEV_LAYER_POLL_MS);
    };
    void tick();
    return () => { stop = true; if (timer) clearTimeout(timer); };
  }, [anon]);
  const unlocked = unlockedText(layer?.unlocked_until);
  if (!layer?.active && !unlocked) return null;
  return (
    <div className="dev-layer" role="status" aria-live="polite" aria-label={layer?.active ? 'Dev code running' : 'Lab box unlocked'}>
      {layer?.active && <b>{devLayerText(layer.parts)}</b>}
      {layer?.active && unlocked && ' · '}
      {unlocked && <b className="dev-layer-unlocked">{unlocked}</b>}
      <span>{layer?.active ? ' · lab box, not the release · a reboot or lab-dev.sh undo returns to the image' : ' · sudo needs no password · lab-dev.sh lock ends it'}</span>
    </div>
  );
}
