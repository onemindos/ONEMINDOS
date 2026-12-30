// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { MockApi } from '../api/mock';
import { CalendarAgenda } from '../apps/calendar/presentation';
import type { BuiltinApp } from '../apps/registry';
import { LanguagePicker } from '../pages/LanguagePicker';
import { SessionProvider } from '../session';
import { LockScreen } from '../shell/lock/LockScreen';
import { formatDate, registerLocale, setLocale, unregisterLocale } from './index';
import { agendaDateLocale } from './agendaDate';
import { LocaleProvider } from './LocaleProvider';
import { localeStore } from './localeStore';

const person = 'sample-person';
const explicit = 'en-US-u-hc-h23';
const options = { hour: 'numeric', minute: '2-digit' } as const;
const start = new Date(2026, 11, 9, 18, 5);
const end = new Date(2026, 11, 9, 19, 5);
const calendar = { id: 'calendar', name: 'Calendar', state: 'records', route: '/apps/calendar', kinds: ['event'], roles: ['owner'] } as BuiltinApp;

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  unregisterLocale('de');
  unregisterLocale(explicit);
  setLocale('en');
});

function signedIn(child: React.ReactNode, locale: string) {
  localeStore(person).save(locale);
  sessionStorage.setItem('onemind.token', person);
  return render(<MemoryRouter>
    <SessionProvider deps={{ mock: true, makeApi: () => new MockApi('owner-demo'),
      knownPrincipal: () => ({ id: person, kind: 'person', role: 'owner' }) }}>
      <LocaleProvider person={person}>{child}</LocaleProvider>
    </SessionProvider>
  </MemoryRouter>);
}

it.each([
  ['en-Cyrl-GB-u-ca-buddhist-hc-h23-nu-arab', 'en', 'en-GB-u-hc-h23'],
  ['en-US-u-hc-h12', 'de', 'de'],
  ['en-GB-u-hc-h12', explicit, explicit],
])('renders Agenda in the chosen %s-compatible formatting (%s)', async (browser, selected, expected) => {
  vi.spyOn(navigator, 'languages', 'get').mockReturnValue([browser]);
  registerLocale('de', 'Deutsch', {});
  registerLocale(explicit, 'US English', {});
  vi.stubGlobal('fetch', vi.fn(async () => Response.json([{
    id: 'sample-event', title: 'Sample event', kind: 'event',
    body: JSON.stringify({ schema_version: 'onemind.calendar-event/v1', starts_at: start.toISOString(), ends_at: end.toISOString(), notes: '', reminder_minutes: null }),
  }])));
  signedIn(<CalendarAgenda app={calendar} day={start} />, selected);
  const link = await screen.findByRole('link', { name: 'Sample event' });
  expect(link).toHaveAttribute('href', '/apps/calendar/records/sample-event');
  const times = [...link.closest('li')!.querySelectorAll('time')];
  expect(times.map(node => node.getAttribute('datetime'))).toEqual([start.toISOString(), end.toISOString()]);
  expect(times.map(node => node.textContent)).toEqual([start, end].map(date => new Intl.DateTimeFormat(expected, options).format(date)));
  expect(document.documentElement.lang).toBe(selected);
});

it('previews regional dates and catalog numbers without changing the saved selection', async () => {
  vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['en-Cyrl-GB-u-ca-buddhist-hc-h23-nu-arab']);
  signedIn(<LanguagePicker />, 'en');
  const list = screen.getByRole('list', { name: 'Preview' });
  const sample = new Date(2026, 11, 31, 18, 5);
  const row = within(list).getByRole('listitem');
  expect(row).toHaveTextContent('English');
  expect(row.textContent).toContain(new Intl.DateTimeFormat('en-GB-u-hc-h23', { dateStyle: 'full', timeStyle: 'short' }).format(sample));
  expect(row.textContent).toContain(new Intl.NumberFormat('en').format(1234567.5));
  expect(localeStore(person).load()).toBe('en');
  expect(screen.getByRole('combobox', { name: 'Interface language' })).toHaveValue('en');
});

it('keeps the signed-out formatter and lock date on the catalog default', () => {
  vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['en-GB-u-ca-buddhist-hc-h23-nu-arab']);
  vi.spyOn(Date, 'now').mockReturnValue(start.getTime());
  const { container } = render(<LocaleProvider person={null}><LockScreen summary={{ boxName: 'Sample box' }} mock /></LocaleProvider>);
  const time = container.querySelector('time');
  expect(time).toHaveAttribute('datetime', start.toISOString());
  expect(time?.textContent).toBe(new Intl.DateTimeFormat('en', { timeStyle: 'short' }).format(start));
  expect(formatDate(start, options)).toBe(new Intl.DateTimeFormat('en', options).format(start));
  expect(document.documentElement.lang).toBe('en');
  expect(new Intl.DateTimeFormat(agendaDateLocale('en'), { ...options, hour12: true }).resolvedOptions().hour12).toBe(true);
});
