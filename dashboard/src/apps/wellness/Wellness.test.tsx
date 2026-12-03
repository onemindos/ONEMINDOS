// SPDX-License-Identifier: Apache-2.0
import { decodeWellnessBody } from '@onemind/sdk';
import { ToastProvider } from '@onemind/ui';
import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { MockApi } from '../../api/mock';
import { AppRoute } from '../../pages/AppRoute';
import { SessionProvider } from '../../session';
import type { BuiltinApp, BuiltinRecord } from '../registry';

const APP = {
  id: 'wellness', name: 'Wellness', state: 'records', route: '/apps/wellness', kinds: ['daily'], roles: ['owner', 'adult'],
} as BuiltinApp;
const RECORDS = '/v1/builtin-apps/wellness/records';
const D1 = { date: '2026-12-01', sleep_minutes: 450, steps: 0, heart_rate_bpm: 65, notes: 'Morning journal' };
const D2 = { date: '2026-12-02', steps: 6000 };

function mount(failOnceFor?: string) {
  const records = new Map<string, BuiltinRecord>();
  const pending: string[] = [];
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  const fetch = vi.fn(async (input: string, init?: RequestInit) => {
    const { pathname } = new URL(input);
    if (pathname === '/v1/builtin-apps') return Response.json([APP]);
    if (pathname === RECORDS && init?.method === 'POST') {
      const data = JSON.parse(String(init.body));
      const key = new Headers(init.headers).get('Idempotency-Key')!;
      pending.push(key);
      if (failOnceFor === data.title) {
        failOnceFor = undefined;
        return Response.json({ error: 'unavailable', message: 'Temporary hub failure' }, { status: 503 });
      }
      const existing = records.get(key);
      if (existing) return Response.json(existing);
      const record = {
        ...data, id: String(records.size + 1), author: 'owner', version: 1, deleted: false,
        created_at: '2026-12-01T16:00:00Z', updated_at: '2026-12-01T16:00:00Z',
      } satisfies BuiltinRecord;
      records.set(key, record);
      return Response.json(record, { status: 201 });
    }
    if (pathname === RECORDS) return Response.json([...records.values()]);
    const record = [...records.values()].find(({ id }) => pathname === `${RECORDS}/${id}`);
    if (record) return Response.json(record);
    return Response.json({ error: 'not_found', message: 'missing' }, { status: 404 });
  });
  vi.stubGlobal('fetch', fetch);
  render(<MemoryRouter initialEntries={[APP.route]}>
    <SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}>
      <ToastProvider><Routes><Route path="/apps/:appId/*" element={<AppRoute />} /></Routes></ToastProvider>
    </SessionProvider>
  </MemoryRouter>);
  return { records, pending };
}

async function chooseFile(user: ReturnType<typeof userEvent.setup>, rows: unknown[]) {
  const text = JSON.stringify(rows);
  const file = new File([text], 'wellness.json', { type: 'application/json' });
  // JSDOM's File implements selection but omits the browser's asynchronous text reader.
  Object.defineProperty(file, 'text', { value: async () => text });
  await user.upload(await screen.findByLabelText('JSON file'), file);
}

afterEach(() => vi.unstubAllGlobals());

it('creates and reads a daily entry without converting a zero to missing data', async () => {
  const { records } = mount();
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'New daily record' }));
  await user.type(screen.getByLabelText('Entry title'), 'Daily measurements');
  fireEvent.change(screen.getByLabelText('Date', { selector: 'input' }), { target: { value: D1.date } });
  await user.type(screen.getByLabelText('Sleep (min)'), String(D1.sleep_minutes));
  await user.type(screen.getByLabelText('Steps'), String(D1.steps));
  await user.type(screen.getByLabelText('Heart rate (bpm)'), String(D1.heart_rate_bpm));
  await user.type(screen.getByLabelText('Notes'), D1.notes);
  await user.click(screen.getByRole('button', { name: 'Save daily record' }));
  expect(await screen.findByText(D1.notes)).toBeInTheDocument();
  expect(screen.getByText('0')).toBeInTheDocument();
  expect(screen.getByText('65 bpm')).toBeInTheDocument();
  const record = records.values().next().value!;
  expect(decodeWellnessBody(record.body).entry).toEqual(D1);
  expect(record.shared_roles).toEqual([]);
  expect(record.shared_agents).toEqual([]);
});

it('validates the complete file before submitting any records', async () => {
  const { pending } = mount();
  const user = userEvent.setup();
  await chooseFile(user, [D1, { ...D2, steps: -1 }]);
  await user.click(screen.getByRole('button', { name: 'Import entries' }));
  expect(await screen.findByText(/Entry 2\. Steps must be a whole number/)).toBeInTheDocument();
  expect(pending).toEqual([]);
});

it('resumes a partial import with the same per-date keys and refreshes the list', async () => {
  const { records, pending } = mount(D2.date);
  const user = userEvent.setup();
  await chooseFile(user, [D1, D2]);
  const upload = screen.getByRole('button', { name: 'Import entries' });
  await user.click(upload);
  expect(await screen.findByText(/^Processed 1 of 2 entries\./)).toBeInTheDocument();
  await user.click(upload);
  expect(await screen.findByText('Processed 2 of 2 entries.')).toBeInTheDocument();
  expect(await screen.findByRole('link', { name: D2.date })).toBeInTheDocument();
  expect(records.size).toBe(2);
  expect(pending).toEqual([`wellness-import:${D1.date}`, `wellness-import:${D2.date}`, `wellness-import:${D1.date}`, `wellness-import:${D2.date}`]);
  expect([...records.values()].every((record) => !record.shared_roles?.length && !record.shared_agents?.length)).toBe(true);
});
