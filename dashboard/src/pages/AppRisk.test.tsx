// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor } from '@testing-library/react';
import { OneMind } from '@onemind/sdk';
import { describe, expect, it } from 'vitest';
import { MemoryRouter } from 'react-router';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';
import { AppRisk, RiskView } from './AppRisk';
import { seriousViolations } from '../test/helpers';
import type { RiskCard } from '../lib/risk';

const card = (over: Partial<RiskCard> = {}): RiskCard => ({
  app_id: 'uptime-kuma', level: 'amber', approvable: true, approval: 'L1', standing_rule_allowed: false, red_enabled: false,
  reasons: [{ code: 'high_fixable', text: '3 HIGH vulnerabilities with a fix available.' }], fix: null, scan: null,
  unchecked: ['signature'], ...over,
});

const inSession = (ui: React.ReactElement) => (
  <MemoryRouter><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: (t) => DEMO_TOKENS[t] }}>{ui}</SessionProvider></MemoryRouter>
);

describe('risk card', () => {
  it.each([
    ['green', 'Green'], ['amber', 'Amber'], ['red', 'Red'], ['blocked', 'Blocked'],
  ] as const)('shows %s with its reasons, the fix and what was not checked', async (level, word) => {
    const { container } = render(<RiskView card={card({ level, fix: level === 'blocked' ? 'Wait for a clean image.' : null })} />);
    expect(screen.getByText(word)).toBeInTheDocument();
    expect(screen.getByText('3 HIGH vulnerabilities with a fix available.')).toBeInTheDocument();
    expect(screen.getByText('Not checked yet: signatures.')).toBeInTheDocument();
    expect(screen.queryByText(/What would fix it/) !== null).toBe(level === 'blocked');
    expect(await seriousViolations(container)).toEqual([]);
  });

  it('reads the real route and shows what the hub says', async () => {
    const calls: string[] = [];
    const fetchFn = async (url: string | URL | Request) => {
      calls.push(new URL(String(url)).pathname);
      return new Response(JSON.stringify(card({ level: 'red', approval: 'L2', approvable: false, reasons: [{ code: 'critical_fixable', text: '2 CRITICAL vulnerabilities with a fix available.' }] })), { status: 200, headers: { 'content-type': 'application/json' } });
    };
    const sdk = new OneMind({ baseUrl: 'http://hub.test', token: 't', retries: 0, fetch: fetchFn as typeof fetch });
    render(inSession(<AppRisk appId="uptime-kuma" sdk={sdk} />));
    expect(await screen.findByText('2 CRITICAL vulnerabilities with a fix available.')).toBeInTheDocument();
    expect(screen.getByText(/does not install such apps/)).toBeInTheDocument();
    await waitFor(() => expect(calls).toEqual(['/v1/apps/uptime-kuma/risk']));
  });

  it('is honest when there is no hub (demo mode) and when the hub sends a malformed card', async () => {
    const { unmount } = render(inSession(<AppRisk appId="x" />));
    expect(screen.getByText(/Connect to a real hub/)).toBeInTheDocument();
    unmount();
    const fetchFn = async () => new Response(JSON.stringify({ level: 'purple' }), { status: 200, headers: { 'content-type': 'application/json' } });
    render(inSession(<AppRisk appId="x" sdk={new OneMind({ baseUrl: 'http://hub.test', token: 't', retries: 0, fetch: fetchFn as typeof fetch })} />));
    expect(await screen.findByText(/invalid risk card/)).toBeInTheDocument();
  });
});
