// SPDX-License-Identifier: Apache-2.0
// Passkey sign-in (contract §12.6, CORE-SEC-2): the hub sends a challenge, the phone's authenticator
// signs it after Face ID / fingerprint, the hub answers with a short-lived bearer and a refresh token.
// No password and no token is typed or shown. The session is then validated and saved like any other.
// Password sign-in (#1726) for an existing account on the paired box is at the end of this file.
import { boxTrust } from '../../modules/onemind-box-trust';
import { HttpApi, normalizeHubUrl, OP, type FetchLike } from '../api/client';
import { ApiError } from '../api/types';
import { loadPinDer, type BoxPin } from '../pair/pair';
import { caSha256 } from '../pair/trust';
import type { LiveConnection } from '../storage';
import { fromB64url } from './device';
import { PROTOCOL_VERSION } from './protocol';
import { PasskeyError, requestOptionsFrom, rpIdFor, type Passkeys } from './webauthn';

export class SignInError extends Error {
  constructor(
    readonly kind: 'no_passkeys_on_hub' | 'insecure',
    message: string,
  ) {
    super(message);
    this.name = 'SignInError';
  }
}

/**
 * Plain HTTP to anything but this device. §12.7: a hub with passkey sign-in serves HTTPS on :8443 and
 * accepts HTTP only on loopback, so a passkey sign-in over plain HTTP elsewhere is a misconfigured hub or
 * someone on the network path, and its answer (a bearer and a long-lived refresh token) would travel in clear.
 */
export function plainHttpOffDevice(hubUrl: string): boolean {
  try {
    const u = new URL(hubUrl);
    return u.protocol === 'http:' && !['localhost', '127.0.0.1', '[::1]'].includes(u.hostname);
  } catch {
    return false;
  }
}

/** Does this hub offer passkey sign-in? Reads /openapi.json (open, no token). */
export async function hubOffersPasskeys(hubUrl: string, fetchFn?: FetchLike): Promise<boolean> {
  const api = new HttpApi({ baseUrl: normalizeHubUrl(hubUrl), fetchFn });
  return (await api.features()).has(OP.loginOptions);
}

export async function passkeySignIn(rawHubUrl: string, passkeys: Passkeys | undefined, o: { deviceName?: string; installId?: string; fetchFn?: FetchLike } = {}): Promise<LiveConnection> {
  const hubUrl = normalizeHubUrl(rawHubUrl);
  if (plainHttpOffDevice(hubUrl))
    throw new SignInError('insecure', "Passkey sign-in needs the hub's https:// address (port 8443). Over plain HTTP your session could be copied on the network.");
  const api = new HttpApi({ baseUrl: hubUrl, fetchFn: o.fetchFn });
  if (!(await api.features()).has(OP.loginOptions))
    throw new SignInError('no_passkeys_on_hub', 'This hub does not offer passkey sign-in yet. Use an access token below.');
  if (!passkeys || !passkeys.supported()) throw new PasskeyError('not_supported', 'no platform authenticator');
  const options = await api.loginOptions();
  const webauthn = await passkeys.get(requestOptionsFrom(options, rpIdFor(hubUrl)));
  const r = await api.login({
    passkey: webauthn,
    client: 'app',
    ...(o.deviceName ? { client_name: o.deviceName } : {}),
    ...(o.installId ? { install_id: o.installId } : {}),
  });
  return {
    mode: 'live',
    hubUrl,
    token: r.access_token,
    auth: 'passkey',
    expiresAt: r.expires_at,
    ...(r.refresh_token ? { refreshToken: r.refresh_token } : {}),
  };
}

/**
 * Can a passkey work for this address at all? Android and iOS bind a passkey to a real domain name (the
 * relying party) and refuse a bare IP address, a `.local` name, `localhost` or a one-word host name, so on a
 * home-network box reached by its address the passkey button could only fail (#1726).
 */
export function passkeysPossible(hubUrl: string): boolean {
  let host: string;
  try {
    host = new URL(hubUrl.trim()).hostname.toLowerCase();
  } catch {
    return false;
  }
  if (!host || host === 'localhost' || host.startsWith('[') || host.includes(':')) return false;
  if (/^\d{1,3}(\.\d{1,3}){3}$/.test(host)) return false;
  if (host.endsWith('.local') || host.endsWith('.localhost') || !host.includes('.')) return false;
  return true;
}

export type PasswordSignInErrorKind =
  | 'not_pinned'
  | 'unsupported'
  | 'insecure'
  | 'bad_credentials'
  | 'locked'
  | 'totp_required'
  | 'totp_invalid'
  | 'remote_factor_required'
  | 'unreachable';

export class PasswordSignInError extends Error {
  constructor(
    readonly kind: PasswordSignInErrorKind,
    message: string,
  ) {
    super(message);
    this.name = 'PasswordSignInError';
  }
}

const origin = (url: string) => {
  try {
    return new URL(normalizeHubUrl(url)).origin;
  } catch {
    return undefined;
  }
};

function minutes(s: number | undefined): string {
  if (!s || s <= 60) return 'a minute';
  const m = Math.ceil(s / 60);
  return `${m} minutes`;
}

const PASSWORD_TIMEOUT_MS = 10_000;

async function pinnedLoginFetch(origin: string, fingerprint: string): Promise<FetchLike> {
  const login = boxTrust?.passwordLogin?.bind(boxTrust);
  if (!login) throw new PasswordSignInError('unsupported', 'Update the OneMind app to sign in with a password on this phone.');
  const der = await loadPinDer().then((saved) => {
    if (saved && caSha256(fromB64url(saved)) === fingerprint) return saved;
    return undefined;
  }).catch(() => undefined);
  if (!der) {
    throw new PasswordSignInError('not_pinned', "The phone could not find the paired box's certificate. Scan a fresh phone code from the box to pair again.");
  }
  return async (url, init) => {
    if (url !== `${origin}/v1/auth/login` || init?.method !== 'POST' || typeof init.body !== 'string') {
      throw new Error('Unexpected request during password sign-in');
    }
    const { status, headers, body } = await login(origin, der, init.body, PROTOCOL_VERSION, PASSWORD_TIMEOUT_MS);
    return new Response(body || null, { status, headers });
  };
}

/**
 * Sign in to the box this phone paired with, with an existing account's username and password (#1726; founder
 * 2026-11-27: passkeys are optional, sign-up stays simple and secure). It calls the dashboard's own account
 * sign-in (`POST /v1/auth/login`), so the box's limits apply unchanged: failures per minute per source and per
 * account, then a lockout (429), and the authenticator code when the account has one.
 *
 * The password goes only to the paired HTTPS origin over a chain anchored to the CA from its QR code.
 */
export async function passwordSignIn(
  hubUrl: string,
  pin: Pick<BoxPin, 'hubUrl' | 'ca'> | undefined,
  f: { username: string; password: string; totp?: string },
  o: { deviceName?: string; installId?: string; fetchFn?: FetchLike } = {},
): Promise<LiveConnection> {
  if (!pin) throw new PasswordSignInError('not_pinned', "Pair this phone with your box first: scan the code on the box's screen. The password is sent only to a box this phone has checked.");
  const target = origin(hubUrl);
  const pinned = origin(pin.hubUrl);
  if (!target || !pinned || target !== pinned)
    throw new PasswordSignInError(
      'not_pinned',
      `This phone is paired with the box at ${pinned ? new URL(pinned).host : 'another address'}. Your password is sent only to that box. To use a different box, scan its code first.`,
    );
  if (!pinned.startsWith('https://')) throw new PasswordSignInError('insecure', "Sign-in needs the box's https:// address; nothing was sent.");
  const fetchFn = o.fetchFn ?? (await pinnedLoginFetch(pinned, pin.ca));
  const api = new HttpApi({ baseUrl: pinned, fetchFn, timeoutMs: PASSWORD_TIMEOUT_MS });
  const totp = f.totp?.replace(/\s+/g, '');
  let r;
  try {
    r = await api.login({
      username: f.username.trim(),
      password: f.password,
      client: 'app',
      ...(totp ? { totp } : {}),
      ...(o.deviceName ? { client_name: o.deviceName } : {}),
      ...(o.installId ? { install_id: o.installId } : {}),
    });
  } catch (e) {
    throw passwordError(e);
  }
  return {
    mode: 'live',
    hubUrl: pinned,
    token: r.access_token,
    // A hub session, renewed with the refresh token like a passkey or enrolment session (session.tsx).
    auth: 'passkey',
    expiresAt: r.expires_at,
    ...(r.refresh_token ? { refreshToken: r.refresh_token } : {}),
  };
}

function passwordError(e: unknown): unknown {
  if (!(e instanceof ApiError)) return e;
  if (e.code === 'network') return new PasswordSignInError('unreachable', 'Could not connect securely to the paired box. Check that the box is on and the phone is on the same Wi-Fi. If the box certificate changed, pair again.');
  if (e.status === 429)
    return new PasswordSignInError('locked', `Too many wrong tries. The box has paused sign-in for this account; try again in ${minutes(e.retryAfterS)}.`);
  switch (e.reason) {
    case 'totp_required':
      return new PasswordSignInError('totp_required', 'This account also needs the 6-digit code from your authenticator app. Type it below and sign in again.');
    case 'totp_invalid':
      return new PasswordSignInError('totp_invalid', 'That authenticator code is wrong or was already used. Wait for the next code and try again.');
    case 'remote_factor_required':
      return new PasswordSignInError(
        'remote_factor_required',
        "Away from home, the box needs more than a password. Join the box's Wi-Fi, or turn on an authenticator app for your account on the dashboard.",
      );
    case 'bad_credentials':
      return new PasswordSignInError('bad_credentials', 'Wrong username or password. Use the account you made when you set up the box.');
  }
  if (e.status === 401) return new PasswordSignInError('bad_credentials', 'Wrong username or password. Use the account you made when you set up the box.');
  return e;
}
