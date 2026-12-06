// SPDX-License-Identifier: Apache-2.0
// D-045 (founder, 2026-12-06): password-only approvals for now. The prompt asks for the password alone.
import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { askApprovalPassword, VerificationHost } from './verification';

describe('askApprovalPassword', () => {
  it('shows only a password field and resolves with what was typed', async () => {
    render(<VerificationHost />);
    let answer: Promise<string> | undefined;
    act(() => { answer = askApprovalPassword({ op: 'approve act_1', target: 'act_1', body: {}, required_level: 'L1', box: null }); });
    expect(await screen.findByLabelText('Password')).toBeTruthy();
    expect(screen.queryByLabelText('Six-digit authenticator code')).toBeNull();
    expect(screen.getByText(/add an authenticator app or a passkey later/i)).toBeTruthy();
    const submit = screen.getByRole('button', { name: 'Approve with password' });
    expect((submit as HTMLButtonElement).disabled).toBe(true);
    await userEvent.type(screen.getByLabelText('Password'), 'a test passphrase');
    await userEvent.click(submit);
    await expect(answer).resolves.toBe('a test passphrase');
  });

  it('rejects when cancelled, so nothing is approved', async () => {
    render(<VerificationHost />);
    let answer: Promise<string> | undefined;
    act(() => { answer = askApprovalPassword({ op: 'approve act_2', target: 'act_2', body: {}, required_level: 'L1', box: null }); });
    const outcome = answer!.then(() => 'approved', (e: { reason?: string }) => e.reason);
    await userEvent.click(await screen.findByRole('button', { name: 'Cancel' }));
    expect(await outcome).toBe('cancelled');
  });
});
