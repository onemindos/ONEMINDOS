// SPDX-License-Identifier: Apache-2.0
// Issue 716 on the Connect screen: scan or type the join QR, the box CA is checked and pinned, the same short
// code is claimed, and the separate enrolment code finishes the join. The box and camera are test doubles.
import { act, fireEvent, render, screen } from '@testing-library/react-native';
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

const BOX_CA = new TextEncoder().encode('box CA certificate (DER stand-in) for the screen test');
const HUB = 'https://box1.local:8443';
const qr = (o: { hub?: string; ca?: string; code: string }) =>
  `onemind-join:v2?hub=${encodeURIComponent(o.hub ?? HUB)}&ca=${o.ca ?? caSha256(BOX_CA)}&code=${o.code}&kind=phone`;

let served = BOX_CA;
let claimStatus = 204;
const calls: string[] = [];
const realFetch = globalThis.fetch;
beforeEach(() => {
  served = BOX_CA;
  claimStatus = 204;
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
    // No native module in tests, so system mode: the screen must not claim a pin it did not make.
    expect(screen.queryByText(/is pinned here/)).toBeNull();
    expect(screen.getByText(/only the phone's own trust store/)).toBeTruthy();
    expect(screen.getByTestId('hub-url').props.value).toBe(HUB);
    expect(await wasUsed('SCAN-0001-AAAA')).toBe(true);
    expect(save).not.toHaveBeenCalled();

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
