// SPDX-License-Identifier: Apache-2.0
// Market 3.0 task 4: the app's risk card. The gateway computes the level; this shows it with its reasons.
// It never approves anything: installing is still a request an owner approves in Approvals.
import type { OneMind } from '@onemind/sdk';
import { StatusPill } from '@onemind/ui';
import { readRisk } from '../lib/appPage';
import { usePoll } from '../lib/hooks';
import { riskSummary, type RiskCard } from '../lib/risk';
import { Load } from './parts';

export function RiskView({ card }: { card: RiskCard }) {
  const r = riskSummary(card);
  return <section aria-label="Risk level" className="om-risk">
    <p><StatusPill tone={r.tone} label={r.word} /> {r.headline}</p>
    <ul aria-label="Why">{r.reasons.map((t) => <li key={t}>{t}</li>)}</ul>
    {r.fix && <p><strong>What would fix it:</strong> {r.fix}</p>}
    {r.notChecked && <p className="om-hint">{r.notChecked}</p>}
  </section>;
}

export function AppRisk({ appId, sdk }: { appId: string; sdk?: OneMind }) {
  const risk = usePoll(async () => { if (!sdk) throw new Error('no hub'); return readRisk(sdk, appId); }, 0);
  if (!sdk) return <p className="om-hint">Connect to a real hub to see this app’s risk level.</p>;
  return <Load res={risk} what="Loading risk level">{(card) => <RiskView card={card} />}</Load>;
}
