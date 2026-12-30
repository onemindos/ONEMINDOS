// SPDX-License-Identifier: Apache-2.0
// @vitest-environment-options {"url":"http://127.0.0.1:4173/"}
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import type { AlertInfo, NotificationItem } from '../api/wiring';
import { SessionProvider, useSession } from '../session';
import { POLL_FALLBACK_MS } from '../data/useNotificationFeed';

const LOOPBACK = 'http://127.0.0.1:4173';
const OWNER = 'synthetic-owner';
const NEXT = 'synthetic-adult';
const FIXED_UNKNOWN = 'Critical alert status is unavailable.';
const HTTP_FAILURE = 'Alerts are unavailable.';
const FALSE_HEALTHY = /nothing needs you/i;
const PRIVATE = /canary-(owner|adult|late|error)/i;
const OLD_PRIVATE = /canary-(owner|late)/i;
const DEADLINE_MS = 10_000;

function alert(tag: string): AlertInfo {
  const at = new Date().toISOString();
  return {
    schema: 'onemind.alert/v1', id: `canary-${tag}-alert-id`, type: 'fixture.critical', severity: 'critical',
    title: `canary-${tag}-alert-title`, body: `canary-${tag}-alert-body`, subject: {}, state: 'open',
    occurrences: 1, flapping: false, opened_at: at, updated_at: at, resolved_at: null, fix: null,
    learn_more_url: null, topic: null, link: null, acked_by: null, acked_at: null,
  };
}

function notice(tag: string): NotificationItem {
  return {
    id: `canary-${tag}-notice-id`, severity: 'info', topic: `canary-${tag}-topic`,
    title: `canary-${tag}-notice-title`, body: `canary-${tag}-notice-body`,
    link: `/apps/canary-${tag}-target`, source: `canary-${tag}-source`, action_id: null, alert_id: null,
    created_at: new Date().toISOString(), read_at: null,
    actions: [{ id: 'fixture-action', kind: 'revoke', label: `canary-${tag}-action` }],
  };
}

function localHub() {
  const calls: { path: string; token: string; signal?: AbortSignal | null; body?: BodyInit | null }[] = [];
  const held: (() => void)[] = [];
  const defer = (rows: AlertInfo[] | NotificationItem[]) => new Promise<Response>(resolve => {
    // Deliberately ignore abort. A transport may hand back an already queued response after cancellation.
    held.push(() => resolve(Response.json(rows)));
  });
  const hub = {
    calls,
    alerts: 'ready' as 'ready' | '500' | 'unanswered' | 'empty',
    holdOwnerNotices: false,
    release: () => held.splice(0).forEach(reply => reply()),
  };
  const fetchLocal = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = new URL(input instanceof Request ? input.url : String(input), window.location.origin);
    if (url.origin !== LOOPBACK) throw new Error('The fixture only accepts its loopback origin');
    const path = url.pathname;
    const token = new Headers(init?.headers).get('Authorization')?.replace(/^Bearer /, '') ?? '';
    const isAdult = token === NEXT;
    const tag = isAdult ? 'adult' : 'owner';
    calls.push({ path, token, signal: init?.signal, body: init?.body });
    switch (path) {
      case '/v1/me':
        return Response.json({ principal: { id: token, kind: 'person', role: isAdult ? 'adult' : 'owner' },
          setup_pending: false, passkeys: 0, scopes: ['*'], capabilities: [] });
      case '/v1/instance':
        return Response.json({ name: 'Synthetic Hub', version: '0', hub_node_id: null, features: [] });
      case '/v1/instance/name':
        return Response.json({ name: 'Synthetic Hub' });
      case '/v1/auth/setup/status':
        return Response.json({ state: 'ready', screen: false });
      case '/v1/auth/logout':
        return new Response(null, { status: 204 });
      case '/v1/onboarding/state':
        return Response.json({ complete: true });
      case '/v1/me/spaces':
        return Response.json({ version: 1, active_space_id: 'home', spaces: [
          { id: 'home', kind: 'desktop', name: 'Home', layout: 'one', slots: [] },
        ], classic_desktop: false }, { headers: { etag: '"fixture"' } });
      case '/v1/actions':
      case '/v1/apps':
      case '/v1/nodes':
        return Response.json([]);
      case '/v1/notifications/summary':
        return Response.json({ unread: 1 });
      case '/v1/notifications':
        return !isAdult && hub.holdOwnerNotices ? defer([notice('late')]) : Response.json([notice(tag)]);
      case '/v1/alerts':
        if (hub.alerts === 'unanswered') return defer([alert('late')]);
        if (hub.alerts === '500') return Response.json({ error: 'internal_error', message: 'canary-error-body' }, { status: 500 });
        return Response.json(hub.alerts === 'empty' || isAdult ? [] : [alert(tag)]);
      default:
        // In particular /v1/events is unavailable, so the production notification poll is used.
        return Response.json({ error: 'not_found' }, { status: 404 });
    }
  };
  vi.stubGlobal('fetch', fetchLocal);
  return hub;
}

/** Use the real session provider for the second sign-in without involving any credential UI. */
function NextPerson() {
  const { signIn } = useSession();
  return <button onClick={() => void signIn(NEXT)}>Begin second synthetic session</button>;
}

const deps = { mock: false };
const clock = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms));
const bell = () => screen.getByRole('button', { name: /Notifications:/i });

async function openDesktop(hub: ReturnType<typeof localHub>) {
  sessionStorage.setItem('onemind.token', OWNER);
  render(<MemoryRouter><SessionProvider deps={deps}><App mock={false} /><NextPerson /></SessionProvider></MemoryRouter>);
  await clock(1_000);
  expect(hub.calls.some(call => call.path === '/v1/instance' && call.token === OWNER)).toBe(true);
  fireEvent.click(bell());
  await clock();
}

function noPayload(pattern: RegExp) {
  // Include hidden nodes, links, accessible names and portals, including assistant and live announcements.
  expect(document.body.innerHTML).not.toMatch(pattern);
  for (const region of document.querySelectorAll('[aria-live], [role="status"], [role="alert"], [role="log"]')) {
    expect(region).not.toHaveTextContent(pattern);
  }
}

let hub: ReturnType<typeof localHub>;
let online: boolean;

beforeEach(() => {
  vi.useFakeTimers();
  online = true;
  vi.spyOn(navigator, 'onLine', 'get').mockImplementation(() => online);
  hub = localHub();
});

afterEach(async () => {
  cleanup();
  await act(async () => { hub.release(); });
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  vi.useRealTimers();
});

it('shows freshly authorized loopback alerts even when the browser reports offline', async () => {
  online = false;
  await openDesktop(hub);
  expect(navigator.onLine).toBe(false);
  expect(hub.calls.some(call => call.path === '/v1/alerts' && call.token === OWNER && call.signal)).toBe(true);
  expect(screen.getByRole('link', { name: 'canary-owner-alert-title' })).toBeVisible();
  expect(screen.getByText('canary-owner-alert-body')).toBeVisible();
  expect(bell()).toHaveAccessibleName(/1 needs you/i);
  expect(screen.queryByText(FIXED_UNKNOWN, { exact: false })).toBeNull();
});

it.each([true, false])('reports an alerts HTTP 500 and recovers with navigator.onLine=%s', async browserOnline => {
  online = browserOnline;
  hub.alerts = '500';
  await openDesktop(hub);
  expect(hub.calls.some(call => call.path === '/v1/alerts' && call.token === OWNER && call.signal)).toBe(true);
  const needs = screen.getByRole('region', { name: 'Needs you' });
  expect(within(needs).getByText(HTTP_FAILURE)).toHaveAttribute('role', 'status');
  expect(bell()).not.toHaveAccessibleName(FALSE_HEALTHY);
  expect(needs).not.toHaveTextContent(FALSE_HEALTHY);
  expect(document.body.innerHTML).not.toContain('canary-error-body');

  hub.alerts = 'empty';
  await clock(POLL_FALLBACK_MS);
  expect(within(needs).queryByText(HTTP_FAILURE)).toBeNull();
  expect(within(needs).getByText('Nothing needs you right now.')).toBeVisible();
});

it.each([true, false])('withdraws an unanswered critical alert and recovers with navigator.onLine=%s', async browserOnline => {
  online = browserOnline;
  await openDesktop(hub);
  expect(screen.getByRole('link', { name: 'canary-owner-alert-title' })).toBeVisible();
  hub.alerts = 'unanswered';
  const before = hub.calls.length;
  await clock(POLL_FALLBACK_MS);
  expect(hub.calls.slice(before).some(call => call.path === '/v1/alerts')).toBe(true);
  await clock(DEADLINE_MS);

  const fallback = screen.queryByText(FIXED_UNKNOWN, { exact: false });
  expect.soft(fallback).toBeVisible();
  expect.soft(fallback).toHaveAttribute('role', 'status');
  expect.soft(screen.queryByText(HTTP_FAILURE)).toBeNull();
  expect.soft(bell()).not.toHaveAccessibleName(FALSE_HEALTHY);
  expect.soft(screen.queryByText('Nothing needs you right now.')).toBeNull();
  expect.soft(document.body.innerHTML).not.toMatch(PRIVATE);
  const notifications = within(screen.getByRole('group', { name: 'Time and messages' }));
  expect.soft(notifications.queryByRole('button', { name: 'Try again' })).toBeVisible();

  hub.alerts = 'empty';
  const retryAt = hub.calls.length;
  fireEvent.click(notifications.getByRole('button', { name: 'Try again' }));
  await clock();
  expect(hub.calls.slice(retryAt).some(call => call.path === '/v1/alerts' && call.signal)).toBe(true);
  expect(screen.queryByText(FIXED_UNKNOWN, { exact: false })).toBeNull();
  await clock(POLL_FALLBACK_MS);
  expect(screen.getByText('Nothing needs you right now.')).toBeVisible();
  await act(async () => { hub.release(); });
  noPayload(/canary-late/i);
});

function openAsk() {
  fireEvent.keyDown(document.body, { key: 'Escape' });
  fireEvent.keyDown(document.body, { key: ' ', code: 'Space', altKey: true });
  return screen.getByRole('dialog', { name: 'Ask' });
}

it('removes private previews on lock and sign-out and discards a late reply after the person and role change', async () => {
  await openDesktop(hub);
  expect(screen.getByText('canary-owner-notice-title')).toBeVisible();
  const before = hub.calls.length;
  hub.holdOwnerNotices = true;
  await clock(POLL_FALLBACK_MS);
  const pending = hub.calls.slice(before).find(call => call.path === '/v1/notifications' && call.token === OWNER);
  expect(pending?.signal?.aborted).toBe(false);

  expect(openAsk()).not.toHaveTextContent(PRIVATE);
  fireEvent.keyDown(document.body, { key: 'Escape' });

  fireEvent.click(screen.getByRole('button', { name: 'OneMind menu' }));
  fireEvent.click(screen.getByRole('button', { name: 'Lock screen' }));
  expect(screen.getByRole('button', { name: /unlock/i })).toBeVisible();
  expect(pending?.signal?.aborted).toBe(true);
  expect(screen.queryByRole('button', { name: /Notifications:/i })).toBeNull();
  noPayload(PRIVATE);

  fireEvent.click(screen.getByRole('button', { name: 'Sign out' }));
  await clock();
  expect(screen.getByRole('heading', { name: /sign in to/i })).toBeVisible();
  noPayload(PRIVATE);

  fireEvent.click(screen.getByRole('button', { name: 'Begin second synthetic session' }));
  await clock(1_000);
  expect(hub.calls.some(call => call.path === '/v1/notifications' && call.token === NEXT)).toBe(true);
  fireEvent.click(screen.getByRole('button', { name: 'OneMind menu' }));
  expect(within(screen.getByRole('group', { name: 'You' })).getByText('Adult')).toBeVisible();
  fireEvent.keyDown(document.body, { key: 'Escape' });
  fireEvent.click(bell());
  expect(screen.getByText('canary-adult-notice-title')).toBeVisible();
  noPayload(OLD_PRIVATE);
  const ask = openAsk();
  await act(async () => { hub.release(); });
  expect(ask).not.toHaveTextContent(PRIVATE);
  noPayload(OLD_PRIVATE);
  fireEvent.keyDown(document.body, { key: 'Escape' });
  fireEvent.click(bell());
  expect(screen.getByText('canary-adult-notice-title')).toBeVisible();
  noPayload(OLD_PRIVATE);
  expect(hub.calls.some(call => typeof call.body === 'string' && PRIVATE.test(call.body))).toBe(false);
});
