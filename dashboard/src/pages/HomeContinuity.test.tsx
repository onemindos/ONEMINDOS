// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { HomeContinuity, pointerFor } from './HomeContinuity';

const state = vi.hoisted(() => ({ mock: false }));
vi.mock('../session', () => ({ useSignedIn: () => ({ token: 'fixture', mock: state.mock }), useSession: () => ({ signOut: vi.fn() }) }));
vi.mock('@onemind/ui', async (orig) => ({ ...(await orig<object>()), useToast: () => ({ show: vi.fn() }) }));
afterEach(() => { vi.unstubAllGlobals(); state.mock = false; });

function gateway(items: unknown[]) {
  const calls: { m: string; url: string; body?: unknown }[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const m = init?.method ?? 'GET';
    calls.push({ m, url, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (new URL(url).pathname !== '/v1/me/continuity') return Response.json({ error: 'not_found', message: 'no' }, { status: 404 });
    if (m === 'DELETE') return new Response(null, { status: 204 });
    if (m === 'PUT') return Response.json({});
    return Response.json({ items });
  }));
  return calls;
}

it('builds a valid pointer from the screen being viewed', () => {
  expect(pointerFor('/legacy', ' Legacy ')).toEqual({ kind: 'legacy', link: 'onemind://web/legacy', title: 'Legacy' });
  expect(pointerFor('/x/../y', '')).toMatchObject({ kind: 'space', link: 'onemind://web/x/y', title: 'OneMind' });
});

it('lists the other devices, says so when none is open, and shares and stops sharing this browser', async () => {
  const calls = gateway([{ device: { id: 'pixel', label: 'Pixel 9', kind: 'phone' }, pointer: { kind: 'legacy', link: 'onemind://legacy', title: 'Chat about the yard' },
    updated_at: new Date().toISOString(), expires_at: new Date(Date.now() + 3600_000).toISOString() }]);
  const user = userEvent.setup();
  const { unmount } = render(<MemoryRouter initialEntries={['/map']}><HomeContinuity /></MemoryRouter>);
  expect(await screen.findByRole('link', { name: 'Chat about the yard' })).toHaveAttribute('href', '/legacy');
  expect(screen.getByText(/on Pixel 9/)).toBeInTheDocument();
  expect(calls[0]?.url).toMatch(/device=web-/);
  await user.click(screen.getByRole('button', { name: 'Share this screen' }));
  const put = calls.find((c) => c.m === 'PUT')?.body as { device: { id: string }; pointer: { kind: string } };
  expect(put.pointer.kind).toBe('map');
  expect(put.device.id).toMatch(/^web-/);
  await user.click(screen.getByRole('button', { name: 'Stop sharing' }));
  expect(calls.some((c) => c.m === 'DELETE' && c.url.includes(`device=${put.device.id}`))).toBe(true);
  expect(await screen.findByText(/no longer shares/)).toBeInTheDocument();
  unmount();
  gateway([]);
  render(<MemoryRouter><HomeContinuity /></MemoryRouter>);
  expect(await screen.findByText('None of your other devices has anything open.')).toBeInTheDocument();
});
