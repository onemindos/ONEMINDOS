// SPDX-License-Identifier: Apache-2.0
// Market 3.0 task 4: how the app risk card (GET /v1/apps/{id}/risk) reads in words. The gateway decides
// the level; this only words it. Kept the same in dashboard/src/lib/risk.ts and mobile/src/lib/risk.ts.
import type { components } from '@onemind/sdk';

export type RiskCard = components['schemas']['RiskCard'];
export type RiskTone = 'ok' | 'warn' | 'bad';

export const LEVEL_WORD: Record<RiskCard['level'], string> = { green: 'Green', amber: 'Amber', red: 'Red', blocked: 'Blocked' };
const TONE: Record<RiskCard['level'], RiskTone> = { green: 'ok', amber: 'warn', red: 'bad', blocked: 'bad' };

export interface RiskSummary { word: string; tone: RiskTone; headline: string; reasons: string[]; fix: string | null; notChecked: string | null }

const NOT_CHECKED: Record<string, string> = {
  signature: 'signatures', kev: 'known-exploited list', digest_vs_catalogue: 'digest against the catalogue',
  sandbox: 'sandbox rules (checked again at approval)', withdrawn: 'withdrawn status',
};

export function riskSummary(c: RiskCard): RiskSummary {
  const headline = c.level === 'green' ? 'Low risk. One tap approves it.'
    : c.level === 'amber' ? 'Read the findings. One approval installs it.'
    : c.level === 'red' ? (c.approvable ? 'A fixable critical flaw. Approving needs your strong key (L2); nothing is remembered for next time.'
      : 'A fixable critical flaw. This box does not install such apps (the setting is off).')
    : 'Cannot be approved.';
  const unchecked = c.unchecked.map((k) => NOT_CHECKED[k] ?? k);
  return {
    word: LEVEL_WORD[c.level], tone: TONE[c.level], headline, reasons: c.reasons.map((r) => r.text), fix: c.fix ?? null,
    notChecked: unchecked.length ? 'Not checked yet: ' + unchecked.join(', ') + '.' : null,
  };
}
