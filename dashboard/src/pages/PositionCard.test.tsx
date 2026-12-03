// SPDX-License-Identifier: Apache-2.0
// Settings > About, Location (I2) through the real HTTP client: what the gateway reads from gpsd.
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { App } from '../App';
import { HttpApi } from '../api/client';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';

const none = {
  present: false, receiver: null, fix: 'none', latitude: null, longitude: null, altitude_m: null, speed_mps: null,
  track_deg: null, accuracy_m: null, time: null, satellites_used: null, satellites_seen: null,
};

function setup(answer: () => Response) {
  const fetchFn = vi.fn(async (path: string) => (new URL(path, window.location.origin).pathname === '/v1/system/position' ? answer() : Response.json({ error: 'not_found', message: 'no' }, { status: 404 })));
  const http = new HttpApi({ token: 'test-only', fetchFn });
  const api = Object.assign(new MockApi('owner-demo'), { position: http.position.bind(http) });
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={['/settings/about']}><SessionProvider deps={{ mock: false, makeApi: () => api, knownPrincipal: () => ({ id: 'test-owner', kind: 'person', role: 'owner' }) }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return fetchFn;
}

describe('Location', () => {
  it('shows the fix the receiver reports', async () => {
    const fetchFn = setup(() => Response.json({
      ...none, present: true, receiver: '/dev/ttyACM0', fix: '3d', latitude: 40.7128, longitude: -74.006, altitude_m: 12.4,
      accuracy_m: 4.6, satellites_used: 9, satellites_seen: 14,
    }));
    expect(await screen.findByText('Position (3D fix)')).toBeInTheDocument();
    for (const t of ['40.71280° N', '74.00600° W', '12 m', 'about 5 m', '9 of 14 in use', '/dev/ttyACM0']) expect(screen.getByText(t)).toBeInTheDocument();
    expect(fetchFn.mock.calls.some(([p]) => String(p).includes('/v1/system/position'))).toBe(true);
  });

  it('shows no coordinates while the receiver is still searching', async () => {
    setup(() => Response.json({ ...none, present: true, receiver: '/dev/ttyACM0' }));
    expect(await screen.findByText('Searching')).toBeInTheDocument();
    expect(screen.queryByText('Latitude')).not.toBeInTheDocument();
  });

  it('tells a box without a receiver how to add one', async () => {
    setup(() => Response.json(none));
    expect(await screen.findByText('No GNSS receiver')).toBeInTheDocument();
    expect(screen.getByText(/Plug a USB GNSS \(GPS\) receiver into the box/)).toBeInTheDocument();
  });

  it('tells a person without access that location details are not available', async () => {
    setup(() => Response.json({ error: 'permission_denied', message: 'needs nodes:read' }, { status: 403 }));
    expect(await screen.findByText('Location details are not available for your account.')).toBeInTheDocument();
  });
});
