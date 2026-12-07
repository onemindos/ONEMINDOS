// SPDX-License-Identifier: Apache-2.0
// #1735: turning on the authenticator shows ten recovery codes once; a new set can be made with the password.
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import { HttpApi } from '../api/client';
import { IdentityFactors } from './IdentityFactors';

const json = (value: unknown, status = 200) => Response.json(value, { status });
const FIRST = Array.from({ length: 10 }, (_, i) => `AAAA${i}-BBBBB`.replace(/\d/, String.fromCharCode(67 + i)));
const SECOND = FIRST.map((c) => c.replace('BBBBB', 'DDDDD'));

it('shows the recovery codes the hub returns after confirming, once, and makes a new set with the password', async () => {
  const bodies: Record<string, unknown> = {};
  const fetchFn = vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url).pathname;
    bodies[path] = init?.body ? JSON.parse(String(init.body)) : undefined;
    if (path === '/v1/auth/totp/setup') return json({ one_time: { secret: 'test-key', otpauth_uri: 'otpauth://totp/Test' } });
    if (path === '/v1/auth/totp/confirm') return json({ recovery_codes: FIRST });
    if (path === '/v1/auth/totp/recovery-codes') return json({ recovery_codes: SECOND });
    return json({});
  });
  const api = new HttpApi({ token: 'owner-demo', fetchFn });
  render(<IdentityFactors api={api} askPassword explain />);
  const user = userEvent.setup();
  expect(screen.getByText(/approvals ask for your password and a code from the app/)).toBeVisible();
  await user.type(screen.getByLabelText(/Password/), 'a long passphrase');
  await user.click(screen.getByRole('button', { name: 'Add an authenticator app' }));
  expect(await screen.findByRole('img', { name: 'Authenticator setup QR code' })).toBeVisible();
  await user.type(screen.getByLabelText('Six-digit authenticator code'), '012345');
  await user.click(screen.getByRole('button', { name: 'Enable authenticator' }));
  const codes = await screen.findByTestId('recovery-codes');
  expect(within(codes).getAllByRole('listitem')).toHaveLength(10);
  expect(within(codes).getByText(FIRST[0]!)).toBeVisible();
  expect(bodies['/v1/auth/totp/confirm']).toEqual({ code: '012345', recovery_codes: true });

  await user.click(screen.getByRole('button', { name: 'Make new recovery codes' }));
  expect(screen.getByText(/old codes stop working/)).toBeVisible();
  await user.type(screen.getByLabelText(/Password/), 'a long passphrase');
  await user.click(screen.getByRole('button', { name: 'Make new recovery codes' }));
  expect(await screen.findByText(SECOND[0]!)).toBeVisible();
  expect(screen.queryByText(FIRST[0]!)).toBeNull();
  expect(bodies['/v1/auth/totp/recovery-codes']).toEqual({ password: 'a long passphrase' });
});

it('says how many recovery codes are left when the authenticator is already on', () => {
  const api = new HttpApi({ token: 'owner-demo', fetchFn: vi.fn(async () => json({})) });
  const { rerender } = render(<IdentityFactors api={api} totp recoveryLeft={3} />);
  expect(screen.getByText('3 recovery codes left.')).toBeVisible();
  rerender(<IdentityFactors api={api} totp recoveryLeft={0} />);
  expect(screen.getByText(/No recovery codes yet/)).toBeVisible();
});
