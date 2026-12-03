// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react-native';
import type { RiskCard } from '../lib/risk';
import { AppRiskCard } from './AppPageFacts';

const has = (s: string) => new RegExp(s.replace(/[.*+?^()|[\]\\]/g, '\\$&'));
const card = (over: Partial<RiskCard> = {}): RiskCard => ({
  app_id: 'ollama', level: 'amber', approvable: true, approval: 'L1', standing_rule_allowed: false, red_enabled: false,
  reasons: [{ code: 'publisher_unverified', text: 'The publisher is not a verified one (provenance class P3).' }],
  fix: null, scan: null, unchecked: ['signature'], ...over,
});

it.each([
  ['green', 'Green', 'Low risk'], ['amber', 'Amber', 'Read the findings'], ['red', 'Red', 'strong key (L2)'], ['blocked', 'Blocked', 'Cannot be approved'],
] as const)('shows the %s level with the hub reasons', async (level, word, headline) => {
  await render(<AppRiskCard risk={card({ level, approvable: level !== 'blocked', fix: level === 'blocked' ? 'Wait for a clean image.' : null })} />);
  const view = screen.getByTestId('app-risk');
  expect(view).toHaveTextContent(has(word));
  expect(view).toHaveTextContent(has(headline));
  expect(view).toHaveTextContent(has('provenance class P3'));
  expect(view).toHaveTextContent(has('Not checked yet: signatures.'));
  expect(screen.queryByText('What would fix it') !== null).toBe(level === 'blocked');
});

it('says Red is not installable while the box setting is off', async () => {
  await render(<AppRiskCard risk={card({ level: 'red', approval: 'L2', approvable: false })} />);
  expect(screen.getByTestId('app-risk')).toHaveTextContent(has('does not install such apps'));
});

it('shows nothing when the hub sent no card', async () => {
  await render(<AppRiskCard />);
  expect(screen.queryByTestId('app-risk')).toBeNull();
});
