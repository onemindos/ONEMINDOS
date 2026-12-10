// SPDX-License-Identifier: Apache-2.0
import { boxTrust } from '../../modules/onemind-box-trust';
import type { FetchLike } from '../api/client';
import { restorePin } from '../pair/pair';
import { caSha256, systemTrust } from '../pair/trust';
import { PROTOCOL_VERSION } from './protocol';
import { hubOffersPasskeys, passkeySignIn, passkeysPossible, PasswordSignInError, passwordSignIn, plainHttpOffDevice, SignInError } from './signin';
import type { Passkeys } from './webauthn';

jest.mock('../../modules/onemind-box-trust', () => ({ boxTrust: { passwordLogin: jest.fn() } }));

const assertion = { id: 'cred', clientDataJSON: 'cd', authenticatorData: 'ad', signature: 'sig', userHandle: 'uh' };

function hub(paths: string[]): { fn: FetchLike; calls: Array<{ url: string; body?: unknown; auth?: string }> } {
  const calls: Array<{ url: string; body?: unknown; auth?: string }> = [];
  const fn: FetchLike = async (url, init) => {
    const h = (init?.headers ?? {}) as Record<string, string>;
    calls.push({ url, body: init?.body ? JSON.parse(init.body as string) : undefined, auth: h.Authorization });
    if (url.endsWith('/openapi.json')) return new Response(JSON.stringify({ paths: Object.fromEntries(paths.map((p) => [p, { post: {} }])) }), { status: 200 });
    if (url.endsWith('/v1/auth/login/options'))
      return new Response(JSON.stringify({ publicKey: { challenge: 'Q2g+', rpId: 'onemind.local', allowCredentials: [] } }), { status: 200 });
    if (url.endsWith('/v1/auth/login'))
      return new Response(JSON.stringify({ access_token: 'at', expires_at: '2030-01-01T00:00:00Z', refresh_token: 'rt' }), { status: 200 });
    return new Response('{}', { status: 404 });
  };
  return { fn, calls };
}

const passkeys = (): Passkeys & { get: jest.Mock } => ({ supported: () => true, get: jest.fn(async () => assertion), create: jest.fn() });

describe('passkey sign-in (§12.6)', () => {
  it('signs the hub challenge and returns a renewable passkey session; no token is typed or sent first', async () => {
    const { fn, calls } = hub(['/v1/auth/login/options', '/v1/auth/login']);
    const pk = passkeys();
    const c = await passkeySignIn('https://onemind.local:8443/', pk, { fetchFn: fn, deviceName: 'Pixel', installId: 'inst_new_phone_0002' });
    expect(c).toEqual({ mode: 'live', hubUrl: 'https://onemind.local:8443', token: 'at', auth: 'passkey', expiresAt: '2030-01-01T00:00:00Z', refreshToken: 'rt' });
    expect(pk.get).toHaveBeenCalledWith({ challenge: 'Q2g-', rpId: 'onemind.local', timeout: 60_000, userVerification: 'required' });
    expect(calls.at(-1)).toMatchObject({ url: 'https://onemind.local:8443/v1/auth/login', body: { passkey: assertion, client: 'app', client_name: 'Pixel', install_id: 'inst_new_phone_0002' } });
    expect(calls.every((x) => x.auth === undefined)).toBe(true);
  });

  it('says plainly when the hub has no passkey sign-in yet', async () => {
    const { fn } = hub([]);
    await expect(passkeySignIn('https://h', passkeys(), { fetchFn: fn })).rejects.toBeInstanceOf(SignInError);
    expect(await hubOffersPasskeys('https://h', fn)).toBe(false);
  });

  it('refuses plain HTTP to another machine before any request (§12.7: HTTP only on loopback)', async () => {
    const { fn, calls } = hub(['/v1/auth/login/options', '/v1/auth/login']);
    const pk = passkeys();
    await expect(passkeySignIn('http://onemind.local:8080', pk, { fetchFn: fn })).rejects.toMatchObject({ kind: 'insecure' });
    expect(calls).toHaveLength(0);
    expect(pk.get).not.toHaveBeenCalled();
    expect([plainHttpOffDevice('http://localhost:8080'), plainHttpOffDevice('http://127.0.0.1:8080'), plainHttpOffDevice('http://[::1]:8080')]).toEqual([false, false, false]);
    expect(plainHttpOffDevice('https://onemind.local:8443')).toBe(false);
    await expect(passkeySignIn('http://localhost:8080', pk, { fetchFn: fn })).resolves.toMatchObject({ auth: 'passkey' });
  });

  it('refuses before contacting the authenticator when the phone has none', async () => {
    const { fn } = hub(['/v1/auth/login/options']);
    await expect(passkeySignIn('https://h', undefined, { fetchFn: fn })).rejects.toMatchObject({ kind: 'not_supported' });
  });
});

describe('password sign-in on the paired box (#1726)', () => {
  const PIN = { hubUrl: 'https://192.0.2.22', ca: caSha256(Uint8Array.of(1)) };
  type Call = { url: string; body?: Record<string, unknown>; auth?: string };
  function box(answer: (body: Record<string, unknown>) => Response): { fn: FetchLike; calls: Call[] } {
    const calls: Call[] = [];
    const fn: FetchLike = async (url, init) => {
      const h = (init?.headers ?? {}) as Record<string, string>;
      const body = init?.body ? (JSON.parse(init.body as string) as Record<string, unknown>) : undefined;
      calls.push({ url, body, auth: h.Authorization });
      if (url === 'https://192.0.2.22/v1/auth/login' && body) return answer(body);
      throw new TypeError('Network request failed');
    };
    return { fn, calls };
  }
  const json = (status: number, b: unknown, headers: Record<string, string> = {}) =>
    new Response(JSON.stringify(b), { status, headers: { 'Content-Type': 'application/json', ...headers } });

  it("signs in with the dashboard's account sign-in and returns a renewable hub session", async () => {
    const { fn, calls } = box(() => json(200, { access_token: 'at', expires_at: '2030-01-01T00:00:00Z', refresh_token: 'rt' }));
    const c = await passwordSignIn('https://192.0.2.22/', PIN, { username: ' Zeus ', password: 'correct horse battery' }, { fetchFn: fn, deviceName: 'S24', installId: 'inst_s24_000000000001' });
    expect(c).toEqual({ mode: 'live', hubUrl: 'https://192.0.2.22', token: 'at', auth: 'passkey', expiresAt: '2030-01-01T00:00:00Z', refreshToken: 'rt' });
    expect(calls).toEqual([
      {
        url: 'https://192.0.2.22/v1/auth/login',
        body: { username: 'Zeus', password: 'correct horse battery', client: 'app', client_name: 'S24', install_id: 'inst_s24_000000000001' },
        auth: undefined,
      },
    ]);
  });

  it('says "wrong username or password" on a refused password', async () => {
    const { fn } = box(() => json(401, { error: 'unauthenticated', message: 'wrong username or password', reason: 'bad_credentials' }));
    await expect(passwordSignIn(PIN.hubUrl, PIN, { username: 'zeus', password: 'nope' }, { fetchFn: fn })).rejects.toMatchObject({
      kind: 'bad_credentials',
      message: expect.stringMatching(/^Wrong username or password/),
    });
  });

  it('explains the lockout in minutes when the box answers 429', async () => {
    const { fn } = box(() => json(429, { error: 'rate_limited', message: 'too many failed attempts; try again later', reason: 'too_many_failures', retry_after_s: 290 }, { 'Retry-After': '290' }));
    const e = await passwordSignIn(PIN.hubUrl, PIN, { username: 'zeus', password: 'nope' }, { fetchFn: fn }).catch((x: unknown) => x);
    expect(e).toBeInstanceOf(PasswordSignInError);
    expect(e).toMatchObject({ kind: 'locked', message: expect.stringMatching(/Too many wrong tries.*try again in 5 minutes/) });
  });

  it('asks for the authenticator code when the account has one, then sends it', async () => {
    const { fn, calls } = box((b) =>
      b.totp === '123456'
        ? json(200, { access_token: 'at', expires_at: '2030-01-01T00:00:00Z' })
        : json(401, { error: 'unauthenticated', message: 'sign in with an authenticator code', reason: 'totp_required' }),
    );
    await expect(passwordSignIn(PIN.hubUrl, PIN, { username: 'zeus', password: 'pw' }, { fetchFn: fn })).rejects.toMatchObject({ kind: 'totp_required' });
    await expect(passwordSignIn(PIN.hubUrl, PIN, { username: 'zeus', password: 'pw', totp: '123 456' }, { fetchFn: fn })).resolves.toMatchObject({ token: 'at' });
    expect(calls[1]?.body).toMatchObject({ totp: '123456' });
  });

  it('says plainly that away from home a password alone is not enough', async () => {
    const { fn } = box(() => json(401, { error: 'unauthenticated', message: 'outside your home network…', reason: 'remote_factor_required' }));
    await expect(passwordSignIn(PIN.hubUrl, PIN, { username: 'zeus', password: 'pw' }, { fetchFn: fn })).rejects.toMatchObject({ kind: 'remote_factor_required' });
  });

  it.each([
    ['another address', 'https://evil.example', PIN],
    ['the same host on another port', 'https://192.0.2.22:8443', PIN],
    ['plain http to the pinned host', 'http://192.0.2.22', PIN],
    ['no paired box at all', 'https://192.0.2.22', undefined],
  ])('never sends the password to an unpinned host (%s)', async (_what, hubUrl, pin) => {
    const { fn, calls } = box(() => json(200, { access_token: 'at', expires_at: '2030-01-01T00:00:00Z' }));
    await expect(passwordSignIn(hubUrl, pin, { username: 'zeus', password: 'secret' }, { fetchFn: fn })).rejects.toMatchObject({ kind: 'not_pinned' });
    expect(calls).toEqual([]);
  });

  it('refuses a pin that is not https before any request', async () => {
    const { fn, calls } = box(() => json(200, {}));
    await expect(passwordSignIn('http://box.example', { ...PIN, hubUrl: 'http://box.example' }, { username: 'zeus', password: 'secret' }, { fetchFn: fn })).rejects.toMatchObject({ kind: 'insecure' });
    expect(calls).toEqual([]);
  });

  describe('on-device password transport', () => {
    const nativeLogin = jest.mocked(boxTrust!.passwordLogin!);
    const savePin = (der: string) => restorePin({ ...PIN, mode: 'pinned', addresses: [PIN.hubUrl], pinnedAt: '2030-01-01' }, der, systemTrust());
    const fields = { username: 'owner', password: 'test account password' };
    let systemFetch: jest.SpiedFunction<typeof fetch>;

    beforeEach(() => {
      nativeLogin.mockReset();
      systemFetch = jest.spyOn(globalThis, 'fetch').mockRejectedValue(new Error('unexpected system fetch'));
    });

    afterEach(() => systemFetch.mockRestore());

    it('uses the matching CA from secure storage and preserves the hub lockout headers', async () => {
      await savePin('AQ');
      nativeLogin.mockResolvedValue({ status: 429, headers: { 'Retry-After': '290' }, body: '{"error":"rate_limited"}' });

      await expect(passwordSignIn(PIN.hubUrl, PIN, fields)).rejects.toMatchObject({ kind: 'locked', message: expect.stringContaining('5 minutes') });
      expect(nativeLogin).toHaveBeenCalledTimes(1);
      const [url, der, body, protocol, timeout] = nativeLogin.mock.calls[0]!;
      expect([url, der, protocol, timeout]).toEqual([PIN.hubUrl, 'AQ', PROTOCOL_VERSION, 10_000]);
      expect(JSON.parse(body)).toEqual({ ...fields, client: 'app' });
      expect(systemFetch).not.toHaveBeenCalled();
    });

    it.each(['', 'Ag', '!'])('blocks sign-in when the stored CA is missing, mismatched or invalid (%s)', async (der) => {
      await savePin(der);
      await expect(passwordSignIn(PIN.hubUrl, PIN, fields)).rejects.toMatchObject({ kind: 'not_pinned' });
      expect(nativeLogin).not.toHaveBeenCalled();
      expect(systemFetch).not.toHaveBeenCalled();
    });

    it('does not retry over system TLS if the pinned connection fails', async () => {
      await savePin('AQ');
      nativeLogin.mockRejectedValue(new Error('certificate rejected'));
      await expect(passwordSignIn(PIN.hubUrl, PIN, fields)).rejects.toMatchObject({ kind: 'unreachable' });
      expect(nativeLogin).toHaveBeenCalledTimes(1);
      expect(systemFetch).not.toHaveBeenCalled();
    });
  });

  it('passkeys only where a phone accepts them: a real domain name, not an IP address or a .local name', () => {
    for (const url of ['https://192.0.2.22', 'https://192.0.2.22:8443', 'https://onemind.local', 'https://box1.local:8443', 'https://[fd00::1]', 'https://localhost:8443', 'https://onemind', 'not a url'])
      expect([url, passkeysPossible(url)]).toEqual([url, false]);
    for (const url of ['https://box.example.com', 'https://onemind.example:8443/']) expect([url, passkeysPossible(url)]).toEqual([url, true]);
  });
});
