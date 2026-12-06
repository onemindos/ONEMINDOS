// SPDX-License-Identifier: Apache-2.0
// D-046: Settings > Permissions says in plain words when approvals use the password (password_bootstrap).
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';

const me = vi.fn();
vi.mock('../../session', () => ({ useSignedIn: () => ({ api: { me } }) }));

import { FactorPolicyNote } from './PermissionsPage';

describe('FactorPolicyNote', () => {
  it('says approvals use the password while the policy covers this account', async () => {
    me.mockResolvedValue({ step_up: { policy: 'password_bootstrap', password_bootstrap_enabled: true } });
    render(<MemoryRouter><FactorPolicyNote /></MemoryRouter>);
    expect(await screen.findByText(/Approvals use your password\. Add an authenticator or passkey to protect high-risk actions\./)).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Add one' }).getAttribute('href')).toBe('/settings/sign-in-keys');
  });

  it('shows nothing once the account has a stronger factor', async () => {
    me.mockResolvedValue({ step_up: { policy: 'levels' } });
    render(<MemoryRouter><FactorPolicyNote /></MemoryRouter>);
    await Promise.resolve();
    expect(screen.queryByTestId('factor-policy')).toBeNull();
  });
});
