// SPDX-License-Identifier: Apache-2.0
// F1 (final review): the shared gateway client completes the identity check in place, so a screen that uses it
// (every page does) never has to tell the owner to sign out and in again.
import { renderHook } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { PROTOCOL_HEADER, PROTOCOL_VERSION } from '@onemind/sdk';
import { useGateway } from './gateway';

const webauthn = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock('./webauthn', () => ({ webauthnSupported: () => true, createPasskey: vi.fn(), getPasskey: webauthn.get }));
afterEach(() => { vi.unstubAllGlobals(); vi.clearAllMocks(); });

it('a 401 that names a step-up is confirmed with the passkey and the same change is sent again with the grant', async () => {
  webauthn.get.mockResolvedValue({ id: 'bio' });
  const seen: Array<{ method: string; path: string; step: string | null }> = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    const path = new URL(url).pathname;
    const headers = new Headers(init.headers);
    seen.push({ method: init.method ?? 'GET', path, step: headers.get('OneMind-Step-Up') });
    if (path === '/v1/auth/step-up/options') return Response.json({ challenge_id: 's', expires_at: '2026-11-25T12:00:00Z', required_level: 'L2', grace: false, publicKey: { challenge: 'y' } });
    if (path === '/v1/auth/step-up') return Response.json({ step_up: 'grant-1', expires_at: '2026-11-25T12:02:00Z', level: 'L2' });
    if (headers.get('OneMind-Step-Up') !== 'grant-1') {
      return Response.json({ error: 'unauthenticated', message: 'needs L2', reason: 'step_up_required',
        details: [{ step_up: { op: 'windows.put', target: 'night', body: {}, required_level: 'L2' } }] }, { status: 401 });
    }
    return Response.json({ id: 'night' });
  }));
  const { result } = renderHook(() => useGateway('fixture'));
  await expect(result.current.call({ method: 'PUT', path: '/v1/windows/night', body: {} })).resolves.toEqual({ id: 'night' });
  expect(webauthn.get).toHaveBeenCalledWith({ challenge: 'y' });
  expect(seen.filter((s) => s.path === '/v1/windows/night').map((s) => s.step)).toEqual([null, 'grant-1']);
});

it('sends this build\'s protocol generation like the rest of the dashboard', async () => {
  const headers: Headers[] = [];
  vi.stubGlobal('fetch', vi.fn(async (_url: string, init: RequestInit) => { headers.push(new Headers(init.headers)); return Response.json({}); }));
  const { result } = renderHook(() => useGateway('fixture'));
  await result.current.call({ method: 'GET', path: '/v1/windows' });
  expect(headers[0]?.get('Authorization')).toBe('Bearer fixture');
  expect(headers[0]?.get(PROTOCOL_HEADER)).toBe(String(PROTOCOL_VERSION));
});
