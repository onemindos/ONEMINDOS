// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { FamilyEditor } from './FamilyEditor';

vi.mock('../session', () => ({ useSignedIn: () => ({ token: 'fixture', signOut: vi.fn() }), useSession: () => ({ signOut: vi.fn() }) }));
afterEach(() => vi.unstubAllGlobals());

const editor = (profile: Record<string, unknown>) => ({
  people: [{ id: 'kid', display_name: 'Kid', role: 'child', disabled: false, profile: { birth_date: '2015-04-02', allowed_apps: null, max_age_rating: 12, blocked_tags: ['chat'], timezone: 'Europe/Berlin', windows: null, ...profile } }],
  apps: [{ id: 'notes', name: 'Notes', classification: { min_age: null, tags: [] }, manifest_min_age: 4 }, { id: 'chess', name: 'Chess', classification: { min_age: null, tags: [] }, manifest_min_age: 4 }],
});

function mount(profile: Record<string, unknown> = {}, personId = 'kid') {
  const puts: { path: string; body: Record<string, unknown> }[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    const path = new URL(url).pathname;
    if (path === '/v1/family/editor') return Response.json(editor(profile));
    if (path === '/v1/family/profiles/kid' && init.method === 'PUT') {
      const body = JSON.parse(String(init.body));
      puts.push({ path, body });
      return Response.json(body);
    }
    return Response.json({ error: 'not_found', message: 'no' }, { status: 404 });
  }));
  render(<MemoryRouter><FamilyEditor personId={personId} /></MemoryRouter>);
  return puts;
}

it('shows the current controls and saves a whole profile, keeping birth date and time zone', async () => {
  const puts = mount();
  const u = userEvent.setup();
  const rating = await screen.findByLabelText(/Highest app age rating/);
  expect(rating).toHaveValue('12');
  expect(screen.getByLabelText(/Blocked tags/)).toHaveValue('chat');
  await u.clear(rating);
  await u.type(rating, '7');
  await u.type(screen.getByLabelText(/Blocked tags/), ', games');
  await u.click(screen.getByLabelText('Only the apps I tick'));
  await u.click(screen.getByLabelText('Notes'));
  await u.click(screen.getByLabelText('Only during these times'));
  await u.click(screen.getByRole('button', { name: 'Add a time' }));
  await u.click(screen.getByRole('button', { name: 'Save family controls' }));
  await waitFor(() => expect(puts).toHaveLength(1));
  expect(puts[0]!.body).toEqual({
    birth_date: '2015-04-02', allowed_apps: ['notes'], max_age_rating: 7, blocked_tags: ['chat', 'games'], timezone: 'Europe/Berlin',
    windows: [{ days: [0, 1, 2, 3, 4], start_minute: 480, end_minute: 1200 }],
  });
  expect(await screen.findByText('Saved.')).toBeVisible();
});

it('refuses a bad rating or an empty window before sending, and says why', async () => {
  const puts = mount({ windows: [{ days: [5], start_minute: 600, end_minute: 1440 }] });
  const u = userEvent.setup();
  const rating = await screen.findByLabelText(/Highest app age rating/);
  expect(screen.getByLabelText('Until')).toHaveValue('00:00');
  await u.clear(rating);
  await u.type(rating, '40');
  expect(screen.getByRole('alert')).toHaveTextContent(/0 to 21/);
  expect(screen.getByRole('button', { name: 'Save family controls' })).toBeDisabled();
  await u.clear(rating);
  await u.click(screen.getByLabelText('Sat'));
  expect(screen.getByRole('button', { name: 'Save family controls' })).toBeDisabled();
  expect(puts).toHaveLength(0);
});

it('says so when the person is not one the owner manages', async () => {
  mount({}, 'someone-else');
  expect(await screen.findByText(/not owners/)).toBeVisible();
});
