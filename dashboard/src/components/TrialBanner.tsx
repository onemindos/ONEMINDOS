// SPDX-License-Identifier: Apache-2.0
// "Trial box" (Lane L3): a box that first booted from a trial image (a VM download of the real OS) says so on every
// screen, offers the way to start over, and says honestly that moving to a real box is not built yet.
// Real data only: it shows when GET /v1/os/about answers `trial` and says nothing otherwise (a real box, demo mode,
// a person without nodes:read, or an answer that has not come yet). No guess, no placeholder.
import { useState } from 'react';
import { Link } from 'react-router';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';

/** "Trial since Dec 2, 2026" from the box's RFC 3339 date, or "" when it has none or it does not parse. */
export function trialSince(since: string | null | undefined): string {
  if (!since) return '';
  const d = new Date(since);
  if (Number.isNaN(d.getTime())) return '';
  return `Trial since ${d.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric', timeZone: 'UTC' })}`;
}

export function TrialBanner() {
  const { api } = useSignedIn();
  const about = usePoll(async () => (api.about ? api.about() : Promise.reject(new Error('unsupported'))), 60_000);
  const [open, setOpen] = useState(false);
  const trial = about.data?.trial;
  if (!trial) return null;
  const since = trialSince(trial.since);
  return (
    <div className="dash-trial" role="status" aria-label="Trial box">
      <button type="button" className="dash-trial-pill" aria-expanded={open} aria-controls="dash-trial-panel" onClick={() => setOpen((o) => !o)}>
        <span className="dash-trial-dot" aria-hidden="true" />
        Trial box
      </button>
      {open && (
        <div id="dash-trial-panel" className="dash-trial-panel">
          <p><b>This is a try-out copy of OneMind OS in a virtual machine.</b> It is the real system, with nothing in it until you add it.{since ? ` ${since}.` : ''}</p>
          <p>Treat what you put here as disposable. Moving your apps and files to a real box needs box export, which is not built yet; when it is, this note will link to it.</p>
          <p><Link to="/troubleshoot" onClick={() => setOpen(false)}>Start over (factory reset)</Link> wipes this trial box back to first boot. It asks you to type a phrase and confirm in Approvals.</p>
        </div>
      )}
    </div>
  );
}
