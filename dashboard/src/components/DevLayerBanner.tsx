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
  if (!layer?.active) return null;
  return (
    <div className="dev-layer" role="status" aria-live="polite" aria-label="Dev code running">
      <b>{devLayerText(layer.parts)}</b>
      <span> · lab box, not the release · a reboot or lab-dev.sh undo returns to the image</span>
    </div>
  );
}
