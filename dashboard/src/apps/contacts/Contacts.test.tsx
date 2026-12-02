// SPDX-License-Identifier: Apache-2.0
import { decodeContactBody } from '@onemind/sdk';
import { ToastProvider } from '@onemind/ui';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { MockApi } from '../../api/mock';
import { AppRoute } from '../../pages/AppRoute';
import { SessionProvider } from '../../session';
import type { BuiltinApp, BuiltinRecord } from '../registry';

const APP = {
  id: 'contacts', name: 'Contacts', state: 'records', route: '/apps/contacts', kinds: ['contact'], roles: ['owner'],
} as BuiltinApp;
const RECORDS = '/v1/builtin-apps/contacts/records';
const EMAIL = ['fixture', 'example.test'].join('@');
const ID = '00000000-0000-4000-8000-000000000001';
const LEGACY: BuiltinRecord = {
  id: ID, kind: 'contact', title: 'Test contact', body: 'Original note', place_id: 'workshop',
  author: 'owner', version: 1, deleted: false, created_at: '2026-12-01T16:00:00Z', updated_at: '2026-12-01T16:00:00Z',
};

function mount(initial?: BuiltinRecord) {
  let record = initial;
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  const fetch = vi.fn(async (input: string, init?: RequestInit) => {
    const { pathname, searchParams } = new URL(input);
    if (pathname === '/v1/builtin-apps') return Response.json([APP]);
    if (pathname === '/v1/sites') return Response.json([{ id: 'workshop', name: 'Workshop' }]);
    if (pathname === RECORDS && init?.method === 'POST') {
      record = { ...LEGACY, ...JSON.parse(String(init.body)) };
      return Response.json(record, { status: 201 });
    }
    if (pathname === RECORDS) {
      const q = searchParams.get('q');
      return Response.json(record && (!q || record.body?.includes(q)) ? [record] : []);
    }
    if (pathname === `${RECORDS}/${ID}` && record) {
      if (init?.method === 'PUT') record = { ...record, ...JSON.parse(String(init.body)), version: record.version + 1 };
      return Response.json(record);
    }
    return Response.json({ error: 'not_found', message: 'missing' }, { status: 404 });
  });
  vi.stubGlobal('fetch', fetch);
  render(<MemoryRouter initialEntries={[APP.route]}>
    <SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}>
      <ToastProvider><Routes><Route path="/apps/:appId/*" element={<AppRoute />} /></Routes></ToastProvider>
    </SessionProvider>
  </MemoryRouter>);
  return fetch;
}

afterEach(() => vi.unstubAllGlobals());

it('creates contact details and a place link, then finds the person by email', async () => {
  const fetch = mount();
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'New contact' }));
  await user.type(screen.getByLabelText('Name'), 'Test contact');
  await user.type(screen.getByLabelText('Phone'), '202-555-0134');
  await user.type(screen.getByLabelText('Email'), EMAIL);
  await user.type(screen.getByLabelText('Address'), 'Fixture Lane');
  await user.type(screen.getByLabelText('Place'), 'workshop');
  await user.click(screen.getByRole('button', { name: 'Save contact' }));
  expect(await screen.findByText(EMAIL)).toBeInTheDocument();
  expect(screen.getByText('202-555-0134')).toBeInTheDocument();
  expect(screen.getByText('Fixture Lane')).toBeInTheDocument();
  expect(await screen.findByText('Place · Workshop')).toBeInTheDocument();
  const sent = fetch.mock.calls.find(([, init]) => init?.method === 'POST')?.[1];
  expect(JSON.parse(String(sent?.body))).toMatchObject({ kind: 'contact', place_id: 'workshop' });
  await user.click(screen.getByRole('link', { name: 'All contacts' }));
  await user.type(await screen.findByRole('searchbox'), EMAIL);
  await user.click(screen.getByRole('button', { name: 'Search' }));
  expect(await screen.findByRole('link', { name: 'Test contact' })).toBeInTheDocument();
  expect(fetch.mock.calls.some(([url]) => new URL(url).searchParams.get('q') === EMAIL)).toBe(true);
});

it('edits a free-text contact without losing its notes or place link', async () => {
  const fetch = mount(LEGACY);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('link', { name: 'Test contact' }));
  expect(await screen.findByText(LEGACY.body)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Edit contact' }));
  expect(screen.getByLabelText('Notes')).toHaveValue(LEGACY.body);
  await user.type(screen.getByLabelText('Email'), EMAIL);
  await user.click(screen.getByRole('button', { name: 'Save contact' }));
  expect(await screen.findByText(EMAIL)).toBeInTheDocument();
  const sent = fetch.mock.calls.find(([, init]) => init?.method === 'PUT')?.[1];
  const edited = JSON.parse(String(sent?.body));
  expect(edited).toMatchObject({ place_id: 'workshop', version: 1 });
  expect(decodeContactBody(edited.body)).toMatchObject({ notes: LEGACY.body, email: EMAIL });
});
