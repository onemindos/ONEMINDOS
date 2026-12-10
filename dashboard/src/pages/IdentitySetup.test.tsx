// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { HttpApi } from '../api/client';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { BoxCodeHost } from '../lib/boxcode';
import * as webauthn from '../lib/webauthn';
import { SessionProvider } from '../session';
import { IdentityFactors } from './IdentityFactors';

type Route = (method: string, path: string, body: unknown, headers: Headers) => Response | undefined;
const challenge = { challenge_id: 'screen-challenge', expires_at: '2030-01-01T00:02:00Z' };
const json = (value: unknown, status = 200) => Response.json(value, { status });

function mount(route: Route, pending: () => boolean = () => false) {
  const deps = {
    mock: false,
    knownPrincipal: (token: string) => DEMO_TOKENS[token],
    makeApi(token: string) {
      const http = new HttpApi({ token, fetchFn: async (url, init) => {
        const answer = route(init?.method ?? 'GET', new URL(url, window.location.origin).pathname,
          init?.body ? JSON.parse(String(init.body)) : undefined, new Headers(init?.headers));
        return answer ?? json({ error: 'not_found', message: 'No handler in this test.' }, 404);
      } });
      const client = new MockApi(token);
      const me = client.me.bind(client);
      return Object.assign(client, {
        setupStatus: http.setupStatus, setupOptions: http.setupOptions, setupAtBox: http.setupAtBox,
        setupKit: http.setupKit, finishSetup: http.finishSetup, recoveryOptions: http.recoveryOptions,
        resetPasswordAtBox: http.resetPasswordAtBox, loginPassword: http.loginPassword.bind(http), enrol: http.enrol.bind(http),
        updateIdentityEmail: http.updateIdentityEmail, emailOptions: http.emailOptions, verifyIdentityEmail: http.verifyIdentityEmail,
        setupTotp: http.setupTotp, confirmTotp: http.confirmTotp, disableTotp: http.disableTotp,
        me: async () => ({ ...await me(), setup_pending: pending() }),
      });
    },
  };
  return render(<MemoryRouter><SessionProvider deps={deps}><App mock={false} /></SessionProvider></MemoryRouter>);
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, '', '/');
});

it('uses the screen during first run and waits for a file download and explicit kit confirmation', async () => {
  let pending = false;
  const call = vi.fn<Route>((method, path) => {
    if (path === '/v1/auth/setup/status') return json({ state: 'unclaimed', screen: true });
    if (path === '/v1/auth/setup/options') return json(challenge);
    if (path === '/v1/auth/setup') { pending = true; return json({ access_token: 'owner-demo' }, 201); }
    if (method === 'POST' && path === '/v1/auth/setup/kit') return json({ recovery_code: 'test-kit-code', disk_recovery_key: 'test-disk-key', owner_key: 'test-owner-key', owner_key_check: 'WXYZ' });
    if (path === '/v1/auth/setup/finish') { pending = false; return new Response(null, { status: 204 }); }
  });
  const download = vi.fn();
  vi.stubGlobal('URL', class extends URL {
    static createObjectURL = download.mockReturnValue('blob:https://box.local/test');
    static revokeObjectURL = vi.fn();
  });
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined);
  mount(call, () => pending);
  const user = userEvent.setup();
  // A box nobody owns yet opens on its setup by itself (onboarding pass 2026-12-08): no sign-in form to get past.
  await user.click(await screen.findByRole('button', { name: 'Show a code on the box' }));
  expect(screen.queryByLabelText('Username')).toBeNull();
  expect(screen.queryByLabelText('Your name')).toBeNull();
  await user.type(await screen.findByLabelText(/Code on the box/), '012345');
  await user.click(screen.getByRole('button', { name: 'Continue' }));
  await user.type(screen.getByLabelText('Your name'), 'Bea Example');
  await user.click(screen.getByLabelText(/^Password/));
  await user.paste('a long passphrase');
  await user.click(screen.getByRole('button', { name: 'Create the owner' }));
  expect(await screen.findByRole('heading', { name: 'Finish setting up your account' })).toBeVisible();
  expect(call.mock.calls.find(([, path]) => path === '/v1/auth/setup')?.[2]).toEqual({
    challenge_id: 'screen-challenge', box_code: '012345', username: 'bea-example', display_name: 'Bea Example', password: 'a long passphrase', client: 'app',
  });
  // D-045: with no passkey or authenticator yet, setup says approvals will ask for the password.
  expect(screen.getByText(/approving an install or a change on your home network asks for your password each time/i)).toBeVisible();
  // The optional steps can all be skipped.
  await user.click(screen.getByRole('button', { name: 'Continue to recovery kit' }));
  expect(await screen.findByText('test-disk-key')).toBeVisible();
  // The follow-up "setup saving the recovery key into your kit": the owner key and its check group are on the same page.
  expect(screen.getByText('test-owner-key')).toBeVisible();
  expect(screen.getByText('WXYZ')).toBeVisible();
  const confirm = screen.getByRole('checkbox', { name: 'I saved the recovery kit somewhere safe' });
  const finish = screen.getByRole('button', { name: 'Finish' });
  expect(confirm).toBeDisabled();
  expect(finish).toBeDisabled();
  await user.click(screen.getByRole('button', { name: 'Download kit' }));
  expect(download).toHaveBeenCalledWith(expect.any(Blob));
  expect(click.mock.instances[0]).toHaveProperty('download', 'onemind-recovery-kit.txt');
  expect(finish).toBeDisabled();
  await user.click(confirm);
  await user.click(finish);
  await waitFor(() => expect(call.mock.calls.find(([, path]) => path === '/v1/auth/setup/finish')?.[2]).toEqual({
    saved: true, method: 'download', recovery_code: 'test-kit-code',
  }));
  expect(call.mock.calls.find(([, path]) => path === '/v1/auth/setup/kit')?.[3].get('Authorization')).toBe('Bearer owner-demo');
  expect(JSON.stringify({ ...window.sessionStorage, ...window.localStorage })).not.toContain('test-kit-code');
  expect(JSON.stringify({ ...window.sessionStorage, ...window.localStorage })).not.toContain('test-owner-key');
});

it('renews the screen code from owner details and submits the replacement', async () => {
  let codeRequests = 0;
  let pending = false;
  const call = vi.fn<Route>((_method, path) => {
    if (path === '/v1/auth/setup/status') return json({ state: 'unclaimed', screen: true });
    if (path === '/v1/auth/setup/options') return json(codeRequests++ === 0 ? challenge : { ...challenge, challenge_id: 'replacement-challenge' });
    if (path === '/v1/auth/setup') {
      pending = true;
      return json({ access_token: 'owner-demo' }, 201);
    }
  });
  mount(call, () => pending);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Show a code on the box' }));
  await user.type(await screen.findByLabelText(/Code on the box/), '012345');
  await user.click(screen.getByRole('button', { name: 'Continue' }));
  await user.type(screen.getByLabelText('Your name'), 'Bea Example');
  const details = screen.getByLabelText('Your name').closest('form')!;
  for (const field of details.querySelectorAll('input[autocomplete="new-password"]')) {
    await user.type(field, 'a long passphrase');
  }

  await user.click(screen.getByRole('button', { name: 'Show a new code' }));
  const digits = await screen.findByLabelText(/Code on the box/);
  expect(digits).toHaveValue('');
  expect(digits).toHaveFocus();
  expect(codeRequests).toBe(2);
  expect(call.mock.calls.some(([, path]) => path === '/v1/auth/setup')).toBe(false);
  await user.type(digits, '654321');
  await user.click(screen.getByRole('button', { name: 'Continue' }));
  expect(screen.getByLabelText('Your name')).toHaveValue('Bea Example');
  expect(screen.getByLabelText(/^Password/)).toHaveValue('a long passphrase');
  await user.click(screen.getByRole('button', { name: 'Create the owner' }));
  expect(await screen.findByRole('heading', { name: 'Finish setting up your account' })).toBeVisible();
  expect(call.mock.calls.filter(([, path]) => path === '/v1/auth/setup').map(([, , body]) => body)).toEqual([
    expect.objectContaining({ challenge_id: 'replacement-challenge', box_code: '654321' }),
  ]);
});

it.each(['print', 'paper'] as const)('confirms a saved encrypted recovery kit from %s after a reboot clears the handoff', async (savedMethod) => {
  let pending = true;
  const call = vi.fn<Route>((method, path, body) => {
    if (path === '/v1/auth/setup/status') return json({ state: 'pending', screen: true });
    if (path === '/v1/auth/setup/kit') return json({
      error: 'unavailable', reason: 'disk_recovery_key_missing', message: 'The disk key handoff was lost.',
    }, 503);
    if (method === 'POST' && path === '/v1/auth/setup/finish') {
      expect(body).toEqual({ saved: true, method: savedMethod, recovery_code: 'saved-account-code', disk_recovery_key: 'saved-disk-key' });
      pending = false;
      return new Response(null, { status: 204 });
    }
  });
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  if (savedMethod === 'paper') window.sessionStorage.setItem('onemind.kiosk', '1');
  mount(call, () => pending);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Continue to recovery kit' }));
  const confirm = await screen.findByRole('button', { name: 'Confirm saved kit' });
  expect(confirm).toBeDisabled();
  await user.type(screen.getByLabelText('Recovery code'), 'saved-account-code');
  await user.type(screen.getByLabelText('Disk recovery key'), 'saved-disk-key');
  const method = screen.getByLabelText('How did you save the kit?');
  if (savedMethod === 'paper') expect(method).toHaveValue('paper');
  else await user.selectOptions(method, 'print');
  await user.click(confirm);
  await waitFor(() => expect(pending).toBe(false));
  expect(JSON.stringify({ ...window.sessionStorage, ...window.localStorage })).not.toContain('saved-disk-key');
});

it('verifies a private paper copy before finishing owner setup on the native screen', async () => {
  let pending = true;
  const call = vi.fn<Route>((method, path) => {
    if (path === '/v1/auth/setup/status') return json({ state: 'pending', screen: true });
    if (method === 'POST' && path === '/v1/auth/setup/kit') return json({
      recovery_code: 'fixture-account', disk_recovery_key: 'fixture-disk', owner_key: 'fixture-owner', owner_key_check: 'WXYZ',
    });
    if (method === 'POST' && path === '/v1/auth/setup/finish') {
      pending = false;
      return new Response(null, { status: 204 });
    }
  });
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  window.sessionStorage.setItem('onemind.kiosk', '1');
  mount(call, () => pending);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Continue to recovery kit' }));
  expect(await screen.findByText(/Write each value below on paper/)).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Download kit' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Print kit' })).not.toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Verify paper copy' }));
  expect(screen.queryByText('fixture-account')).not.toBeInTheDocument();
  expect(screen.queryByText('fixture-owner')).not.toBeInTheDocument();
  const finish = screen.getByRole('button', { name: 'Finish' });
  const confirmed = screen.getByRole('checkbox', { name: 'I saved the recovery kit somewhere safe' });
  expect(confirmed).toBeDisabled();
  expect(finish).toBeDisabled();
  await user.type(screen.getByLabelText('Recovery code'), 'fixture-account');
  await user.type(screen.getByLabelText('Disk recovery key'), 'fixture-disk');
  await user.type(screen.getByLabelText(/^Owner recovery key/), 'wrong-key');
  await user.type(screen.getByLabelText('Check group'), 'WXYZ');
  expect(finish).toBeDisabled();
  await user.click(confirmed);
  await user.click(finish);
  expect(screen.getByRole('alert')).toHaveTextContent('The entries do not match this kit.');
  expect(call.mock.calls.some(([, path]) => path === '/v1/auth/setup/finish')).toBe(false);
  await user.clear(screen.getByLabelText(/^Owner recovery key/));
  await user.type(screen.getByLabelText(/^Owner recovery key/), 'fixture-owner');
  await user.click(finish);
  await waitFor(() => expect(call.mock.calls.find(([, path]) => path === '/v1/auth/setup/finish')?.[2]).toEqual({
    saved: true, method: 'paper', recovery_code: 'fixture-account',
  }));
  const stored = JSON.stringify({ ...window.sessionStorage, ...window.localStorage });
  for (const value of ['fixture-account', 'fixture-disk', 'fixture-owner']) expect(stored).not.toContain(value);
});

it('puts the password form first and explains the outside-network factor requirement', async () => {
  const submit = vi.fn<Route>((_method, path) => {
    if (path === '/v1/auth/setup/status') return json({ state: 'ready', screen: true });
    if (path === '/v1/auth/login') return json({ error: 'unauthenticated', reason: 'remote_factor_required', message: 'Away from home, use an authenticator or passkey.' }, 401);
  });
  mount(submit);
  const user = userEvent.setup();
  await user.type(screen.getByLabelText('Username'), 'bea');
  await user.type(screen.getByLabelText('Password'), 'a long passphrase');
  await user.click(screen.getByRole('button', { name: 'Log in' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Away from home, use an authenticator or passkey.');
  expect(submit.mock.calls.find(([, path]) => path === '/v1/auth/login')?.[2]).toMatchObject({ username: 'bea', password: 'a long passphrase' });
});

it('resets a password with both codes and lets the owner print the replacement recovery code', async () => {
  const call = vi.fn<Route>((_method, path) => {
    if (path === '/v1/auth/setup/status') return json({ state: 'ready', screen: true });
    if (path === '/v1/auth/recovery/options') return json(challenge);
    if (path === '/v1/auth/recovery/reset') return json({ recovery_code: 'replacement-test-code' });
  });
  const print = vi.spyOn(window, 'print').mockImplementation(() => undefined);
  mount(call);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Forgot your password?' }));
  await user.type(screen.getByLabelText('Username'), 'bea');
  await user.click(screen.getByRole('button', { name: 'Show a code on the box' }));
  await user.type(await screen.findByLabelText(/Code on the box/), '012345');
  expect(screen.getByRole('button', { name: 'Reset password' })).toBeDisabled();
  await user.type(screen.getByLabelText('Recovery code'), 'saved-test-code');
  await user.type(screen.getByLabelText(/^Password/), 'replacement passphrase');
  await user.click(screen.getByRole('button', { name: 'Reset password' }));
  const main = await screen.findByRole('main');
  expect(await within(main).findByText('replacement-test-code')).toBeVisible();
  expect(call.mock.calls.find(([, path]) => path === '/v1/auth/recovery/reset')?.[2]).toEqual({
    challenge_id: 'screen-challenge', box_code: '012345', recovery_code: 'saved-test-code', new_password: 'replacement passphrase',
  });
  await user.click(screen.getByRole('button', { name: 'Print kit' }));
  expect(print).toHaveBeenCalledOnce();
  await user.click(screen.getByRole('checkbox', { name: 'I saved the recovery kit somewhere safe' }));
  await user.click(screen.getByRole('button', { name: 'Finish' }));
  expect(screen.queryByText('replacement-test-code')).toBeNull();
});

it('accepts an invite link and offers optional authenticator enrolment for the new account', async () => {
  window.history.replaceState(null, '', '/#enrol=invite-test-code');
  const call = vi.fn<Route>((_method, path) => {
    if (path === '/v1/auth/setup/status') return json({ state: 'ready', screen: true });
    if (path === '/v1/auth/enrol') return json({ access_token: 'adult-demo' }, 201);
    if (path === '/v1/auth/totp/setup') return json({ one_time: { secret: 'test-key', otpauth_uri: 'otpauth://totp/Test' } });
    if (path === '/v1/auth/totp/confirm') return new Response(null, { status: 204 });
  });
  mount(call);
  const user = userEvent.setup();
  expect(await screen.findByLabelText('Invite code')).toHaveValue('invite-test-code');
  expect(window.location.hash).toBe('');
  await user.type(screen.getByLabelText('Username'), 'bea');
  await user.type(screen.getByLabelText(/^Password/), 'a long passphrase');
  await user.click(screen.getByRole('button', { name: 'Join' }));
  expect(await screen.findByRole('heading', { name: 'Set up your sign-in methods' })).toBeVisible();
  expect(call.mock.calls.find(([, path]) => path === '/v1/auth/enrol')?.[2]).toMatchObject({ code: 'invite-test-code', username: 'bea', password: 'a long passphrase' });
  await user.click(screen.getByRole('button', { name: 'Add an authenticator app' }));
  expect(await screen.findByRole('img', { name: 'Authenticator setup QR code' })).toBeVisible();
  await user.type(screen.getByLabelText('Six-digit authenticator code'), '012345');
  await user.click(screen.getByRole('button', { name: 'Enable authenticator' }));
  expect(await screen.findByText('Authenticator enabled.')).toBeVisible();
  // #1735: the dashboard asks for recovery codes; a hub from before them answers 204 and setup still finishes.
  expect(call.mock.calls.find(([, path]) => path === '/v1/auth/totp/confirm')?.[2]).toEqual({ code: '012345', recovery_codes: true });
  expect(screen.queryByTestId('recovery-codes')).toBeNull();
  expect(screen.getByRole('button', { name: 'Go to your dashboard' })).toBeEnabled();
});

it('leaves email optional when SMTP is unavailable and verifies it only with the returned challenge and email code', async () => {
  const email = ['owner', 'example.test'].join('@');
  let smtpReady = false;
  const fetchRequest = vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url).pathname;
    if (path === '/v1/auth/email/options') return smtpReady ? json(challenge)
      : json({ error: 'conflict', reason: 'smtp_unavailable', message: 'Configure your own SMTP server to send email.' }, 409);
    if (path === '/v1/auth/email/verify' && init?.method === 'POST') return new Response(null, { status: 204 });
    return json({});
  });
  const api = new HttpApi({ token: 'owner-demo', fetchFn: fetchRequest });
  render(<IdentityFactors api={api} offerEmail email={email} />);
  const user = userEvent.setup();
  expect(screen.getByText(`${email} (unverified)`)).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Send verification code' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Configure your own SMTP server to send email.');
  expect(screen.queryByLabelText('Code from your email')).toBeNull();
  expect(screen.getByRole('button', { name: 'Add an authenticator app' })).toBeEnabled();
  smtpReady = true;
  await user.click(screen.getByRole('button', { name: 'Send verification code' }));
  await user.type(await screen.findByLabelText('Code from your email'), '012345');
  await user.click(screen.getByRole('button', { name: 'Verify email address' }));
  expect(await screen.findByText('Email address verified.')).toBeVisible();
  const verify = fetchRequest.mock.calls.find(([url]) => new URL(url).pathname === '/v1/auth/email/verify');
  expect(JSON.parse(String(verify?.[1]?.body))).toEqual({ challenge_id: 'screen-challenge', code: '012345' });
});

it('enrols an everyday passkey directly and tries a proven key again with fresh options and the screen code', async () => {
  vi.spyOn(webauthn, 'webauthnSupported').mockReturnValue(true);
  const ceremony = vi.spyOn(webauthn, 'createPasskey').mockImplementation(async ({ challenge }) => ({ id: challenge }));
  let options = 0;
  const submitted: unknown[] = [];
  const api = new HttpApi({ token: 'owner-demo', fetchFn: async (url, init) => {
    const path = new URL(url).pathname;
    if (path === '/v1/auth/passkeys/register/options') {
      const id = `passkey-${++options}`;
      return json({ ...challenge, challenge_id: id, publicKey: { challenge: id }, box_code_if_proven: true });
    }
    if (path === '/v1/auth/passkeys/register') {
      const body = JSON.parse(String(init?.body));
      submitted.push(body);
      if (body.credential.id === 'passkey-2') return json({ error: 'unauthenticated', reason: 'box_code_required', message: 'Use the code on the box.' }, 401);
      return json({ credential_id: body.credential.id, level: body.box_code ? 'L2' : 'L1' }, 201);
    }
    return json({ error: 'not_found', message: 'Not found.' }, 404);
  } });
  const { rerender } = render(<><IdentityFactors key="everyday" api={api} offerPasskey /><BoxCodeHost /></>);
  const user = userEvent.setup();
  await user.click(screen.getByRole('button', { name: 'Add a passkey' }));
  expect(await screen.findByText('Passkey added.')).toBeVisible();
  expect(screen.queryByRole('alertdialog')).toBeNull();
  expect(submitted).toEqual([{ credential: { id: 'passkey-1' } }]);

  rerender(<><IdentityFactors key="proven" api={api} offerPasskey /><BoxCodeHost /></>);
  await user.click(screen.getByRole('button', { name: 'Add a passkey' }));
  const dialog = within(await screen.findByRole('alertdialog', { name: 'Confirm at the box' }));
  expect(options).toBe(3);
  expect(ceremony).toHaveBeenCalledTimes(2);
  await user.type(dialog.getByLabelText("Code on the box's screen"), '482913');
  await user.click(dialog.getByRole('button', { name: 'Continue' }));
  expect(await screen.findByText('Passkey added.')).toBeVisible();
  expect(ceremony.mock.calls).toEqual(['passkey-1', 'passkey-2', 'passkey-3'].map((id) => [{ challenge: id }]));
  expect(submitted).toEqual([
    { credential: { id: 'passkey-1' } },
    { credential: { id: 'passkey-2' } },
    { credential: { id: 'passkey-3' }, box_code: '482913' },
  ]);
});

it('opens setup on a box nobody owns yet, and Back to sign in stays on the sign-in form', async () => {
  mount((_method, path) => (path === '/v1/auth/setup/status' ? json({ state: 'unclaimed', screen: true }) : undefined));
  const user = userEvent.setup();
  expect(await screen.findByRole('heading', { name: 'Set up this box' })).toBeVisible();
  expect(screen.queryByRole('link', { name: 'Set up on another device' })).toBeNull();
  expect(screen.queryByLabelText('Username')).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Back to sign in' }));
  expect(await screen.findByLabelText('Username')).toBeVisible();
  // It does not bounce back: the first-time link is still there for whoever wants it.
  expect(screen.getByRole('button', { name: /first time on this box/i })).toBeVisible();
  expect(screen.queryByRole('heading', { name: 'Set up this box' })).toBeNull();
});

it('shows the certificate verification page link on the box’s setup screen', async () => {
  window.history.replaceState(null, '', '/?kiosk=1');
  mount((_method, path) => (path === '/v1/auth/setup/status' ? json({ state: 'unclaimed', screen: true }) : undefined));
  expect(await screen.findByRole('link', { name: 'Set up on another device' })).toHaveAttribute('href', '/trust');
});

it('keeps the sign-in form on a box that already has its owner', async () => {
  mount((_method, path) => (path === '/v1/auth/setup/status' ? json({ state: 'ready', screen: true }) : undefined));
  expect(await screen.findByLabelText('Username')).toBeVisible();
  await waitFor(() => expect(screen.queryByRole('heading', { name: 'Set up this box' })).toBeNull());
});

it('signs in with the name typed at setup: "Bea Example" is sent as the username made from it', async () => {
  const call = vi.fn<Route>((_method, path) => {
    if (path === '/v1/auth/setup/status') return json({ state: 'ready', screen: true });
    if (path === '/v1/auth/login') return json({ error: 'unauthenticated', message: 'no' }, 401);
  });
  mount(call);
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('Username'), ' Bea Example ');
  await user.type(screen.getByLabelText('Password'), 'a long passphrase');
  await user.click(screen.getByRole('button', { name: 'Log in' }));
  await waitFor(() => expect(call.mock.calls.find(([, path]) => path === '/v1/auth/login')?.[2]).toMatchObject({ username: 'bea-example' }));
  // The refusal is said next to the form, above the other ways to sign in.
  const alert = await screen.findByRole('alert');
  expect(alert.compareDocumentPosition(screen.getByText('Other ways to sign in')) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

it('sends a real username as typed', async () => {
  const call = vi.fn<Route>((_method, path) => {
    if (path === '/v1/auth/setup/status') return json({ state: 'ready', screen: true });
    if (path === '/v1/auth/login') return json({ error: 'unauthenticated', message: 'no' }, 401);
  });
  mount(call);
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('Username'), 'bea.example_2');
  await user.type(screen.getByLabelText('Password'), 'a long passphrase');
  await user.click(screen.getByRole('button', { name: 'Log in' }));
  await waitFor(() => expect(call.mock.calls.find(([, path]) => path === '/v1/auth/login')?.[2]).toMatchObject({ username: 'bea.example_2' }));
});
