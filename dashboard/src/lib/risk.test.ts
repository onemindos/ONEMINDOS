// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from 'vitest';
import { riskSummary, type RiskCard } from './risk';

const card = (over: Partial<RiskCard>): RiskCard => ({
  app_id: 'a', level: 'green', approvable: true, approval: 'L1', standing_rule_allowed: true, red_enabled: false,
  reasons: [{ code: 'clean', text: 'Clean.' }], fix: null, scan: null, unchecked: ['signature', 'kev'], ...over,
});

describe('riskSummary', () => {
  it('words every level and keeps the gateway reasons and the fix', () => {
    expect(riskSummary(card({}))).toMatchObject({ word: 'Green', tone: 'ok', reasons: ['Clean.'], fix: null });
    expect(riskSummary(card({ level: 'amber' }))).toMatchObject({ word: 'Amber', tone: 'warn' });
    const blocked = riskSummary(card({ level: 'blocked', approvable: false, approval: null, fix: 'Wait for a clean image.' }));
    expect(blocked).toMatchObject({ word: 'Blocked', tone: 'bad', headline: 'Cannot be approved.', fix: 'Wait for a clean image.' });
  });
  it('says Red needs the strong key only when the box allows it', () => {
    expect(riskSummary(card({ level: 'red', approval: 'L2' })).headline).toContain('strong key (L2)');
    expect(riskSummary(card({ level: 'red', approval: 'L2', approvable: false })).headline).toContain('does not install');
  });
  it('lists what the box could not check instead of implying it did', () => {
    expect(riskSummary(card({})).notChecked).toBe('Not checked yet: signatures, known-exploited list.');
    expect(riskSummary(card({ unchecked: [] })).notChecked).toBeNull();
  });
});
