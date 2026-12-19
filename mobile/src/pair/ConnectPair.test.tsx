// SPDX-License-Identifier: Apache-2.0
// Issue 716 on the Connect screen: scan or type the join QR, the box CA is checked and pinned, the same short
// code is claimed, and the separate enrolment code finishes the join. The box and camera are test doubles.
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { boxTrust } from '../../modules/onemind-box-trust';
import { ConnectScreen } from '../screens/ConnectScreen';
import { SessionProvider } from '../session';
import type { Connection } from '../storage';
import { v0Api } from '../test/fakes';
import { loadPin, wasUsed } from './pair';
import { caSha256 } from './trust';

const camera: { onBarcodeScanned?: (r: { data: string }) => void } = {};
jest.mock('expo-camera', () => ({
  useCameraPermissions: () => [{ granted: true, canAskAgain: true }, jest.fn()],
  CameraView: (p: { onBarcodeScanned?: (r: { data: string }) => void }) => {
    camera.onBarcodeScanned = p.onBarcodeScanned;
    return null;
  },
}));
jest.mock('expo/fetch', () => ({
  fetch: (input: string, init?: RequestInit) => globalThis.fetch(input, init),
}));
jest.mock('../../modules/onemind-box-trust', () => ({
  boxTrust: {
    pinsAppTraffic: false,
    pin: jest.fn(),
    probe: (url: string) => jest.requireActual('./trust').systemTrust().probe(url),
    claimPhone: (url: string, der: string, code: string) => jest.requireActual('./trust').systemTrust().claimPhone(url, der, code),
    passwordLogin: jest.fn(async (url: string, _der: string, body: string) => {
      const res = await globalThis.fetch(`${url}/v1/auth/login`, { method: 'POST', body });
      const headers: Record<string, string> = {};
      res.headers.forEach((v, k) => { headers[k] = v; });
      return { status: res.status, headers, body: await res.text() };
    }),
  },
}));

const BOX_CA = new TextEncoder().encode('box CA certificate (DER stand-in) for the screen test');
const HUB = 'https://box1.local:8443';
const qr = (o: { hub?: string; ca?: string; code: string }) =>
  `onemind-join:v2?hub=${encodeURIComponent(o.hub ?? HUB)}&ca=${o.ca ?? caSha256(BOX_CA)}&code=${o.code}&kind=phone`;

let served = BOX_CA;
let claimStatus = 204;
let lockedOut = false;
const calls: string[] = [];
const realFetch = globalThis.fetch;
beforeEach(() => {
  served = BOX_CA;
  claimStatus = 204;
  lockedOut = false;
  calls.length = 0;
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push(`${init?.method ?? 'GET'} ${url}`);
    if (url === `${HUB}/v1/tls/ca.crt`) return new Response(served, { status: 200 });
    if (url === `${HUB}/v1/fabric/phone-pairings/claim`) {
      expect(init?.redirect).toBe('error');
      expect(init?.credentials).toBe('omit');
      expect(new Headers(init?.headers).has('Authorization')).toBe(false);
      expect(JSON.parse(String(init?.body))).toEqual({ join_code: expect.any(String) });
      return new Response(null, { status: claimStatus });
    }
    if (url === `${HUB}/v1/auth/enrol` && JSON.parse(String(init?.body)).code === 'enrol-ok')
      return new Response(JSON.stringify({ access_token: 'at', expires_at: '2030-01-01T00:00:00Z', refresh_token: 'rt' }), { status: 201 });
    if (url === `${HUB}/v1/auth/enrol`) return new Response(JSON.stringify({ error: 'unauthenticated', message: 'unknown or expired enrolment code', reason: 'code_unknown' }), { status: 401 });
    if (url === `${HUB}/v1/auth/login`) {
      expect(new Headers(init?.headers).has('Authorization')).toBe(false);
      const b = JSON.parse(String(init?.body)) as { username: string; password: string; client: string };
      expect(b.client).toBe('app');
      if (lockedOut) return new Response(JSON.stringify({ error: 'rate_limited', message: 'too many failed attempts; try again later', reason: 'too_many_failures', retry_after_s: 600 }), { status: 429 });
      if (b.username === 'zeus' && b.password === 'owner password')
        return new Response(JSON.stringify({ access_token: 'owner-at', expires_at: '2030-01-01T00:00:00Z', refresh_token: 'owner-rt' }), { status: 200 });
      return new Response(JSON.stringify({ error: 'unauthenticated', message: 'wrong username or password', reason: 'bad_credentials' }), { status: 401 });
    }
    throw new TypeError('Network request failed');
  }) as typeof fetch;
});
afterAll(() => {
  globalThis.fetch = realFetch;
});

async function renderConnect() {
  const save = jest.fn(async (_c: Connection) => undefined);
  await render(
    <SessionProvider deps={{ load: async () => null, save, clear: async () => undefined, makeApi: () => v0Api() }}>
      <ConnectScreen />
    </SessionProvider>,
  );
  return save;
}

describe('Connect: pair from the join QR (issue 716)', () => {
  it('uses the scanned address and claims the phone code before offering enrolment', async () => {
    const save = await renderConnect();
    expect(screen.getByTestId('hub-url').props.value).toBe('https://onemind.local');
    await fireEvent.press(screen.getByTestId('scan-join'));
    await act(async () => camera.onBarcodeScanned?.({ data: qr({ code: 'SCAN-0001-AAAA' }) }));
    expect(await screen.findByTestId('join-short-code')).toHaveTextContent('SCAN-0001-AAAA');
    expect(await loadPin()).toMatchObject({ ca: caSha256(BOX_CA), hubUrl: HUB, mode: 'system' });
    // The fake module has iOS app-wide trust semantics, so regular HTTPS still uses system trust.
    expect(screen.queryByText(/is pinned here/)).toBeNull();
    expect(screen.getByText(/Password sign-in checks against the box's verified certificate authority/)).toBeTruthy();
    expect(screen.getByText(/phone's own trust store checks other app connections/)).toBeTruthy();
    expect(screen.getByTestId('hub-url').props.value).toBe(HUB);
    expect(await wasUsed('SCAN-0001-AAAA')).toBe(true);
    expect(save).not.toHaveBeenCalled();

    // The enrolment path is for invited people, behind its own clearly labelled button.
    expect(screen.queryByTestId('enrol-code')).toBeNull();
    await fireEvent.press(screen.getByText('I was invited (enrolment code from the owner)'));
    await fireEvent.changeText(screen.getByTestId('enrol-code'), 'enrol-ok');
    await fireEvent.changeText(screen.getByTestId('enrol-password'), 'correct horse battery');
    await fireEvent.press(screen.getByTestId('enrol'));
    await act(async () => undefined);
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ mode: 'live', hubUrl: HUB, token: 'at', refreshToken: 'rt' }));
    expect(calls).toEqual([`GET ${HUB}/v1/tls/ca.crt`, `POST ${HUB}/v1/fabric/phone-pairings/claim`, `POST ${HUB}/v1/auth/enrol`]);
  });

  it('refuses a typed code that points at plain http, and sends nothing', async () => {
    const save = await renderConnect();
    await fireEvent.changeText(screen.getByTestId('join-code'), qr({ hub: 'http://box1.local:8080', code: 'TYPE-0002-HTTP' }));
    await fireEvent.press(screen.getByTestId('use-join-code'));
    expect(await screen.findByText(/plain http:\/\/ address/)).toBeTruthy();
    expect(screen.queryByTestId('join-short-code')).toBeNull();
    expect(calls).toEqual([]);
    expect(save).not.toHaveBeenCalled();
  });

  it('tells the person how to reach the box when the scanned address is offline', async () => {
    const offline = 'https://offline.local';
    await renderConnect();
    await fireEvent.changeText(screen.getByTestId('join-code'), qr({ hub: offline, code: 'TYPE-0008-ABCD' }));
    await fireEvent.press(screen.getByTestId('use-join-code'));
    expect(await screen.findByText(/Could not reach the box at offline.local.*same Wi-Fi/)).toBeTruthy();
    expect(screen.queryByText(/Network request failed/)).toBeNull();
    expect(screen.queryByTestId('enrol')).toBeNull();
    expect(calls).toEqual([`GET ${offline}/v1/tls/ca.crt`]);
  });

  it('refuses a box serving a different certificate than the code: nothing pinned, no sign-in offered', async () => {
    served = new TextEncoder().encode('somebody else in between');
    const before = await loadPin();
    await renderConnect();
    await fireEvent.changeText(screen.getByTestId('join-code'), qr({ code: 'TYPE-0003-M1TM' }));
    await fireEvent.press(screen.getByTestId('use-join-code'));
    expect(await screen.findByText(/different box certificate/)).toBeTruthy();
    expect(screen.queryByTestId('join-short-code')).toBeNull();
    expect(screen.queryByTestId('enrol')).toBeNull();
    expect(await loadPin()).toEqual(before);
    expect(calls).toEqual([`GET ${HUB}/v1/tls/ca.crt`]);
  });

  it.each([
    [401, 'TYPE-0004-ABCD', /invalid or expired/],
    [409, 'TYPE-0005-ABCD', /already used/],
    [404, 'TYPE-0006-ABCD', /does not support single-use phone pairing/],
    [429, 'TYPE-0007-ABCD', /Too many pairing attempts/],
  ])('does not offer enrolment when the gateway refuses the pairing (%s)', async (status, code, message) => {
    claimStatus = status;
    const before = await loadPin();
    const save = await renderConnect();
    await fireEvent.changeText(screen.getByTestId('join-code'), qr({ code }));
    await fireEvent.press(screen.getByTestId('use-join-code'));
    expect(await screen.findByText(message)).toBeTruthy();
    expect(screen.queryByTestId('enrol')).toBeNull();
    expect(await loadPin()).toEqual(before);
    expect(save).not.toHaveBeenCalled();
    expect(await wasUsed(code)).toBe(status === 409);
  });
});

describe('Connect: the owner signs in after pairing (#1726)', () => {
  async function pair(code: string) {
    await fireEvent.changeText(screen.getByTestId('join-code'), qr({ code }));
    await fireEvent.press(screen.getByTestId('use-join-code'));
    await screen.findByTestId('join-short-code');
  }

  it('offers username and password right after pairing and signs in to the paired box only', async () => {
    const save = await renderConnect();
    await pair('PWDS-0001-AAAA');
    expect(screen.getByText('Sign in with username and password')).toBeTruthy();
    await fireEvent.changeText(screen.getByTestId('signin-username'), 'zeus');
    await fireEvent.changeText(screen.getByTestId('signin-password'), 'owner password');
    await fireEvent.press(screen.getByTestId('password-sign-in'));
    await act(async () => undefined);
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ mode: 'live', hubUrl: HUB, token: 'owner-at', refreshToken: 'owner-rt', auth: 'passkey' }));
    expect(boxTrust!.passwordLogin).toHaveBeenCalledWith(HUB, expect.any(String), expect.any(String), expect.any(Number), 10_000);
    expect(calls).toEqual([`GET ${HUB}/v1/tls/ca.crt`, `POST ${HUB}/v1/fabric/phone-pairings/claim`, `POST ${HUB}/v1/auth/login`]);
  });

  it('says "wrong username or password" and keeps the person on the screen', async () => {
    const save = await renderConnect();
    await pair('PWDS-0002-AAAA');
    await fireEvent.changeText(screen.getByTestId('signin-username'), 'zeus');
    await fireEvent.changeText(screen.getByTestId('signin-password'), 'not it');
    await fireEvent.press(screen.getByTestId('password-sign-in'));
    expect(await screen.findByText(/^Wrong username or password/)).toBeTruthy();
    expect(save).not.toHaveBeenCalled();
    expect(screen.queryByTestId('token')).toBeNull();
  });

  it('explains the lockout when the box has paused sign-in', async () => {
    lockedOut = true;
    const save = await renderConnect();
    await pair('PWDS-0003-AAAA');
    await fireEvent.changeText(screen.getByTestId('signin-username'), 'zeus');
    await fireEvent.changeText(screen.getByTestId('signin-password'), 'owner password');
    await fireEvent.press(screen.getByTestId('password-sign-in'));
    expect(await screen.findByText(/Too many wrong tries.*try again in 10 minutes/)).toBeTruthy();
    expect(save).not.toHaveBeenCalled();
  });

  it('sends the password only to the paired box, even when another address is typed in the Hub field', async () => {
    const save = await renderConnect();
    await pair('PWDS-0004-AAAA');
    await fireEvent.changeText(screen.getByTestId('hub-url'), 'https://elsewhere.example');
    await fireEvent.changeText(screen.getByTestId('signin-username'), 'zeus');
    await fireEvent.changeText(screen.getByTestId('signin-password'), 'owner password');
    await fireEvent.press(screen.getByTestId('password-sign-in'));
    await act(async () => undefined);
    expect(calls.filter((c) => c.includes('elsewhere.example'))).toEqual([]);
    expect(calls.filter((c) => c.includes('/v1/auth/login'))).toEqual([`POST ${HUB}/v1/auth/login`]);
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ hubUrl: HUB, token: 'owner-at' }));
  });

  it('never prefills the pairing code as an enrolment code, and refuses it if typed there', async () => {
    const save = await renderConnect();
    await pair('PWDS-0005-AAAA');
    await fireEvent.press(screen.getByTestId('show-enrol'));
    expect(screen.getByTestId('enrol-code').props.value).toBe('');
    await fireEvent.changeText(screen.getByTestId('enrol-code'), 'pwds-0005-aaaa');
    await fireEvent.changeText(screen.getByTestId('enrol-password'), 'correct horse battery');
    await fireEvent.press(screen.getByTestId('enrol'));
    expect(await screen.findByText(/That is the pairing code from the box, not an enrolment code/)).toBeTruthy();
    expect(calls.filter((c) => c.includes('/v1/auth/enrol'))).toEqual([]);
    expect(save).not.toHaveBeenCalled();
  });

  it('a phone paired earlier offers password sign-in on the Connect screen; no dead passkey button on a .local box', async () => {
    const first = await renderConnect();
    await pair('PWDS-0006-AAAA');
    expect(first).not.toHaveBeenCalled();
    await screen.unmount();
    calls.length = 0;
    const save = await renderConnect();
    expect(await screen.findByTestId('password-card')).toBeTruthy();
    // S24 live test of #1727: after a restart the Hub field must show the paired box, not https://onemind.local,
    // and password sign-in must work without touching it.
    await waitFor(() => expect(screen.getByTestId('hub-url').props.value).toBe(HUB));
    // A .local box cannot hold a passkey, so the screen says why instead of a dead button.
    expect(screen.queryByTestId('passkey-sign-in')).toBeNull();
    expect(screen.getByTestId('passkey-unavailable')).toHaveTextContent(/needs the box to have a real name.*box1.local:8443/);
    await fireEvent.changeText(screen.getByTestId('signin-username'), 'zeus');
    await fireEvent.changeText(screen.getByTestId('signin-password'), 'owner password');
    await fireEvent.press(screen.getByTestId('password-sign-in'));
    await act(async () => undefined);
    expect(save).toHaveBeenCalledWith(expect.objectContaining({ hubUrl: HUB, token: 'owner-at' }));
    expect(calls).toEqual([`POST ${HUB}/v1/auth/login`]);
    // A box with a real name keeps the passkey path.
    await screen.unmount();
    await renderConnect();
    await fireEvent.changeText(screen.getByTestId('hub-url'), 'https://box.example.com');
    expect(screen.getByTestId('passkey-sign-in')).toBeTruthy();
    expect(screen.queryByTestId('passkey-unavailable')).toBeNull();
  });
});
