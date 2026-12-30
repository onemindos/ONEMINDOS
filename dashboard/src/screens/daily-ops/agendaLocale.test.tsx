// SPDX-License-Identifier: Apache-2.0
// The Agenda shows its times in the signed-in person's own language. Two made-up
// owners share this browser. The languages are registered by this test only: English is the one that ships (#431).
import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { ToastProvider } from '@onemind/ui';
import { Fragment, type ReactNode } from 'react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MockApi } from '../../api/mock';
import { CalendarAgenda } from '../../apps/calendar/presentation';
import type { BuiltinApp } from '../../apps/registry';
import { formatDate, registerLocale, setLocale, unregisterLocale } from '../../i18n';
import { LocaleProvider } from '../../i18n/LocaleProvider';
import { localeStore } from '../../i18n/localeStore';
import * as hooks from '../../lib/hooks';
import { SessionProvider, useSession } from '../../session';
import { ScreenRoutes } from '../../shell/wm/ScreenRoutes';

const calendar = { id: 'calendar', name: 'Calendar', state: 'records', route: '/apps/calendar', kinds: ['event'], roles: ['owner'] };
const RECORDS = '/v1/builtin-apps/calendar/records';
const TIME = { hour: 'numeric', minute: '2-digit' } as const;
const DATE_TIME = { month: 'short', day: 'numeric', ...TIME } as const;
const starts = new Date(2026, 11, 9, 18, 5);
const ends = new Date(2026, 11, 9, 19, 5);

function event(title: string, from = starts, to = ends) {
  return { id: title.toLowerCase().replaceAll(' ', '-'), title, kind: 'event',
    body: JSON.stringify({ schema_version: 'onemind.calendar-event/v1', starts_at: from.toISOString(),
      ends_at: to.toISOString(), notes: '', reminder_minutes: 15 }) };
}

type Handler = (path: string, token: string | null, params: URLSearchParams) => Response | Promise<Response>;
function hub(handle: Handler) {
  const fetch = vi.fn(async (url: string, init?: RequestInit) => {
    const { pathname, searchParams } = new URL(url);
    return handle(pathname, new Headers(init?.headers).get('Authorization'), searchParams);
  });
  vi.stubGlobal('fetch', fetch);
  const methods = () => fetch.mock.calls.map(([, init]) => init?.method ?? 'GET');
  const paths = () => fetch.mock.calls.map(([url]) => new URL(url).pathname);
  return { methods, paths };
}
const schedule = (...rows: ReturnType<typeof event>[]): Handler => (path) =>
  Response.json(path === '/v1/builtin-apps' ? [calendar] : path === RECORDS ? rows : []);

let signIn: (token: string) => Promise<void>;
/** What App does with the language, around one screen: the session's person decides it. */
function Desk({ children }: { children: ReactNode }) {
  const context = useSession();
  signIn = context.signIn;
  return <LocaleProvider person={context.session?.person ?? null}>
    {context.session && <Fragment key={context.session.key}>{children}</Fragment>}
  </LocaleProvider>;
}
function open(children: ReactNode = <ScreenRoutes />, token = 'test-a') {
  window.sessionStorage.setItem('onemind.token', token);
  return render(<MemoryRouter initialEntries={['/daily-ops']}>
    <SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'),
      knownPrincipal: (t) => ({ id: t, kind: 'person', role: 'owner' }) }}>
      <ToastProvider><Desk>{children}</Desk></ToastProvider>
    </SessionProvider>
  </MemoryRouter>);
}
async function times(title: string) {
  const link = await screen.findByRole('link', { name: title });
  const nodes = [...link.parentElement!.querySelectorAll('time')];
  return { href: link.getAttribute('href'), instants: nodes.map((n) => n.getAttribute('datetime')), shown: nodes.map((n) => n.textContent) };
}

const original = Object.getOwnPropertyDescriptor(window, 'localStorage');
beforeEach(() => {
  const kept = new Map<string, string>(); // Node 25 and later shadow jsdom's localStorage (test/setup.ts)
  Object.defineProperty(window, 'localStorage', { configurable: true, value: {
    getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => void kept.set(k, v),
    removeItem: (k: string) => void kept.delete(k), clear: () => kept.clear(), key: (i: number) => [...kept.keys()][i] ?? null,
    get length() { return kept.size; },
  } satisfies Storage });
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] });
  vi.setSystemTime(new Date(2026, 11, 9, 12));
  registerLocale('de', 'Deutsch', {});
  registerLocale('fr', 'Français', {});
});
afterEach(() => {
  unregisterLocale('de');
  unregisterLocale('fr');
  setLocale('en');
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  if (original) Object.defineProperty(window, 'localStorage', original);
  else delete (window as { localStorage?: Storage }).localStorage;
});

it.each([
  ['en-GB', 'en'],
  ['en-US', 'en'],
  ['en-GB-u-hc-h12', 'en'],
  ['en-US-u-hc-h23', 'de'],
  ['en-US-u-hc-h12', 'de'],
] as const)('uses %s only if it is compatible with the chosen %s language', async (browser, locale) => {
  vi.spyOn(navigator, 'languages', 'get').mockReturnValue([browser]);
  localeStore('test-a').save(locale);
  hub(schedule(event('Planning')));
  open();
  const agenda = await times('Planning');
  const dateFormat = new Intl.DateTimeFormat(locale === 'en' ? browser : locale, TIME);
  expect(document.documentElement.lang).toBe(locale);
  expect(agenda.instants).toEqual([starts.toISOString(), ends.toISOString()]);
  expect(agenda.shown).toEqual([dateFormat.format(starts), dateFormat.format(ends)]);
});

it.each([
  ['2026-12-09T23:55:00-08:00', '2026-12-10T07:55:00.000Z'],
  ['2026-12-10T00:05:00-08:00', '2026-12-10T08:05:00.000Z'],
])('formats fixed Pacific midnight boundary %s without changing its UTC instant', async (offset, utc) => {
  vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['en-Cyrl-GB-u-ca-buddhist-hc-h23-nu-arab']);
  localeStore('test-a').save('en');
  const day = new Date('2026-12-09T12:00:00-08:00');
  const at = new Date(offset);
  hub(schedule(event('Pacific boundary', at, new Date(at.getTime() + 60_000))));
  open(<CalendarAgenda app={calendar as unknown as BuiltinApp} day={day} nextOnly />);
  const agenda = await times('Pacific boundary');
  // In the Pacific runner these two fixed instants fall on different local dates. The normal suite also runs in UTC.
  const options = at.toDateString() === day.toDateString() ? TIME : DATE_TIME;
  expect(agenda.shown).toEqual([new Intl.DateTimeFormat('en-GB-u-hc-h23', options).format(at)]);
  expect(agenda.instants).toEqual([utc]);
  expect(agenda.href).toBe('/apps/calendar/records/pacific-boundary');
});

it('uses only the ambient region and hour cycle at the local day boundary', async () => {
  vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['en-Latn-GB-u-ca-buddhist-hc-h23-nu-arab']);
  localeStore('test-a').save('en');
  const day = new Date(2026, 11, 9, 12);
  const later = new Date(2026, 11, 10, 0, 5);
  hub(schedule(event('After midnight', later, new Date(2026, 11, 10, 0, 35))));
  open(<CalendarAgenda app={calendar as unknown as BuiltinApp} day={day} nextOnly />);
  const agenda = await times('After midnight');
  expect(agenda.href).toBe('/apps/calendar/records/after-midnight');
  expect(agenda.instants).toEqual([later.toISOString()]);
  expect(agenda.shown).toEqual([new Intl.DateTimeFormat('en-GB-u-hc-h23', DATE_TIME).format(later)]);
});

it('retains an explicitly selected supported date tag when the browser disagrees', async () => {
  const selected = 'en-US-u-hc-h23';
  registerLocale(selected, 'US English', {});
  vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['en-GB-u-hc-h12']);
  try {
    localeStore('test-a').save(selected);
    hub(schedule(event('Planning')));
    open();
    const agenda = await times('Planning');
    expect(document.documentElement.lang).toBe(selected);
    expect(agenda.instants).toEqual([starts.toISOString(), ends.toISOString()]);
    expect(agenda.shown).toEqual([starts, ends].map(value => new Intl.DateTimeFormat(selected, TIME).format(value)));
  } finally {
    unregisterLocale(selected);
  }
});

describe.each(['de', 'fr'])('the Agenda of a person who chose %s', (locale) => {
  it('shows today’s start and end in that language', async () => {
    localeStore('test-a').save(locale);
    hub(schedule(event('Planning')));
    open();
    const agenda = await times('Planning');
    expect(document.documentElement.lang).toBe(locale);
    expect(new Intl.DateTimeFormat('en', TIME).format(starts)).not.toBe(formatDate(starts, TIME)); // the two can be told apart
    expect(agenda.instants).toEqual([starts.toISOString(), ends.toISOString()]);
    expect(agenda.shown).toEqual([formatDate(starts, TIME), formatDate(ends, TIME)]);
  });

  it('shows the date of a later next event in that language', async () => {
    localeStore('test-a').save(locale);
    const later = new Date(2026, 11, 11, 18, 5);
    hub(schedule(event('Review', later, new Date(2026, 11, 11, 19))));
    open(<CalendarAgenda app={calendar as unknown as BuiltinApp} day={new Date(2026, 11, 9, 12)} nextOnly />);
    const agenda = await times('Review');
    expect(document.documentElement.lang).toBe(locale);
    expect(agenda.instants).toEqual([later.toISOString()]);
    expect(agenda.shown).toEqual([formatDate(later, DATE_TIME)]);
  });
});

it('keeps the event and its instants whatever the language or the clock, and only reads', async () => {
  const requests = hub(schedule(event('Planning')));
  const seen: { href: string | null; instants: (string | null)[] }[] = [];
  for (const [locale, hour] of [['en', 12], ['de', 12], ['fr', 14]] as const) {
    localeStore('test-a').save(locale);
    vi.setSystemTime(new Date(2026, 11, 9, hour));
    const page = open();
    const { href, instants } = await times('Planning');
    expect(document.documentElement.lang).toBe(locale);
    seen.push({ href, instants });
    page.unmount();
  }
  expect(seen).toEqual(Array(3).fill({ href: '/apps/calendar/records/planning', instants: [starts.toISOString(), ends.toISOString()] }));
  expect(new Set(requests.methods())).toEqual(new Set(['GET']));
});

it('never shows the person before: not their language, and not their late answer', async () => {
  localeStore('test-a').save('de');
  localeStore('test-b').save('en');
  let late: (answer: Response) => void = () => undefined;
  hub((path, token) => {
    if (path === '/v1/builtin-apps') return Response.json([calendar]);
    if (path !== RECORDS) return Response.json([]);
    if (token === 'Bearer test-b') return Response.json([event('Event of B')]);
    return new Promise<Response>((resolve) => { late = resolve; });
  });
  open();
  expect(await screen.findByRole('link', { name: 'Open Calendar' })).toBeVisible();
  expect(document.documentElement.lang).toBe('de');
  await act(() => signIn('test-b'));
  expect(await screen.findByRole('link', { name: 'Event of B' })).toBeVisible();
  await act(async () => late(Response.json([event('Event of A')])));
  expect(screen.queryByText('Event of A')).toBeNull();
  expect(document.documentElement.lang).toBe('en');
  expect(localeStore('test-a').load()).toBe('de');
});

it('gets the schedule with Try again, and keeps the language when the page opens without the hub', async () => {
  localeStore('test-a').save('de');
  let down = true;
  let allDown = false;
  hub((path, token, params) => {
    if (allDown || (down && path === RECORDS)) throw new TypeError('Failed to fetch');
    return schedule(event('Planning'))(path, token, params);
  });
  const page = open();
  const agenda = within((await screen.findByRole('heading', { name: 'Schedule' })).closest('section')!);
  const again = await agenda.findByRole('button', { name: 'Try again' });
  expect(screen.queryByRole('link', { name: 'Planning' })).toBeNull();
  down = false;
  await userEvent.click(again);
  expect((await times('Planning')).instants).toEqual([starts.toISOString(), ends.toISOString()]);
  page.unmount();
  allDown = true;
  open();
  expect(await screen.findByRole('button', { name: 'Retry Calendar' })).toBeVisible();
  expect(document.documentElement.lang).toBe('de');
  expect(screen.queryByRole('link', { name: 'Planning' })).toBeNull();
});

it('gives no access: a person without Calendar sees no schedule in any language', async () => {
  localeStore('test-a').save('fr');
  const requests = hub(() => Response.json([]));
  open();
  expect(await screen.findByText('Calendar is unavailable for this account.')).toBeVisible();
  expect(requests.paths()).not.toContain(RECORDS);
});

it.each([404, 403])('hides cached records after records GET %i following registry success', async (status) => {
  let response: 'records' | 'refused' | 'offline' = 'records';
  const requests = hub((path) => {
    if (path === '/v1/builtin-apps') return Response.json([calendar]);
    if (path === RECORDS) {
      if (response === 'offline') throw new TypeError('Failed to fetch');
      if (response === 'refused') return Response.json({ detail: 'Refused' }, { status });
      return Response.json([event('Previously visible')]);
    }
    return Response.json([]);
  });
  open();
  expect(await screen.findByRole('link', { name: 'Previously visible' })).toBeVisible();
  const agenda = within(screen.getByRole('region', { name: 'Schedule' }));
  response = 'refused';
  await act(() => vi.advanceTimersByTimeAsync(30_000));
  expect(agenda.queryByRole('link', { name: 'Previously visible' })).toBeNull();
  if (status === 403) expect(agenda.getByRole('status')).toHaveTextContent('Your account is not allowed to see this.');
  else expect(agenda.getByRole('button', { name: 'Try again' })).toBeVisible();
  expect(requests.paths().filter(path => path === RECORDS)).toHaveLength(2);
  response = 'offline';
  await act(() => vi.advanceTimersByTimeAsync(30_000));
  expect(await agenda.findByRole('button', { name: 'Try again' })).toBeVisible();
  expect(agenda.queryByRole('link', { name: 'Previously visible' })).toBeNull();
  expect(new Set(requests.methods())).toEqual(new Set(['GET']));
});

it('keeps an authorized next event through ordinary failure, then requires a fresh success after refusal', async () => {
  let state: 'authorized' | 'offline' | 'refused' | 'reauthorized' = 'authorized';
  hub((path) => {
    if (path !== RECORDS) return Response.json(path === '/v1/builtin-apps' ? [calendar] : []);
    if (state === 'offline') throw new TypeError('Failed to fetch');
    if (state === 'refused') return Response.json({ detail: 'Refused' }, { status: 404 });
    return Response.json([event(state === 'authorized' ? 'Old next event' : 'New next event')]);
  });
  const next = <CalendarAgenda app={calendar as unknown as BuiltinApp} day={new Date(2026, 11, 9, 12)} nextOnly />;
  const page = open(next);
  expect(await screen.findByRole('link', { name: 'Old next event' })).toBeVisible();
  state = 'offline';
  await act(() => vi.advanceTimersByTimeAsync(30_000));
  expect(await screen.findByText(/Showing the last schedule/)).toBeVisible();
  expect(screen.getByRole('link', { name: 'Old next event' })).toBeVisible();
  state = 'refused';
  await act(() => vi.advanceTimersByTimeAsync(30_000));
  expect(screen.queryByRole('link', { name: 'Old next event' })).toBeNull();
  page.unmount();
  state = 'offline';
  open(next);
  const retry = await screen.findByRole('button', { name: 'Try again' });
  expect(screen.queryByRole('link', { name: 'Old next event' })).toBeNull();
  state = 'reauthorized';
  await userEvent.click(retry);
  expect((await times('New next event')).instants).toEqual([starts.toISOString()]);
  expect(screen.queryByRole('link', { name: 'Old next event' })).toBeNull();
});

it('ignores an older page of the same person after a newer records refusal', async () => {
  let state: 'first' | 'paging' | 'refused' = 'first';
  let finishOlderPage: ((answer: Response) => void) | undefined;
  hub((path, _token, params) => {
    if (path !== RECORDS) return Response.json(path === '/v1/builtin-apps' ? [calendar] : []);
    if (params.get('cursor') === 'older') return new Promise<Response>((resolve) => { finishOlderPage = resolve; });
    if (state === 'refused') return Response.json({ detail: 'Refused' }, { status: 404 });
    if (state === 'paging') return Response.json([], { headers: { Link: `<${RECORDS}?cursor=older>; rel="next"` } });
    return Response.json([event('Previously visible')]);
  });
  open();
  expect(await screen.findByRole('link', { name: 'Previously visible' })).toBeVisible();
  state = 'paging';
  await act(() => vi.advanceTimersByTimeAsync(30_000));
  expect(finishOlderPage).toBeTypeOf('function');
  state = 'refused';
  await act(() => vi.advanceTimersByTimeAsync(30_000));
  expect(screen.queryByRole('link', { name: 'Previously visible' })).toBeNull();
  await act(async () => finishOlderPage?.(Response.json([event('Older page')])));
  expect(screen.queryByRole('link', { name: 'Older page' })).toBeNull();
});

describe.each([
  { view: 'Agenda', status: 404, nextOnly: false },
  { view: 'Home next event', status: 403, nextOnly: true },
])('$view with a delayed $status', ({ status, nextOnly }) => {
  it.each(['offline', 'fresh records'] as const)('uses the access decision when the newer request returns %s', async (newer) => {
    let state: 'initial' | 'paging' | 'newer' = 'initial';
    let refuse: ((answer: Response) => void) | undefined;
    hub((path, _token, params) => {
      if (path !== RECORDS) return Response.json(path === '/v1/builtin-apps' ? [calendar] : []);
      if (params.get('cursor') === 'delayed') return new Promise<Response>((resolve) => { refuse = resolve; });
      if (state === 'paging') return Response.json([], { headers: { Link: `<${RECORDS}?cursor=delayed>; rel="next"` } });
      if (state === 'newer' && newer === 'offline') throw new TypeError('Failed to fetch');
      return Response.json([event(state === 'initial' ? 'Cached appointment' : 'Fresh appointment')]);
    });
    open(nextOnly ? <CalendarAgenda app={calendar as unknown as BuiltinApp} day={new Date(2026, 11, 9, 12)} nextOnly /> : undefined);
    expect(await screen.findByRole('link', { name: 'Cached appointment' })).toBeVisible();
    state = 'paging';
    await act(() => vi.advanceTimersByTimeAsync(30_000));
    expect(refuse).toBeTypeOf('function');
    state = 'newer';
    await act(() => vi.advanceTimersByTimeAsync(30_000));
    if (newer === 'offline') {
      expect(await screen.findByText(/Showing the last schedule/)).toBeVisible();
      expect(screen.getByRole('link', { name: 'Cached appointment' })).toBeVisible();
    } else {
      expect(await screen.findByRole('link', { name: 'Fresh appointment' })).toBeVisible();
    }
    await act(async () => refuse?.(Response.json({ detail: 'Refused' }, { status })));
    expect(screen.queryByRole('link', { name: 'Cached appointment' })).toBeNull();
    if (newer === 'fresh records') {
      expect(screen.getByRole('link', { name: 'Fresh appointment' })).toBeVisible();
    } else if (status === 403) {
      expect(screen.getByText('Your account is not allowed to see this.')).toBeVisible();
    } else {
      expect(screen.getByRole('button', { name: 'Try again' })).toBeVisible();
    }
  });
});

it('ignores a delayed refusal from the previous session even when both owners use the same language', async () => {
  let refuse: ((answer: Response) => void) | undefined;
  hub((path, token) => {
    if (path !== RECORDS) return Response.json(path === '/v1/builtin-apps' ? [calendar] : []);
    if (token === 'Bearer test-a') return new Promise<Response>((resolve) => { refuse = resolve; });
    return Response.json([event('Current appointment')]);
  });
  open();
  expect(await screen.findByRole('link', { name: 'Open Calendar' })).toBeVisible();
  expect(refuse).toBeTypeOf('function');
  await act(() => signIn('test-b'));
  expect(await screen.findByRole('link', { name: 'Current appointment' })).toBeVisible();
  await act(async () => refuse?.(Response.json({ detail: 'Refused' }, { status: 404 })));
  expect(screen.getByRole('link', { name: 'Current appointment' })).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull();
});

it('clears the displayed schedule when a discarded success precedes a refusal', async () => {
  let state: 'initial' | 'refusal' | 'empty' | 'offline' | 'fresh' = 'initial';
  const finish = new Map<string, (response: Response) => void>();
  hub((path, _token, params) => {
    if (path !== RECORDS) return Response.json(path === '/v1/builtin-apps' ? [calendar] : []);
    const cursor = params.get('cursor');
    if (cursor) return new Promise<Response>((resolve) => finish.set(cursor, resolve));
    if (state === 'offline') throw new TypeError('Failed to fetch');
    if (state === 'refusal' || state === 'empty') {
      return Response.json([], { headers: { Link: `<${RECORDS}?cursor=${state}>; rel="next"` } });
    }
    return Response.json([event(state === 'initial' ? 'Cached event' : 'Fresh event')]);
  });

  open();
  expect(await screen.findByRole('link', { name: 'Cached event' })).toBeVisible();
  state = 'refusal';
  await act(() => vi.advanceTimersByTimeAsync(30_000));
  expect(finish.has('refusal')).toBe(true);
  state = 'empty';
  await act(() => vi.advanceTimersByTimeAsync(30_000));
  expect(finish.has('empty')).toBe(true);
  state = 'offline';
  await act(() => vi.advanceTimersByTimeAsync(30_000));
  expect(await screen.findByText(/Showing the last schedule/)).toBeVisible();
  await act(async () => finish.get('empty')!(Response.json([])));
  expect(screen.getByRole('link', { name: 'Cached event' })).toBeVisible();

  await act(async () => finish.get('refusal')!(Response.json({ detail: 'Refused' }, { status: 404 })));
  expect(screen.queryByRole('link', { name: 'Cached event' })).toBeNull();
  expect(screen.queryByText(/Showing the last schedule/)).toBeNull();
  await act(() => vi.advanceTimersByTimeAsync(30_000));
  expect(await screen.findByRole('button', { name: 'Try again' })).toBeVisible();
  expect(screen.queryByRole('link', { name: 'Cached event' })).toBeNull();

  state = 'fresh';
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
  expect((await times('Fresh event')).instants).toEqual([starts.toISOString(), ends.toISOString()]);
  expect(screen.queryByRole('link', { name: 'Cached event' })).toBeNull();
});

it('clears Agenda rows and freshness together and isolates pending results across people', async () => {
  let firstState: 'initial' | 'delayed' | 'offline' | 'fresh' = 'initial';
  const pending = new Map<string, (answer: Response) => void>();
  let agenda: hooks.Polled<unknown> | undefined;
  const usePoll = hooks.usePoll;
  vi.spyOn(hooks, 'usePoll').mockImplementation(function useObservedPoll<T>(...args: Parameters<typeof hooks.usePoll<T>>) {
    const polled = usePoll(...args);
    if (args[3]?.clearOnUnavailable) agenda = polled;
    return polled;
  });

  const defer = (label: string) => new Promise<Response>((resolve) => { pending.set(label, resolve); });
  hub((path, token, params) => {
    if (path !== RECORDS) return Response.json(path === '/v1/builtin-apps' ? [calendar] : []);
    if (token === 'Bearer test-b') return defer('second');
    if (params.get('cursor') === 'delayed') return defer('refusal');
    if (firstState === 'delayed') return Response.json([], {
      headers: { Link: `<${RECORDS}?cursor=delayed>; rel="next"` },
    });
    if (firstState === 'offline') throw new TypeError('Failed to fetch');
    return Response.json([event(firstState === 'initial' ? 'Cached appointment' : 'Recovered appointment')]);
  });

  open();
  expect(await screen.findByRole('link', { name: 'Cached appointment' })).toBeVisible();
  const cachedAt = agenda?.fetchedAt;
  expect(cachedAt).toBeTypeOf('number');

  firstState = 'delayed';
  await act(() => vi.advanceTimersByTimeAsync(30_000));
  expect(pending.has('refusal')).toBe(true);
  firstState = 'offline';
  await act(() => vi.advanceTimersByTimeAsync(30_000));
  expect(await screen.findByText(/Showing the last schedule/)).toBeVisible();
  expect(screen.getByRole('link', { name: 'Cached appointment' })).toBeVisible();
  expect(agenda?.fetchedAt).toBe(cachedAt);

  await act(async () => pending.get('refusal')!(Response.json({ detail: 'Refused' }, { status: 404 })));
  expect(screen.queryByRole('link', { name: 'Cached appointment' })).toBeNull();
  expect(agenda?.fetchedAt).toBeUndefined();
  expect(agenda?.asked.fetchedAt).toBeUndefined();

  firstState = 'fresh';
  await userEvent.click(await screen.findByRole('button', { name: 'Try again' }));
  expect(await screen.findByRole('link', { name: 'Recovered appointment' })).toBeVisible();
  expect(agenda?.fetchedAt).toBeTypeOf('number');

  firstState = 'delayed';
  pending.clear();
  await act(() => vi.advanceTimersByTimeAsync(30_000));
  expect(pending.has('refusal')).toBe(true);
  await act(() => signIn('test-b'));
  expect(pending.has('second')).toBe(true);
  expect(screen.queryByRole('link', { name: 'Recovered appointment' })).toBeNull();
  expect(agenda?.fetchedAt).toBeUndefined();

  await act(async () => pending.get('second')!(Response.json([event('Second appointment')])));
  expect(await screen.findByRole('link', { name: 'Second appointment' })).toBeVisible();
  const secondAt = agenda?.fetchedAt;
  expect(secondAt).toBeTypeOf('number');
  await act(async () => pending.get('refusal')!(Response.json({ detail: 'Refused' }, { status: 404 })));
  expect(screen.getByRole('link', { name: 'Second appointment' })).toBeVisible();
  expect(screen.queryByRole('link', { name: 'Recovered appointment' })).toBeNull();
  expect(agenda?.fetchedAt).toBe(secondAt);
});
