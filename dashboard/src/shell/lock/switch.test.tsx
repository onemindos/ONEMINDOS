// SPDX-License-Identifier: Apache-2.0
// "Switch person" in the OneMind menu is the screen lock, opened at the sign-in for somebody else.
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import type { OneMindApi } from '../../api/client';
import { SessionProvider } from '../../session';
import { LockScreen } from './LockScreen';
import { readLock, saveLock } from './state';

afterEach(() => sessionStorage.clear());

it('starts at the sign-in for somebody else, and goes back to the lock screen', async () => {
  const makeApi = () => ({ instance: vi.fn().mockResolvedValue({}) } as unknown as OneMindApi);
  render(<SessionProvider deps={{ mock: true, makeApi }}><LockScreen summary={{ boxName: 'Home Hub', waiting: 0, switching: true }} mock={false} /></SessionProvider>);
  expect(await screen.findByRole('heading', { name: 'Switch person' })).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Back to lock screen' }));
  expect(screen.getByRole('button', { name: 'Unlock' })).toBeInTheDocument();
});

it('is a normal lock after a reload', () => {
  saveLock({ boxName: 'Home Hub', waiting: 1, switching: true });
  expect(readLock()).toEqual({ boxName: 'Home Hub', waiting: 1 });
});
