// SPDX-License-Identifier: Apache-2.0
// Trial box (Lane L3) through the real HTTP client and the real App: the pill shows only when the hub's
// GET /v1/os/about says `trial`; it explains the trial, links the factory reset and says box export is not built.
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { App } from '../App';
import { HttpApi } from '../api/client';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';
import { trialSince } from './TrialBanner';

const base = { hub_node_id: 'box0123456789', node_count: 0, nodes: [] };

function setup(answer: () => Response, withAbout = true) {
  const fetchFn = vi.fn(async (path: string) => (new URL(path, window.location.origin).pathname === '/v1/os/about' ? answer() : Response.json({ error: 'not_found', message: 'no' }, { status: 404 })));
  const http = new HttpApi({ token: 'test-only', fetchFn });
  const api = withAbout ? Object.assign(new MockApi('owner-demo'), { about: http.about.bind(http) }) : new MockApi('owner-demo');
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  const asked = () => fetchFn.mock.calls.some(([p]) => new URL(String(p), window.location.origin).pathname === '/v1/os/about');
  render(<MemoryRouter initialEntries={['/']}><SessionProvider deps={{ mock: false, makeApi: () => api, knownPrincipal: () => ({ id: 'test-owner', kind: 'person', role: 'owner' }) }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return asked;
}

/** The hub was asked and its answer had time to land in the page. */
async function answered(asked: () => boolean) {
  await waitFor(() => expect(asked()).toBe(true));
  await new Promise((r) => setTimeout(r, 50));
}

describe('Trial box', () => {
  it('shows the pill on a trial box and opens the explanation, the reset link and the export note', async () => {
    const u = userEvent.setup();
    setup(() => Response.json({ ...base, trial: { since: '2026-12-02T18:00:00Z' } }));
    const pill = await screen.findByRole('button', { name: 'Trial box' });
    expect(pill).toHaveAttribute('aria-expanded', 'false');
    await u.click(pill);
    expect(pill).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText(/try-out copy of OneMind OS in a virtual machine/)).toBeInTheDocument();
    expect(screen.getByText(/Trial since Dec 2, 2026/)).toBeInTheDocument();
    expect(screen.getByText(/box export, which is not built yet/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Start over/ })).toHaveAttribute('href', '/troubleshoot');
  });

  it('says nothing on a real box', async () => {
    await answered(setup(() => Response.json({ ...base, trial: null })));
    expect(screen.queryByRole('button', { name: 'Trial box' })).toBeNull();
  });

  it('says nothing when the hub refuses the question', async () => {
    await answered(setup(() => Response.json({ error: 'permission_denied', message: 'no' }, { status: 403 })));
    expect(screen.queryByRole('button', { name: 'Trial box' })).toBeNull();
  });

  it('says nothing in demo mode, where the client has no about', async () => {
    setup(() => Response.json({ ...base, trial: { since: null } }), false);
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByRole('button', { name: 'Trial box' })).toBeNull();
  });

  it('formats the date only when it parses', () => {
    expect(trialSince('2026-12-02T18:00:00Z')).toBe('Trial since Dec 2, 2026');
    expect(trialSince(null)).toBe('');
    expect(trialSince('yesterday')).toBe('');
  });
});
