// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { FamilyAppRating } from './FamilyAppRating';

vi.mock('../session', () => ({ useSignedIn: () => ({ token: 'fixture', signOut: vi.fn() }), useSession: () => ({ signOut: vi.fn() }) }));
afterEach(() => vi.unstubAllGlobals());

it('reads an app rating and saves a new age and tags', async () => {
  const puts: unknown[] = [];
  let rating = { min_age: null as number | null, tags: [] as string[] };
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    expect(new URL(String(url)).pathname).toBe('/v1/family/apps/notes');
    if (init?.method === 'PUT') { rating = JSON.parse(String(init.body)); puts.push(rating); }
    return Response.json(rating);
  }));
  render(<FamilyAppRating appId="notes" appName="Notes" />);
  const user = userEvent.setup();
  expect(await screen.findByText(/hidden from anyone who has an age limit/)).toBeVisible();
  await user.type(screen.getByLabelText(/Youngest suitable age/), '12');
  await user.type(screen.getByLabelText(/Tags/), 'social, chat, social');
  await user.click(screen.getByRole('button', { name: 'Save rating' }));
  await waitFor(() => expect(puts).toEqual([{ min_age: 12, tags: ['social', 'chat'] }]));
  expect(await screen.findByText('Saved.')).toBeVisible();
});

it('refuses an age above 21 without sending it', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => Response.json({ min_age: null, tags: [] })));
  render(<FamilyAppRating appId="notes" appName="Notes" />);
  await userEvent.setup().type(await screen.findByLabelText(/Youngest suitable age/), '30');
  expect(screen.getByRole('alert')).toHaveTextContent('whole number from 0 to 21');
  expect(screen.getByRole('button', { name: 'Save rating' })).toBeDisabled();
});
